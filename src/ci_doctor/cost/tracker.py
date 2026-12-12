"""Per-run token, tool-call, wall-time, and dollar cost tracker."""

from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import dataclass

from ci_doctor.llm.base import TokenUsage
from ci_doctor.schemas import CostRecord


@dataclass(frozen=True, slots=True)
class ModelPricing:
    """USD cost per 1M input and output tokens."""

    input_per_million: float
    output_per_million: float


DEFAULT_FALLBACK_PRICING = ModelPricing(input_per_million=3.0, output_per_million=15.0)

DEFAULT_PRICING_TABLE: dict[str, ModelPricing] = {
    "claude-sonnet-4-20250514": ModelPricing(input_per_million=3.0, output_per_million=15.0),
    "claude-3-5-sonnet-latest": ModelPricing(input_per_million=3.0, output_per_million=15.0),
    "claude-3-5-haiku-latest": ModelPricing(input_per_million=0.8, output_per_million=4.0),
}


class CostTracker:
    """Accumulates usage metrics for a single agent run."""

    def __init__(
        self,
        *,
        run_id: str,
        model: str,
        pricing_table: dict[str, ModelPricing] | None = None,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self.run_id = run_id
        self.model = model
        self._pricing_table = pricing_table if pricing_table is not None else DEFAULT_PRICING_TABLE
        self._clock = clock
        self._start_time = self._clock()
        self.input_tokens = 0
        self.output_tokens = 0
        self.tool_calls = 0

    def record_llm_usage(self, usage: TokenUsage) -> None:
        """Add token counts from a single LLM response."""
        self.input_tokens += max(0, usage.input_tokens)
        self.output_tokens += max(0, usage.output_tokens)

    def record_tool_call(self, count: int = 1) -> None:
        """Increment tool-call counter."""
        self.tool_calls += max(0, count)

    def estimate_dollars(self) -> float:
        """Compute estimated USD cost from accumulated tokens."""
        pricing = self._pricing_table.get(self.model, DEFAULT_FALLBACK_PRICING)
        input_cost = (self.input_tokens / 1_000_000) * pricing.input_per_million
        output_cost = (self.output_tokens / 1_000_000) * pricing.output_per_million
        return round(input_cost + output_cost, 6)

    def snapshot(self) -> CostRecord:
        """Return an immutable CostRecord for the current run state."""
        wall_time = max(0.0, self._clock() - self._start_time)
        return CostRecord(
            run_id=self.run_id,
            model=self.model,
            input_tokens=self.input_tokens,
            output_tokens=self.output_tokens,
            tool_calls=self.tool_calls,
            wall_time_seconds=round(wall_time, 4),
            estimated_dollars=self.estimate_dollars(),
        )
