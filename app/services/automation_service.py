"""Application service orchestrating URL validation, navigation, and AI extraction."""

import asyncio
from datetime import UTC, datetime
from uuid import UUID, uuid4

from app.agents.extractor import LLMExtractor
from app.agents.planner import AIPlanner
from app.browser.navigator import Navigator
from app.core.config import Settings
from app.core.exceptions import ErrorCode, WebPilotError
from app.core.logging import get_logger
from app.providers.base import LLMProvider
from app.repositories.base import ExecutionRepository
from app.schemas.automation import (
    AutomationRequest,
    AutomationResponse,
    AutomationStatus,
    ErrorDetail,
)
from app.services.export_service import ExportService

logger = get_logger(__name__)


class AutomationService:
    """Runs synchronous MVP automations with strict bounds and standardized error capture."""

    def __init__(
        self,
        *,
        settings: Settings,
        repository: ExecutionRepository,
        llm_provider: LLMProvider | None = None,
        navigator: Navigator | None = None,
        export_service: ExportService | None = None,
        browser_semaphore: asyncio.Semaphore | None = None,
    ) -> None:
        self.settings = settings
        self.repository = repository
        self.llm_provider = llm_provider
        self._navigator_override = navigator
        self.export_service = export_service or ExportService(settings.export_dir)
        self._browser_semaphore = browser_semaphore or asyncio.Semaphore(
            settings.max_concurrent_browsers
        )

    def queue_automation(self, request: AutomationRequest) -> AutomationResponse:
        """Create and persist a queued execution record for background processing."""
        execution_id = uuid4()
        started_at = datetime.now(UTC)
        warnings: list[str] = []

        if request.max_pages > self.settings.max_pages_per_execution:
            warnings.append(
                f"Requested max_pages ({request.max_pages}) exceeded server limit "
                f"({self.settings.max_pages_per_execution}) and was clamped."
            )

        record = AutomationResponse(
            execution_id=execution_id,
            status=AutomationStatus.QUEUED,
            source_url=request.url,
            instruction=request.instruction,
            warnings=warnings,
            started_at=started_at,
        )
        self.repository.save(record)
        logger.info(
            "Queued automation execution",
            extra={
                "execution_id": str(execution_id),
                "stage": "automation_queued",
                "url": request.url,
            },
        )
        return record

    async def execute_queued(
        self,
        execution_id: UUID,
        request: AutomationRequest,
    ) -> AutomationResponse:
        """Execute a previously queued automation, capturing failures in the repository."""
        existing = self.repository.get(execution_id)
        if existing is None:
            existing = AutomationResponse(
                execution_id=execution_id,
                status=AutomationStatus.QUEUED,
                source_url=request.url,
                instruction=request.instruction,
                started_at=datetime.now(UTC),
            )
            self.repository.save(existing)

        try:
            return await self._execute(existing, request)
        except WebPilotError:
            updated = self.repository.get(execution_id)
            if updated is not None:
                return updated
            raise

    async def run_automation(self, request: AutomationRequest) -> AutomationResponse:
        """Execute an automation synchronously, store the record, and return the response."""
        record = self.queue_automation(request)
        return await self._execute(record, request)

    async def _execute(
        self,
        record: AutomationResponse,
        request: AutomationRequest,
    ) -> AutomationResponse:
        """Run navigation, planning, extraction, and export for an execution record."""
        execution_id = record.execution_id
        warnings = list(record.warnings)
        effective_max_pages = min(request.max_pages, self.settings.max_pages_per_execution)
        effective_timeout_s = min(request.timeout_seconds, self.settings.max_execution_seconds)
        timeout_ms = min(effective_timeout_s * 1000, self.settings.browser_timeout_ms)

        logger.info(
            "Starting automation execution",
            extra={
                "execution_id": str(execution_id),
                "stage": "automation_start",
                "url": request.url,
            },
        )

        record = record.model_copy(update={"status": AutomationStatus.RUNNING})
        self.repository.save(record)

        try:
            if self.llm_provider is None:
                raise WebPilotError(
                    ErrorCode.LLM_PROVIDER_ERROR,
                    "LLM provider is not configured. Set GEMINI_API_KEY in the environment.",
                )

            navigator = self._navigator_override or Navigator(
                allowed_domains=self.settings.allowed_domains_list,
                headless=self.settings.browser_headless,
                timeout_ms=timeout_ms,
                max_content_chars=self.settings.max_content_chars,
            )
            planner = AIPlanner(
                self.llm_provider,
                max_pages_limit=effective_max_pages,
                timeout_seconds=min(effective_timeout_s, self.settings.llm_timeout_seconds),
            )
            extractor = LLMExtractor(
                self.llm_provider,
                max_correction_retries=self.settings.llm_max_correction_retries,
                timeout_seconds=min(effective_timeout_s, self.settings.llm_timeout_seconds),
            )

            async with self._browser_semaphore:
                if effective_max_pages > 1 and hasattr(navigator, "navigate_multiple"):
                    nav_results = await navigator.navigate_multiple(
                        request.url,
                        max_pages=effective_max_pages,
                    )
                else:
                    nav_results = [await navigator.navigate_and_capture(request.url)]

            plan = await planner.create_plan(
                instruction=request.instruction,
                requested_fields=request.fields or None,
            )

            all_items = []
            extraction_warnings: list[str] = []
            validation_status = "valid"
            model_name: str | None = None

            for page_index, nav_result in enumerate(nav_results, start=1):
                extraction = await extractor.extract(plan=plan, page_content=nav_result.content)
                all_items.extend(extraction.items)
                model_name = extraction.model
                validation_status = extraction.validation_status
                for warning in extraction.warnings:
                    prefixed = f"[page {page_index}] {warning}" if len(nav_results) > 1 else warning
                    extraction_warnings.append(prefixed)

            last_nav = nav_results[-1]
            export_files = self.export_service.export_items(
                execution_id=execution_id,
                items=all_items,
                formats=request.output_formats,
            )

            finished_at = datetime.now(UTC)
            record = record.model_copy(
                update={
                    "status": AutomationStatus.COMPLETED,
                    "final_url": last_nav.final_url,
                    "items": all_items,
                    "item_count": len(all_items),
                    "validation_status": validation_status,
                    "model": model_name,
                    "warnings": [*warnings, *extraction_warnings],
                    "export_files": export_files,
                    "finished_at": finished_at,
                }
            )
            self.repository.save(record)
            logger.info(
                "Automation execution completed",
                extra={
                    "execution_id": str(execution_id),
                    "stage": "automation_complete",
                    "url": last_nav.final_url,
                },
            )
            return record

        except WebPilotError as exc:
            finished_at = datetime.now(UTC)
            record = record.model_copy(
                update={
                    "status": AutomationStatus.FAILED,
                    "validation_status": "failed",
                    "errors": [ErrorDetail(code=exc.code, message=exc.message)],
                    "finished_at": finished_at,
                }
            )
            self.repository.save(record)
            logger.warning(
                "Automation execution failed",
                extra={
                    "execution_id": str(execution_id),
                    "stage": "automation_failed",
                    "error_code": str(exc.code),
                },
            )
            raise

        except Exception:
            finished_at = datetime.now(UTC)
            record = record.model_copy(
                update={
                    "status": AutomationStatus.FAILED,
                    "validation_status": "failed",
                    "errors": [
                        ErrorDetail(
                            code=ErrorCode.INTERNAL_ERROR,
                            message="An unexpected internal error occurred.",
                        )
                    ],
                    "finished_at": finished_at,
                }
            )
            self.repository.save(record)
            logger.exception(
                "Unexpected automation execution error",
                extra={
                    "execution_id": str(execution_id),
                    "stage": "automation_error",
                    "error_code": str(ErrorCode.INTERNAL_ERROR),
                },
            )
            raise WebPilotError(
                ErrorCode.INTERNAL_ERROR,
                "An unexpected internal error occurred.",
            ) from None

    def get_execution(self, execution_id: UUID) -> AutomationResponse | None:
        """Fetch an execution record by UUID."""
        return self.repository.get(execution_id)

    def list_executions(self, *, limit: int = 50) -> list[AutomationResponse]:
        """Return the most recent execution records, newest first."""
        records = sorted(
            self.repository.list_all(),
            key=lambda record: record.started_at,
            reverse=True,
        )
        return records[:limit]
