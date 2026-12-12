"""Unit tests for CostTracker."""

from __future__ import annotations

import pytest

from ci_doctor.cost.tracker import CostTracker, ModelPricing
from ci_doctor.llm.base import TokenUsage


@pytest.mark.unit
def test_cost_tracker_accumulates_tokens_tools_and_dollars() -> None:
    ticks = iter([10.0, 11.25])
    tracker = CostTracker(
        run_id="run-1",
        model="custom-model",
        pricing_table={
            "custom-model": ModelPricing(input_per_million=2.0, output_per_million=10.0)
        },
        clock=lambda: next(ticks),
    )

    tracker.record_llm_usage(TokenUsage(input_tokens=500_000, output_tokens=100_000))
    tracker.record_tool_call()
    tracker.record_tool_call(2)

    record = tracker.snapshot()
    assert record.run_id == "run-1"
    assert record.input_tokens == 500_000
    assert record.output_tokens == 100_000
    assert record.total_tokens == 600_000
    assert record.tool_calls == 3
    assert record.wall_time_seconds == 1.25
    # 0.5M * $2 + 0.1M * $10 = $1.00 + $1.00 = $2.00
    assert record.estimated_dollars == 2.0
