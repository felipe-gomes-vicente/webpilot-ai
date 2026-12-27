"""Safe browser navigation with allowlist enforcement, redirect checks, and pagination."""

import hashlib
import time
from collections.abc import Sequence
from urllib.parse import urlsplit, urlunsplit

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


def normalize_url_for_dedup(url: str) -> str:
    """Strip URL fragment and normalize trailing slash for cycle/duplicate detection."""
    parts = urlsplit(url.strip())
    path = parts.path.rstrip("/") or "/"
    return urlunsplit((parts.scheme.lower(), parts.netloc.lower(), path, parts.query, ""))


def hash_page_text(text: str) -> str:
    """Return a SHA-256 digest of normalized visible text for duplicate page detection."""
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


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
        """Validate URL, open a single page safely, capture content, and close resources."""
        results = await self.navigate_multiple(url, max_pages=1)
        return results[0]

    async def navigate_multiple(
        self,
        start_url: str,
        *,
        max_pages: int = 1,
    ) -> list[NavigationResult]:
        """Follow explicit 'next' links up to max_pages with cycle and security checks."""
        if max_pages < 1:
            raise ValueError("max_pages must be at least 1.")

        current_url = validate_url(
            start_url,
            self.allowed_domains,
            resolver=self.resolver,
        )

        visited_urls: set[str] = set()
        seen_hashes: set[str] = set()
        results: list[NavigationResult] = []

        async with BrowserManager(
            headless=self.headless,
            timeout_ms=self.timeout_ms,
        ) as manager:
            context, page = await manager.new_page()
            try:
                dns_cache: dict[str, list[str]] = {}

                def cached_resolver(hostname: str) -> list[str]:
                    if hostname not in dns_cache:
                        dns_cache[hostname] = self.resolver(hostname)
                    return dns_cache[hostname]

                async def enforce_policy(route: Route) -> None:
                    req = route.request
                    # Sub-resource data:/blob: assets make no network request
                    if not req.is_navigation_request() and req.url.lower().startswith(
                        ("data:", "blob:")
                    ):
                        await route.continue_()
                        return
                    try:
                        validate_url(
                            req.url,
                            self.allowed_domains,
                            resolver=cached_resolver,
                            require_allowlist=req.is_navigation_request(),
                        )
                    except WebPilotError:
                        await route.abort("blockedbyclient")
                        return
                    await route.continue_()

                await page.route("**/*", enforce_policy)

                while len(results) < max_pages:
                    normalized_current = normalize_url_for_dedup(current_url)
                    if normalized_current in visited_urls:
                        logger.info(
                            "Stopping pagination: duplicate URL detected",
                            extra={"stage": "pagination_stop_duplicate", "url": current_url},
                        )
                        break

                    page_start = time.perf_counter()
                    logger.info(
                        "Starting navigation",
                        extra={"stage": "navigation_start", "url": current_url},
                    )

                    try:
                        response = await page.goto(
                            current_url,
                            wait_until="domcontentloaded",
                            timeout=self.timeout_ms,
                        )
                    except PlaywrightTimeoutError as exc:
                        raise NavigationTimeoutError(
                            f"Navigation timed out after {self.timeout_ms} ms."
                        ) from exc
                    except PlaywrightError as exc:
                        raise PageNotAvailableError(
                            f"Failed to navigate to target URL: {exc}"
                        ) from exc

                    final_url = page.url
                    validate_url(
                        final_url,
                        self.allowed_domains,
                        resolver=self.resolver,
                    )

                    http_status = response.status if response is not None else None
                    if http_status is not None and http_status >= 400:
                        raise PageNotAvailableError(
                            f"Target page returned HTTP status {http_status}."
                        )

                    content = await parse_page(page, max_content_chars=self.max_content_chars)
                    duration_ms = round((time.perf_counter() - page_start) * 1000, 2)

                    visited_urls.add(normalized_current)
                    visited_urls.add(normalize_url_for_dedup(final_url))

                    content_hash = hash_page_text(content.text)
                    if results and content_hash in seen_hashes:
                        logger.info(
                            "Stopping pagination: repeated page content detected",
                            extra={"stage": "pagination_stop_repeated", "url": final_url},
                        )
                        break
                    seen_hashes.add(content_hash)

                    logger.info(
                        "Navigation completed",
                        extra={
                            "stage": "navigation_complete",
                            "url": final_url,
                            "duration_ms": duration_ms,
                        },
                    )

                    results.append(
                        NavigationResult(
                            requested_url=current_url,
                            final_url=final_url,
                            http_status=http_status,
                            duration_ms=duration_ms,
                            content=content,
                        )
                    )

                    next_url = content.next_url
                    if not next_url or len(results) >= max_pages:
                        break

                    if normalize_url_for_dedup(next_url) in visited_urls:
                        logger.info(
                            "Stopping pagination: next link points to already visited URL",
                            extra={"stage": "pagination_stop_cycle", "url": next_url},
                        )
                        break

                    try:
                        current_url = validate_url(
                            next_url,
                            self.allowed_domains,
                            resolver=self.resolver,
                        )
                    except WebPilotError as exc:
                        logger.warning(
                            "Stopping pagination: next link blocked by security policy",
                            extra={
                                "stage": "pagination_stop_blocked",
                                "url": next_url,
                                "error_code": str(exc.code),
                            },
                        )
                        break

                return results
            finally:
                await context.close()
