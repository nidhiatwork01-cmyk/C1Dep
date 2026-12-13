"""Command-line interface for CI Doctor."""

from __future__ import annotations

import uuid
from pathlib import Path
from typing import Annotated

import typer

from ci_doctor.agent.core import DiagnoseAgent
from ci_doctor.config import Settings, load_settings
from ci_doctor.llm.anthropic_client import AnthropicClient
from ci_doctor.llm.base import LLMClient
from ci_doctor.llm.groq_client import GroqClient
from ci_doctor.publish.base import ProposedEdit, PRPublisher
from ci_doctor.publish.github_pr import GitHubPRPublisher, format_diagnosis_comment
from ci_doctor.sources.file_source import FileLogSource

app = typer.Typer(
    name="ci-doctor",
    help="Diagnose failed Python GitHub Actions runs and propose minimal fixes.",
    no_args_is_help=True,
)


def run_diagnosis(
    *,
    log_file: Path,
    run_id: str,
    prompt_name: str,
    settings: Settings,
    llm: LLMClient | None = None,
    publisher: PRPublisher | None = None,
    repository: str = "",
    pr_number: int = 0,
) -> tuple[int, str]:
    """Execute a single diagnosis run, optionally publish, and return (exit_code, json_output)."""
    if not settings.model.strip():
        return 2, '{"error": "CIDOCTOR_MODEL environment variable is required."}'

    resolved_llm: LLMClient
    if llm is not None:
        resolved_llm = llm
    elif settings.anthropic_api_key is not None:
        resolved_llm = AnthropicClient(api_key=settings.anthropic_api_key.get_secret_value())
    elif settings.groq_api_key is not None:
        resolved_llm = GroqClient(api_key=settings.groq_api_key.get_secret_value())
    else:
        msg = "Set ANTHROPIC_API_KEY or GROQ_API_KEY in your environment."
        raise ValueError(msg)

    source = FileLogSource(log_file, repository=repository)
    run_logs = source.fetch_logs(run_id)
    agent = DiagnoseAgent(llm=resolved_llm, settings=settings, prompt_name=prompt_name)
    result = agent.diagnose(run_logs)

    if publisher is not None or (settings.publish and repository and pr_number > 0):
        gh_token = (
            settings.github_token.get_secret_value() if settings.github_token is not None else None
        )
        resolved_publisher: PRPublisher = (
            publisher
            if publisher is not None
            else GitHubPRPublisher(
                repository=repository,
                issue_number=pr_number if pr_number > 0 else None,
                token=gh_token,
            )
        )
        edits = (
            [
                ProposedEdit(file_path=e.file_path, description=e.description, diff=e.diff)
                for e in result.diagnosis.proposed_edits
            ]
            if result.diagnosis is not None
            else []
        )
        resolved_publisher.publish_diagnosis(
            run_id=result.run_id,
            body_markdown=format_diagnosis_comment(result),
            edits=edits,
            dry_run=not settings.publish,
        )

    exit_code = 0 if result.status in {"success", "out_of_scope"} else 1
    return exit_code, result.model_dump_json(indent=2)


@app.command()
def diagnose(
    log_file: Annotated[
        Path,
        typer.Option("--log-file", exists=True, dir_okay=False, readable=True),
    ],
    run_id: Annotated[str, typer.Option("--run-id")] = "",
    prompt: Annotated[str, typer.Option("--prompt")] = "v1_baseline",
    model: Annotated[str, typer.Option("--model")] = "",
    publish: Annotated[
        bool,
        typer.Option("--publish/--dry-run", help="Dry-run is the default."),
    ] = False,
    repo: Annotated[str, typer.Option("--repo")] = "",
    pr_number: Annotated[int, typer.Option("--pr-number")] = 0,
) -> None:
    """Diagnose a failed CI log file and print a JSON RunResult."""
    settings = load_settings()
    updates: dict[str, object] = {"publish": publish}
    if model.strip():
        updates["model"] = model.strip()
    effective_settings = settings.model_copy(update=updates)

    effective_run_id = run_id.strip() or uuid.uuid4().hex[:12]
    try:
        exit_code, output = run_diagnosis(
            log_file=log_file,
            run_id=effective_run_id,
            prompt_name=prompt,
            settings=effective_settings,
            repository=repo,
            pr_number=pr_number,
        )
    except (ValueError, ImportError) as exc:
        typer.echo(f"Configuration error: {exc}", err=True)
        raise typer.Exit(code=2) from exc

    typer.echo(output)
    raise typer.Exit(code=exit_code)


@app.command()
def ui(
    port: Annotated[int, typer.Option("--port")] = 8765,
    no_browser: Annotated[bool, typer.Option("--no-browser")] = False,
) -> None:
    """Launch the interactive CI Doctor web dashboard."""
    from ci_doctor.ui import launch_ui

    launch_ui(port=port, open_browser=not no_browser)


@app.command()
def version() -> None:
    """Print CI Doctor version."""
    from ci_doctor import __version__

    typer.echo(f"ci-doctor {__version__}")
