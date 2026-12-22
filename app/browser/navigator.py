"""Safe browser navigation with allowlist enforcement and redirect revalidation."""

import time
from collections.abc import Sequence

from playwright.async_api import Error as PlaywrightError
from playwright.async_api import Route
from playwright.async_api import TimeoutError as PlaywrightTimeoutError

from app.browser.browser_manager import BrowserManager
from app.browser.page_parser import parse_page
from app.core.exceptions import (
    NavigationTimeoutError,
    PageNotAvailableError,
    WebPilotError,
)
from app.core.logging import get_logger
from app.core.security import ResolverFunc, default_dns_resolver, validate_url
from app.schemas.browser import NavigationResult

logger = get_logger(__name__)


class Navigator:
    """Navigates to allowed URLs using Playwright and returns structured PageContent."""

    def __init__(
        self,
        *,
        allowed_domains: Sequence[str],
        headless: bool = True,
        timeout_ms: int = 30_000,
        max_content_chars: int = 30_000,
        resolver: ResolverFunc = default_dns_resolver,
    ) -> None:
        self.allowed_domains = list(allowed_domains)
        self.headless = headless
        self.timeout_ms = timeout_ms
        self.max_content_chars = max_content_chars
        self.resolver = resolver

    async def navigate_and_capture(self, url: str) -> NavigationResult:
        """Validate URL, open page safely, capture content, and close all resources."""
        start_time = time.perf_counter()
        validated_url = validate_url(
            url,
            self.allowed_domains,
            resolver=self.resolver,
        )

        logger.info(
            "Starting navigation",
            extra={"stage": "navigation_start", "url": validated_url},
        )

        async with BrowserManager(
            headless=self.headless,
            timeout_ms=self.timeout_ms,
        ) as manager:
            context, page = await manager.new_page()
            try:

                async def enforce_policy(route: Route) -> None:
                    req = route.request
                    if req.is_navigation_request() and req.frame == page.main_frame:
                        try:
                            validate_url(
                                req.url,
                                self.allowed_domains,
                                resolver=self.resolver,
                            )
                        except WebPilotError:
                            await route.abort("blockedbyclient")
                            return
                    await route.continue_()

                await page.route("**/*", enforce_policy)

                try:
                    response = await page.goto(
                        validated_url,
                        wait_until="domcontentloaded",
                        timeout=self.timeout_ms,
                    )
                except PlaywrightTimeoutError as exc:
                    raise NavigationTimeoutError(
                        f"Navigation timed out after {self.timeout_ms} ms."
                    ) from exc
                except PlaywrightError as exc:
                    raise PageNotAvailableError(f"Failed to navigate to target URL: {exc}") from exc

                final_url = page.url
                validate_url(
                    final_url,
                    self.allowed_domains,
                    resolver=self.resolver,
                )

                http_status = response.status if response is not None else None
                if http_status is not None and http_status >= 400:
                    raise PageNotAvailableError(f"Target page returned HTTP status {http_status}.")

                content = await parse_page(page, max_content_chars=self.max_content_chars)
                duration_ms = round((time.perf_counter() - start_time) * 1000, 2)

                logger.info(
                    "Navigation completed",
                    extra={
                        "stage": "navigation_complete",
                        "url": final_url,
                        "duration_ms": duration_ms,
                    },
                )

                return NavigationResult(
                    requested_url=validated_url,
                    final_url=final_url,
                    http_status=http_status,
                    duration_ms=duration_ms,
                    content=content,
                )
            finally:
                await context.close()
