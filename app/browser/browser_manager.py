"""Playwright Chromium lifecycle management with guaranteed cleanup."""

from types import TracebackType

from playwright.async_api import Browser, BrowserContext, Page, Playwright, async_playwright


class BrowserManager:
    """Async context manager wrapping a Playwright Chromium instance."""

    def __init__(
        self,
        *,
        headless: bool = True,
        timeout_ms: int = 30_000,
    ) -> None:
        self.headless = headless
        self.timeout_ms = timeout_ms
        self._playwright: Playwright | None = None
        self._browser: Browser | None = None

    async def start(self) -> None:
        """Launch Playwright and Chromium."""
        if self._browser is not None:
            return
        self._playwright = await async_playwright().start()
        self._browser = await self._playwright.chromium.launch(headless=self.headless)

    async def close(self) -> None:
        """Safely close browser and stop Playwright."""
        browser = self._browser
        playwright = self._playwright
        self._browser = None
        self._playwright = None

        if browser is not None:
            await browser.close()
        if playwright is not None:
            await playwright.stop()

    async def new_context(self) -> BrowserContext:
        """Create an isolated browser context with no persistent cookies/storage."""
        if self._browser is None:
            raise RuntimeError("BrowserManager must be started before creating a context.")
        context = await self._browser.new_context(
            ignore_https_errors=False,
            java_script_enabled=True,
            accept_downloads=False,
        )
        context.set_default_timeout(self.timeout_ms)
        return context

    async def new_page(self) -> tuple[BrowserContext, Page]:
        """Create a fresh isolated context and page."""
        context = await self.new_context()
        try:
            page = await context.new_page()
        except Exception:
            await context.close()
            raise
        page.set_default_timeout(self.timeout_ms)
        return context, page

    async def __aenter__(self) -> BrowserManager:
        await self.start()
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc_val: BaseException | None,
        exc_tb: TracebackType | None,
    ) -> None:
        await self.close()
