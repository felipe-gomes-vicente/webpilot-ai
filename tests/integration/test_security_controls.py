"""Integration tests for HTTP security headers and Chromium concurrency semaphore."""

import asyncio
import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.browser.browser_manager import BrowserManager
from app.core.config import Settings
from app.core.exceptions import WebPilotError
from app.core.security import validate_url
from app.main import create_app
from app.repositories.in_memory import InMemoryExecutionRepository
from app.schemas.automation import AutomationRequest
from app.schemas.browser import NavigationResult, PageContent
from app.services.automation_service import AutomationService
from app.services.export_service import ExportService


def test_http_security_headers_are_set_on_responses() -> None:
    client = TestClient(create_app())

    root_resp = client.get("/")
    assert root_resp.status_code == 200
    assert root_resp.headers["x-content-type-options"] == "nosniff"
    assert root_resp.headers["x-frame-options"] == "DENY"
    assert root_resp.headers["referrer-policy"] == "no-referrer"
    assert "geolocation=()" in root_resp.headers["permissions-policy"]

    api_resp = client.get("/api/v1/health")
    assert api_resp.status_code == 200
    assert api_resp.headers["cache-control"] == "no-store"


@pytest.mark.asyncio
async def test_browser_semaphore_bounds_concurrent_navigations(tmp_path: Path) -> None:
    active = 0
    peak_active = 0

    class ConcurrencyTrackingNavigator:
        async def navigate_and_capture(self, url: str) -> NavigationResult:
            nonlocal active, peak_active
            active += 1
            peak_active = max(peak_active, active)
            await asyncio.sleep(0.05)
            active -= 1
            return NavigationResult(
                requested_url=url,
                final_url=url,
                http_status=200,
                duration_ms=50.0,
                content=PageContent(
                    title="Demo",
                    final_url=url,
                    text="Book £10",
                    original_text_length=8,
                    truncated=False,
                ),
            )

    class AlwaysValidProvider:
        @property
        def model_name(self) -> str:
            return "mock-gemini"

        async def generate_json(
            self,
            *,
            prompt: str,
            system_instruction: str,
            timeout_seconds: int = 30,
        ) -> str:
            if "server_max_pages_limit" in prompt:
                return json.dumps(
                    {
                        "objective": "Extract",
                        "fields": ["title"],
                        "content_type": "catalog",
                        "strategy": "catalog_list",
                        "max_pages": 1,
                    }
                )
            return json.dumps({"items": [{"data": {"title": "Book"}, "evidence": {}}]})

    settings = Settings(allowed_domains="books.toscrape.com", max_concurrent_browsers=2)
    semaphore = asyncio.Semaphore(2)
    service = AutomationService(
        settings=settings,
        repository=InMemoryExecutionRepository(),
        llm_provider=AlwaysValidProvider(),
        navigator=ConcurrencyTrackingNavigator(),  # type: ignore[arg-type]
        export_service=ExportService(tmp_path),
        browser_semaphore=semaphore,
    )

    req = AutomationRequest(url="https://books.toscrape.com/", instruction="Extract books")
    results = await asyncio.gather(*(service.run_automation(req) for _ in range(5)))

    assert len(results) == 5
    assert peak_active == 2


@pytest.mark.asyncio
async def test_playwright_route_policy_blocks_in_page_subresource_and_iframe_ssrf() -> None:
    def public_resolver(_: str) -> list[str]:
        return ["93.184.216.34"]

    blocked_urls: list[str] = []

    html = """
    <!doctype html>
    <html>
      <head><title>Allowed Page</title></head>
      <body>
        <img src="http://127.0.0.1:6379/ssrf.png" />
        <iframe src="https://evil.example.org/frame"></iframe>
        <script>
          window.__ssrfResult = fetch("http://169.254.169.254/latest/meta-data/")
            .then(() => "leaked")
            .catch(() => "blocked");
        </script>
      </body>
    </html>
    """

    async with BrowserManager(headless=True, timeout_ms=10_000) as manager:
        context, page = await manager.new_page()
        try:

            async def enforce_policy(route) -> None:  # type: ignore[no-untyped-def]
                req = route.request
                if req.url == "https://books.toscrape.com/":
                    await route.fulfill(status=200, content_type="text/html", body=html)
                    return
                try:
                    validate_url(
                        req.url,
                        ["books.toscrape.com"],
                        resolver=public_resolver,
                        require_allowlist=req.is_navigation_request(),
                    )
                except WebPilotError:
                    blocked_urls.append(req.url)
                    await route.abort("blockedbyclient")
                    return
                await route.abort("blockedbyclient")

            await page.route("**/*", enforce_policy)
            await page.goto("https://books.toscrape.com/", wait_until="load")
            fetch_outcome = await page.evaluate("() => window.__ssrfResult")
        finally:
            await context.close()

    assert fetch_outcome == "blocked"
    assert any("127.0.0.1:6379" in u for u in blocked_urls)
    assert any("169.254.169.254" in u for u in blocked_urls)
    assert any("evil.example.org" in u for u in blocked_urls)
