"""Phase 1 demo script: validate URL, navigate with Playwright, and extract content."""

import asyncio
import json
import sys

from app.browser.navigator import Navigator
from app.core.config import get_settings
from app.core.exceptions import WebPilotError
from app.core.logging import configure_logging


async def main() -> int:
    settings = get_settings()
    configure_logging(settings.log_level)

    target_url = sys.argv[1] if len(sys.argv) > 1 else "https://books.toscrape.com/"

    navigator = Navigator(
        allowed_domains=settings.allowed_domains_list,
        headless=settings.browser_headless,
        timeout_ms=settings.browser_timeout_ms,
        max_content_chars=settings.max_content_chars,
    )

    try:
        result = await navigator.navigate_and_capture(target_url)
    except WebPilotError as exc:
        print(
            json.dumps(
                {"status": "failed", "error_code": exc.code, "message": exc.message},
                indent=2,
                ensure_ascii=False,
            ),
            file=sys.stderr,
        )
        return 1

    output = {
        "status": "completed",
        "requested_url": result.requested_url,
        "final_url": result.final_url,
        "http_status": result.http_status,
        "duration_ms": result.duration_ms,
        "title": result.content.title,
        "text_preview": result.content.text[:400],
        "original_text_length": result.content.original_text_length,
        "truncated": result.content.truncated,
        "books_count": len(result.content.books),
        "books_sample": [book.model_dump() for book in result.content.books[:5]],
        "tables_count": len(result.content.tables),
    }
    print(json.dumps(output, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
