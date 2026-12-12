"""Cross-platform task runner (Windows-friendly equivalent of Makefile)."""

from __future__ import annotations

import subprocess
import sys

TASKS: dict[str, list[list[str]]] = {
    "lint": [
        [sys.executable, "-m", "ruff", "check", "src", "tests", "evals"],
        [sys.executable, "-m", "ruff", "format", "--check", "src", "tests", "evals"],
    ],
    "format": [
        [sys.executable, "-m", "ruff", "format", "src", "tests", "evals"],
        [sys.executable, "-m", "ruff", "check", "--fix", "src", "tests", "evals"],
    ],
    "typecheck": [
        [sys.executable, "-m", "mypy", "src", "tests", "evals"],
    ],
    "test": [
        [sys.executable, "-m", "pytest"],
    ],
}
TASKS["check"] = TASKS["lint"] + TASKS["typecheck"] + TASKS["test"]


def main() -> int:
    if len(sys.argv) != 2 or sys.argv[1] not in TASKS:
        names = ", ".join(TASKS)
        print(f"Usage: python tasks.py <{names}>", file=sys.stderr)
        return 2

    for cmd in TASKS[sys.argv[1]]:
        print("+", " ".join(cmd))
        result = subprocess.run(cmd, check=False)
        if result.returncode != 0:
            return result.returncode
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
