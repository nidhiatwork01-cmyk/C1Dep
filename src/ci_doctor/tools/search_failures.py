"""Tool for searching similar past CI failures via a Retriever."""

from __future__ import annotations

import json

from ci_doctor.rag.base import Retriever
from ci_doctor.tools.base import ToolResult


class SearchFailuresTool:
    """Tool that retrieves similar past CI failures from a Retriever."""

    def __init__(self, retriever: Retriever) -> None:
        self._retriever = retriever

    @property
    def name(self) -> str:
        return "search_failures"

    @property
    def description(self) -> str:
        return "Search past CI failures for similar error patterns and verified fixes."

    @property
    def input_schema(self) -> dict[str, object]:
        return {
            "type": "object",
            "properties": {
                "query": {
                    "type": "string",
                    "description": "Error message or symptom to search for.",
                },
                "top_k": {
                    "type": "integer",
                    "description": "Maximum number of similar failures to return (1-10).",
                    "default": 3,
                },
            },
            "required": ["query"],
        }

    def run(self, arguments: dict[str, object]) -> ToolResult:
        query = arguments.get("query")
        if not isinstance(query, str) or not query.strip():
            return ToolResult(output="Invalid or missing 'query' argument.", is_error=True)

        raw_top_k = arguments.get("top_k", 3)
        top_k = raw_top_k if isinstance(raw_top_k, int) and not isinstance(raw_top_k, bool) else 3
        top_k = max(1, min(top_k, 10))

        records = self._retriever.search(query.strip(), top_k=top_k)
        payload = [
            {
                "case_id": r.case_id,
                "category": r.category,
                "root_cause": r.root_cause,
                "fix_summary": r.fix_summary,
                "score": r.score,
            }
            for r in records
        ]
        return ToolResult(output=json.dumps(payload, indent=2))
