"""Loader for versioned markdown prompt files."""

from __future__ import annotations

from pathlib import Path

_PROMPTS_DIR = Path(__file__).resolve().parent


def load_prompt(name: str) -> str:
    """Load a prompt markdown file by stem name (e.g. 'v1_baseline')."""
    if not name or "/" in name or "\\" in name or ".." in name:
        msg = f"Invalid prompt name: {name!r}"
        raise ValueError(msg)

    path = _PROMPTS_DIR / f"{name}.md"
    if not path.is_file():
        msg = f"Prompt file not found: {path}"
        raise FileNotFoundError(msg)
    return path.read_text(encoding="utf-8").strip()
