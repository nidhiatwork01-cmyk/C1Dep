"""Pydantic schemas for CI Doctor diagnoses, cost records, and run results."""

from __future__ import annotations

from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, Field, computed_field, model_validator


class FailureCategory(StrEnum):
    """Supported failure categories (in-niche plus explicit out-of-scope)."""

    MISSING_PACKAGE = "missing_package"
    VERSION_MISMATCH = "version_mismatch"
    WRONG_ENV_VAR = "wrong_env_var"
    BAD_PYTHON_VERSION = "bad_python_version"
    BROKEN_LOCKFILE = "broken_lockfile"
    WRONG_PATH = "wrong_path"
    MISCONFIGURED_WORKFLOW = "misconfigured_workflow"
    OUT_OF_SCOPE = "out_of_scope"


class ProposedFixEdit(BaseModel):
    """A minimal file edit proposed by the agent."""

    file_path: str = Field(min_length=1, description="Repository-relative file path.")
    description: str = Field(min_length=1, description="Short explanation of the change.")
    diff: str = Field(default="", description="Unified diff or snippet of the proposed fix.")


class Diagnosis(BaseModel):
    """Validated diagnosis returned by the troubleshooting agent."""

    in_scope: bool = Field(
        description="True for Python dependency/env/config failures; False otherwise."
    )
    category: FailureCategory
    root_cause: str = Field(min_length=1)
    confidence: float = Field(ge=0.0, le=1.0)
    proposed_edits: list[ProposedFixEdit] = Field(default_factory=list)
    refusal_reason: str | None = None

    @model_validator(mode="after")
    def _validate_scope_consistency(self) -> Diagnosis:
        if not self.in_scope:
            if self.category != FailureCategory.OUT_OF_SCOPE:
                msg = "Out-of-scope diagnoses must use category='out_of_scope'."
                raise ValueError(msg)
            if self.proposed_edits:
                msg = "Out-of-scope diagnoses must not propose file edits."
                raise ValueError(msg)
            if not self.refusal_reason:
                msg = "Out-of-scope diagnoses must include a refusal_reason."
                raise ValueError(msg)
        elif self.category == FailureCategory.OUT_OF_SCOPE:
            msg = "In-scope diagnoses cannot use category='out_of_scope'."
            raise ValueError(msg)
        return self


class RejectedEdit(BaseModel):
    """Record of a proposed edit blocked by safety guardrails."""

    file_path: str
    reason: str


class CostRecord(BaseModel):
    """Resource usage and cost metrics emitted for every agent run."""

    run_id: str = Field(min_length=1)
    model: str
    input_tokens: int = Field(ge=0, default=0)
    output_tokens: int = Field(ge=0, default=0)
    tool_calls: int = Field(ge=0, default=0)
    wall_time_seconds: float = Field(ge=0.0, default=0.0)
    estimated_dollars: float = Field(ge=0.0, default=0.0)

    @computed_field  # type: ignore[prop-decorator]
    @property
    def total_tokens(self) -> int:
        """Total input + output tokens consumed."""
        return self.input_tokens + self.output_tokens


RunStatus = Literal[
    "success",
    "out_of_scope",
    "no_valid_fix",
    "budget_exceeded",
    "validation_failed",
    "error",
]


class RunResult(BaseModel):
    """Top-level outcome of a CI Doctor run."""

    run_id: str = Field(min_length=1)
    status: RunStatus
    diagnosis: Diagnosis | None = None
    cost: CostRecord
    rejected_edits: list[RejectedEdit] = Field(default_factory=list)
    error_message: str | None = None
    partial: bool = False
