"""Phase 2 demo script: navigate with Playwright, plan and extract with Gemini."""

import asyncio
import json
import sys

from app.agents.extractor import LLMExtractor
from app.agents.planner import AIPlanner
from app.browser.navigator import Navigator
from app.core.config import get_settings
from app.core.exceptions import WebPilotError
from app.core.logging import configure_logging
from app.providers.gemini import GeminiProvider


async def main() -> int:
    settings = get_settings()
    configure_logging(settings.log_level)

    target_url = sys.argv[1] if len(sys.argv) > 1 else "https://books.toscrape.com/"
    instruction = (
        sys.argv[2]
        if len(sys.argv) > 2
        else "Extract the books listed on this page with title, price, availability and rating."
    )

    try:
        provider = GeminiProvider(
            api_key=settings.gemini_api_key,
            model=settings.gemini_model,
        )
        navigator = Navigator(
            allowed_domains=settings.allowed_domains_list,
            headless=settings.browser_headless,
            timeout_ms=settings.browser_timeout_ms,
            max_content_chars=settings.max_content_chars,
        )
        planner = AIPlanner(
            provider,
            max_pages_limit=settings.max_pages_per_execution,
            timeout_seconds=settings.llm_timeout_seconds,
        )
        extractor = LLMExtractor(
            provider,
            max_correction_retries=settings.llm_max_correction_retries,
            timeout_seconds=settings.llm_timeout_seconds,
        )

        nav_result = await navigator.navigate_and_capture(target_url)
        plan = await planner.create_plan(instruction=instruction)
        extraction = await extractor.extract(plan=plan, page_content=nav_result.content)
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

    output = extraction.model_dump(mode="json")
    output["status"] = "completed"
    output["items_count"] = len(extraction.items)
    print(json.dumps(output, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
