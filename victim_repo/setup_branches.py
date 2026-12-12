"""Materialize victim_repo into a local 10-branch git repository on demand."""

from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

BUG_BRANCHES: dict[str, tuple[str, str, str]] = {
    "bug/01-missing-package": (
        "pyproject.toml",
        '    "pyyaml>=6.0.1",\n',
        "",
    ),
    "bug/02-version-mismatch": (
        "src/victim_app/app.py",
        "from pydantic import BaseModel",
        "from pydantic import BaseModel, BaseSettings",
    ),
    "bug/03-wrong-env-var": (
        ".github/workflows/ci.yml",
        "          APP_ENV: test",
        "          ENVIRONMENT: test",
    ),
    "bug/04-bad-python-version": (
        ".github/workflows/ci.yml",
        '          python-version: "3.12"',
        '          python-version: "3.9"',
    ),
    "bug/05-broken-lockfile": (
        "requirements.lock",
        "",
        "pyyaml==99.99.99\n",
    ),
    "bug/06-wrong-path": (
        ".github/workflows/ci.yml",
        "        run: pytest tests/",
        "        run: pytest test/",
    ),
    "bug/07-misconfigured-workflow": (
        ".github/workflows/ci.yml",
        '      - run: python -m pip install -e ".[dev]"',
        "      - run: python -m pip install -e .",
    ),
    "bug/08-missing-editable-src": (
        ".github/workflows/ci.yml",
        '      - run: python -m pip install -e ".[dev]"',
        "      - run: python -m pip install pytest",
    ),
    "bug/09-logic-bug": (
        "src/victim_app/app.py",
        "    return price * (1.0 - percent / 100.0)",
        "    return price * (1.0 + percent / 100.0)",
    ),
    "bug/10-flaky-test": (
        "tests/test_timing.py",
        "",
        "def test_cache_timing() -> None:\n    assert 0.0142 < 0.01\n",
    ),
}


def _git(cwd: Path, *args: str) -> None:
    subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True)


def create_branched_repo(target_dir: Path) -> None:
    """Copy victim_repo to target_dir and create 10 bug branches."""
    source_dir = Path(__file__).resolve().parent
    if target_dir.exists():
        shutil.rmtree(target_dir)
    shutil.copytree(source_dir, target_dir, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))

    _git(target_dir, "init", "-b", "main")
    _git(target_dir, "config", "user.email", "ci-doctor@example.com")
    _git(target_dir, "config", "user.name", "CI Doctor")
    _git(target_dir, "add", ".")
    _git(target_dir, "commit", "-m", "Base victim_app (all tests passing)")

    for branch, (rel_path, old, new) in BUG_BRANCHES.items():
        _git(target_dir, "checkout", "-b", branch, "main")
        file_path = target_dir / rel_path
        if old:
            content = file_path.read_text(encoding="utf-8")
            file_path.write_text(content.replace(old, new, 1), encoding="utf-8")
        else:
            file_path.parent.mkdir(parents=True, exist_ok=True)
            file_path.write_text(new, encoding="utf-8")
        _git(target_dir, "add", rel_path)
        _git(target_dir, "commit", "-m", f"Plant bug for {branch}")

    _git(target_dir, "checkout", "main")


if __name__ == "__main__":
    dest = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("victim_repo_branched")
    create_branched_repo(dest)
    print(f"Created 10-branch victim repo at {dest}")
