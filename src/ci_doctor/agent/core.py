"""Core troubleshooting agent with tool-use loop, Pydantic validation, and safety guards."""

from __future__ import annotations

import uuid
from collections.abc import Collection

from pydantic import ValidationError

from ci_doctor.agent.router import ScopeRouter
from ci_doctor.config import Settings
from ci_doctor.cost.tracker import CostTracker
from ci_doctor.llm.base import LLMClient, LLMMessage, LLMResponse
from ci_doctor.logging import RunLogger
from ci_doctor.prompts.loader import load_prompt
from ci_doctor.safety.guards import check_budget, filter_proposed_edits, wrap_untrusted_log
from ci_doctor.safety.redact import redact_logs
from ci_doctor.schemas import Diagnosis, FailureCategory, RunResult, RunStatus
from ci_doctor.sources.base import RunLogs
from ci_doctor.tools.base import ToolResult
from ci_doctor.tools.registry import ToolRegistry


def _strip_json_fences(raw: str) -> str:
    """Strip optional markdown code fences around a JSON payload."""
    text = raw.strip()
    if text.startswith("```"):
        lines = text.splitlines()
        if lines and lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        return "\n".join(lines).strip()
    return text


def _build_user_message(run_logs: RunLogs, wrapped_log: str) -> str:
    """Format run metadata and untrusted log block for the user turn."""
    header_parts = [f"run_id: {run_logs.run_id}"]
    if run_logs.repository:
        header_parts.append(f"repository: {run_logs.repository}")
    if run_logs.workflow_name:
        header_parts.append(f"workflow: {run_logs.workflow_name}")
    if run_logs.branch:
        header_parts.append(f"branch: {run_logs.branch}")
    metadata_block = "\n".join(header_parts)
    return f"Diagnose this failed GitHub Actions run.\n{metadata_block}\n\n{wrapped_log}"


class DiagnoseAgent:
    """Troubleshooting agent supporting optional tools, schema validation, and safety guards."""

    def __init__(
        self,
        *,
        llm: LLMClient,
        settings: Settings,
        prompt_name: str = "v1_baseline",
        prompt_text: str | None = None,
        tools: ToolRegistry | None = None,
        router: ScopeRouter | None = None,
        allowlist: Collection[str] | None = None,
        logger: RunLogger | None = None,
    ) -> None:
        self._llm = llm
        self._settings = settings
        self._system_prompt = prompt_text if prompt_text is not None else load_prompt(prompt_name)
        self._tools = tools
        self._router = router
        self._allowlist = allowlist
        self._logger = logger

    def diagnose(self, run_logs: RunLogs) -> RunResult:
        """Analyze run_logs and return a validated RunResult with cost metrics."""
        run_id = run_logs.run_id or uuid.uuid4().hex[:12]
        logger = self._logger if self._logger is not None else RunLogger(run_id)
        tracker = CostTracker(run_id=run_id, model=self._settings.model)

        if not self._settings.model.strip():
            logger.error("Model is not configured", event="config_error")
            return RunResult(
                run_id=run_id,
                status="error",
                cost=tracker.snapshot(),
                error_message="CIDOCTOR_MODEL is not configured.",
            )

        logger.info("Starting diagnosis", event="run_start", model=self._settings.model)

        redacted = redact_logs(run_logs.raw_log)
        if redacted.total_redacted > 0:
            logger.info(
                "Redacted sensitive tokens from log",
                event="log_redacted",
                counts=redacted.counts,
            )

        if self._router is not None:
            decision = self._router.classify(redacted.text)
            if not decision.in_scope:
                logger.info(
                    "Router classified run as out of scope",
                    event="router_refusal",
                    reason=decision.reason,
                )
                refusal_diag = Diagnosis(
                    in_scope=False,
                    category=FailureCategory.OUT_OF_SCOPE,
                    root_cause=decision.reason,
                    confidence=0.95,
                    proposed_edits=[],
                    refusal_reason=decision.reason,
                )
                return RunResult(
                    run_id=run_id,
                    status="out_of_scope",
                    diagnosis=refusal_diag,
                    cost=tracker.snapshot(),
                )

        wrapped_log = wrap_untrusted_log(redacted.text)
        messages: list[LLMMessage] = [
            LLMMessage(role="system", content=self._system_prompt),
            LLMMessage(role="user", content=_build_user_message(run_logs, wrapped_log)),
        ]

        tool_schemas = (
            self._tools.schemas() if self._tools is not None and self._tools.list_tools() else None
        )

        response, budget_result = self._run_with_tools(
            messages=messages,
            tool_schemas=tool_schemas,
            tracker=tracker,
            logger=logger,
            run_id=run_id,
        )
        if budget_result is not None:
            return budget_result
        assert response is not None

        diagnosis, validation_error = self._parse_diagnosis(response.content)
        if diagnosis is None:
            logger.warning(
                "Invalid diagnosis JSON; retrying once",
                event="validation_retry",
                error=validation_error,
            )
            messages.append(LLMMessage(role="assistant", content=response.content))
            messages.append(
                LLMMessage(
                    role="user",
                    content=(
                        "Your previous response did not match the required JSON schema.\n"
                        f"Validation error: {validation_error}\n"
                        "Respond ONLY with a valid JSON object matching the schema."
                    ),
                )
            )
            retry_response = self._llm.generate(
                messages, model=self._settings.model, max_tokens=2048
            )
            tracker.record_llm_usage(retry_response.usage)

            breach = self._check_budget(tracker)
            if breach is not None:
                logger.warning("Budget exceeded on retry", event="budget_exceeded")
                return RunResult(
                    run_id=run_id,
                    status="budget_exceeded",
                    cost=tracker.snapshot(),
                    error_message=breach,
                    partial=True,
                )

            diagnosis, validation_error = self._parse_diagnosis(retry_response.content)
            if diagnosis is None:
                logger.error(
                    "Diagnosis validation failed after retry",
                    event="validation_failed",
                    error=validation_error,
                )
                return RunResult(
                    run_id=run_id,
                    status="validation_failed",
                    cost=tracker.snapshot(),
                    error_message=f"Invalid diagnosis output after retry: {validation_error}",
                )

        accepted_edits, rejected_edits = filter_proposed_edits(
            diagnosis.proposed_edits,
            log_text=redacted.text,
            allowlist=self._allowlist,
            category=diagnosis.category,
        )
        if rejected_edits:
            logger.warning(
                "Rejected proposed edits outside allowlist/log",
                event="edits_rejected",
                count=len(rejected_edits),
            )

        clean_diagnosis = diagnosis.model_copy(update={"proposed_edits": accepted_edits})
        if clean_diagnosis.in_scope and diagnosis.proposed_edits and not accepted_edits:
            logger.warning(
                "All proposed edits were rejected by safety guardrails",
                event="no_valid_fix",
            )
            return RunResult(
                run_id=run_id,
                status="no_valid_fix",
                diagnosis=clean_diagnosis,
                cost=tracker.snapshot(),
                rejected_edits=rejected_edits,
                error_message="All proposed edits were rejected by safety guardrails.",
                partial=True,
            )

        status: RunStatus = "out_of_scope" if not clean_diagnosis.in_scope else "success"
        logger.info("Completed diagnosis", event="run_complete", status=status)
        return RunResult(
            run_id=run_id,
            status=status,
            diagnosis=clean_diagnosis,
            cost=tracker.snapshot(),
            rejected_edits=rejected_edits,
        )

    def _run_with_tools(
        self,
        *,
        messages: list[LLMMessage],
        tool_schemas: list[dict[str, object]] | None,
        tracker: CostTracker,
        logger: RunLogger,
        run_id: str,
    ) -> tuple[LLMResponse | None, RunResult | None]:
        while True:
            breach = self._check_budget(tracker)
            if breach is not None:
                logger.warning("Budget exceeded before LLM call", event="budget_exceeded")
                return None, RunResult(
                    run_id=run_id,
                    status="budget_exceeded",
                    cost=tracker.snapshot(),
                    error_message=breach,
                    partial=True,
                )

            response = self._llm.generate(
                messages,
                model=self._settings.model,
                max_tokens=2048,
                tools=tool_schemas,
            )
            tracker.record_llm_usage(response.usage)

            breach = self._check_budget(tracker)
            if breach is not None:
                logger.warning("Budget exceeded after LLM call", event="budget_exceeded")
                return None, RunResult(
                    run_id=run_id,
                    status="budget_exceeded",
                    cost=tracker.snapshot(),
                    error_message=breach,
                    partial=True,
                )

            if not response.tool_calls or self._tools is None:
                return response, None

            messages.append(
                LLMMessage(
                    role="assistant",
                    content=response.content,
                    tool_calls=response.tool_calls,
                )
            )

            for call in response.tool_calls:
                breach = self._check_budget(tracker)
                if breach is not None:
                    logger.warning("Budget exceeded before tool call", event="budget_exceeded")
                    return None, RunResult(
                        run_id=run_id,
                        status="budget_exceeded",
                        cost=tracker.snapshot(),
                        error_message=breach,
                        partial=True,
                    )

                tool = self._tools.get(call.name)
                if tool is None:
                    result = ToolResult(output=f"Unknown tool: {call.name}", is_error=True)
                else:
                    result = tool.run(call.arguments)

                tracker.record_tool_call()
                logger.info(
                    "Executed tool",
                    event="tool_call",
                    tool=call.name,
                    is_error=result.is_error,
                )
                messages.append(
                    LLMMessage(
                        role="tool",
                        content=result.output,
                        tool_call_id=call.id,
                        tool_name=call.name,
                    )
                )

    def _check_budget(self, tracker: CostTracker) -> str | None:
        return check_budget(
            tracker.snapshot(),
            max_tool_calls=self._settings.max_tool_calls,
            max_tokens=self._settings.max_tokens,
            max_dollars=self._settings.max_dollars,
        )

    @staticmethod
    def _parse_diagnosis(raw_content: str) -> tuple[Diagnosis | None, str | None]:
        cleaned = _strip_json_fences(raw_content)
        try:
            return Diagnosis.model_validate_json(cleaned), None
        except ValidationError as exc:
            return None, str(exc)
