"""Generate markdown tables, failure analysis templates, and charts from eval results."""

from __future__ import annotations

import json
import sys
from dataclasses import dataclass
from pathlib import Path

from evals.runner import EvalRunReport

EVALS_DIR = Path(__file__).resolve().parent
COPILOT_PATH = EVALS_DIR / "manual" / "copilot_results.json"


@dataclass(frozen=True, slots=True)
class SummaryRow:
    """Aggregated metrics for one setup row in the benchmark table."""

    setup: str
    root_cause_accuracy: float
    fix_pass_rate: float
    refusal_accuracy: float
    avg_tool_calls: float
    avg_tokens: float
    total_dollars: float
    avg_latency_seconds: float


def summarize_report(report: EvalRunReport) -> SummaryRow:
    """Aggregate CaseScore records into a single SummaryRow."""
    scores = report.scores
    if not scores:
        return SummaryRow(
            setup=report.setup_name,
            root_cause_accuracy=0.0,
            fix_pass_rate=0.0,
            refusal_accuracy=0.0,
            avg_tool_calls=0.0,
            avg_tokens=0.0,
            total_dollars=0.0,
            avg_latency_seconds=0.0,
        )

    n = len(scores)
    rc_acc = sum(1 for s in scores if s.root_cause_correct) / n

    in_scope_scores = [s for s in scores if s.fix_passes_tests is not None]
    fix_rate = (
        sum(1 for s in in_scope_scores if s.fix_passes_tests) / len(in_scope_scores)
        if in_scope_scores
        else 0.0
    )

    oos_scores = [s for s in scores if s.refusal_correct is not None]
    refusal_rate = (
        sum(1 for s in oos_scores if s.refusal_correct) / len(oos_scores) if oos_scores else 0.0
    )

    return SummaryRow(
        setup=report.setup_name,
        root_cause_accuracy=rc_acc,
        fix_pass_rate=fix_rate,
        refusal_accuracy=refusal_rate,
        avg_tool_calls=sum(s.tool_calls for s in scores) / n,
        avg_tokens=sum(s.total_tokens for s in scores) / n,
        total_dollars=sum(s.estimated_dollars for s in scores),
        avg_latency_seconds=sum(s.wall_time_seconds for s in scores) / n,
    )


def load_copilot_row(path: Path = COPILOT_PATH) -> SummaryRow | None:
    """Load the manually scored GitHub Copilot baseline row if present."""
    if not path.is_file():
        return None
    data = json.loads(path.read_text(encoding="utf-8"))
    return SummaryRow(
        setup=str(data.get("setup", "GitHub Copilot (manual)")),
        root_cause_accuracy=float(data.get("root_cause_accuracy", 0.0)),
        fix_pass_rate=float(data.get("fix_pass_rate", 0.0)),
        refusal_accuracy=float(data.get("out_of_scope_refusal_accuracy", 0.0)),
        avg_tool_calls=float(data.get("avg_tool_calls", 0.0)),
        avg_tokens=float(data.get("avg_tokens", 0.0)),
        total_dollars=float(data.get("total_dollars", 0.0)),
        avg_latency_seconds=float(data.get("avg_latency_seconds", 0.0)),
    )


def render_markdown_report(
    reports: list[EvalRunReport],
    *,
    copilot_path: Path = COPILOT_PATH,
) -> str:
    """Render a Markdown benchmark table and failure-analysis template."""
    rows = [summarize_report(r) for r in reports]
    copilot = load_copilot_row(copilot_path)
    if copilot is not None:
        rows.append(copilot)

    lines = [
        "# CI Doctor Benchmark Results",
        "",
        "| Setup | Root-Cause Acc | Fix Pass Rate | Out-of-Scope Refusal | "
        "Avg Tools | Avg Tokens | Total $ | Avg Latency (s) |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for row in rows:
        lines.append(
            f"| {row.setup} "
            f"| {row.root_cause_accuracy:.1%} "
            f"| {row.fix_pass_rate:.1%} "
            f"| {row.refusal_accuracy:.1%} "
            f"| {row.avg_tool_calls:.2f} "
            f"| {row.avg_tokens:.0f} "
            f"| ${row.total_dollars:.4f} "
            f"| {row.avg_latency_seconds:.3f} |"
        )

    lines.extend(["", "## Failure Analysis", ""])
    any_failures = False
    for report in reports:
        wrong = [
            s
            for s in report.scores
            if not s.root_cause_correct or s.fix_passes_tests is False or s.refusal_correct is False
        ]
        if not wrong:
            continue
        any_failures = True
        lines.append(f"### {report.setup_name}")
        lines.append("")
        lines.append("| Case ID (Repeat) | What Agent Said | What Was True | Suspected Cause |")
        lines.append("| --- | --- | --- | --- |")
        for s in wrong:
            said = s.agent_summary.replace("|", "\\|")
            truth = s.expected_summary.replace("|", "\\|")
            lines.append(f"| `{s.case_id}` (r{s.repeat_index}) | {said} | {truth} | _TBD_ |")
        lines.append("")

    if not any_failures:
        lines.append("No failures recorded in the included runs.")
        lines.append("")

    return "\n".join(lines)


def try_save_chart(rows: list[SummaryRow], chart_path: Path) -> bool:
    """Save a summary bar chart if matplotlib is installed; return False otherwise."""
    try:
        import matplotlib.pyplot as plt
    except ImportError:
        return False

    labels = [r.setup for r in rows]
    rc_vals = [r.root_cause_accuracy * 100 for r in rows]
    fix_vals = [r.fix_pass_rate * 100 for r in rows]

    x = list(range(len(labels)))
    width = 0.35

    fig, ax = plt.subplots(figsize=(9, 4.5))
    ax.bar([i - width / 2 for i in x], rc_vals, width, label="Root-Cause Acc (%)")
    ax.bar([i + width / 2 for i in x], fix_vals, width, label="Fix Pass Rate (%)")
    ax.set_ylabel("Percentage (%)")
    ax.set_title("CI Doctor Benchmark Comparison")
    ax.set_xticks(x)
    ax.set_xticklabels(labels, rotation=15, ha="right")
    ax.set_ylim(0, 105)
    ax.legend()
    fig.tight_layout()
    chart_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(chart_path)
    plt.close(fig)
    return True


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint: python -m evals.report <result_json...>."""
    args = argv if argv is not None else sys.argv[1:]
    if not args:
        print("Usage: python -m evals.report <result_json...>", file=sys.stderr)
        return 2

    reports = [EvalRunReport.model_validate_json(Path(p).read_text(encoding="utf-8")) for p in args]
    print(render_markdown_report(reports))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
