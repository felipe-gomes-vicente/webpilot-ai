"""Application service orchestrating URL validation, navigation, and AI extraction."""

from datetime import UTC, datetime
from uuid import UUID, uuid4

from app.agents.extractor import LLMExtractor
from app.agents.planner import AIPlanner
from app.browser.navigator import Navigator
from app.core.config import Settings
from app.core.exceptions import ErrorCode, WebPilotError
from app.core.logging import get_logger
from app.providers.base import LLMProvider
from app.repositories.in_memory import InMemoryExecutionRepository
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
        repository: InMemoryExecutionRepository,
        llm_provider: LLMProvider | None = None,
        navigator: Navigator | None = None,
        export_service: ExportService | None = None,
    ) -> None:
        self.settings = settings
        self.repository = repository
        self.llm_provider = llm_provider
        self._navigator_override = navigator
        self.export_service = export_service or ExportService(settings.export_dir)

    async def run_automation(self, request: AutomationRequest) -> AutomationResponse:
        """Execute an automation request, store the record, and return the response."""
        execution_id = uuid4()
        started_at = datetime.now(UTC)
        warnings: list[str] = []

        effective_max_pages = min(request.max_pages, self.settings.max_pages_per_execution)
        if request.max_pages > self.settings.max_pages_per_execution:
            warnings.append(
                f"Requested max_pages ({request.max_pages}) exceeded server limit "
                f"({self.settings.max_pages_per_execution}) and was clamped."
            )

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

        record = AutomationResponse(
            execution_id=execution_id,
            status=AutomationStatus.RUNNING,
            source_url=request.url,
            instruction=request.instruction,
            warnings=warnings,
            started_at=started_at,
        )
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

            nav_result = await navigator.navigate_and_capture(request.url)
            plan = await planner.create_plan(
                instruction=request.instruction,
                requested_fields=request.fields or None,
            )
            extraction = await extractor.extract(plan=plan, page_content=nav_result.content)
            export_files = self.export_service.export_items(
                execution_id=execution_id,
                items=extraction.items,
                formats=request.output_formats,
            )

            finished_at = datetime.now(UTC)
            record = record.model_copy(
                update={
                    "status": AutomationStatus.COMPLETED,
                    "final_url": nav_result.final_url,
                    "items": extraction.items,
                    "item_count": len(extraction.items),
                    "validation_status": extraction.validation_status,
                    "model": extraction.model,
                    "warnings": [*warnings, *extraction.warnings],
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
                    "url": nav_result.final_url,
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
