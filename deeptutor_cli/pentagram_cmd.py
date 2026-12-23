"""CLI commands for Pentagram Wave 2 snapshot ingestion and Anki lapse pull-back."""

from __future__ import annotations

import asyncio
from pathlib import Path

import typer

from deeptutor.extensions.pentagram.cli_output import (
    EXIT_OK,
    EXIT_RUNTIME_ERROR,
    EXIT_VALIDATION_ERROR,
    emit_cli_result,
)


def register(pentagram_app: typer.Typer) -> None:
    """Register ``deeptutor pentagram`` subcommands."""

    @pentagram_app.command("ingest-snapshot")
    def ingest_snapshot(
        snapshot_path: Path = typer.Argument(..., help="Path to Markdown or JSON study snapshot."),
        path_id: str | None = typer.Option(
            None, "--path-id", help="Optional LearningProgress path ID to sync."
        ),
        fmt: str = typer.Option("text", "--format", "-f", help="Output format: text | json."),
        json_flag: bool = typer.Option(False, "--json", help="Emit JSON output envelope."),
    ) -> None:
        """Ingest a one-shot Gemini Notebook / Antigravity study snapshot into DeepTutor."""
        if not snapshot_path.is_file():
            code = emit_cli_result(
                None,
                fmt=fmt,
                json_flag=json_flag,
                ok=False,
                error=f"Snapshot file not found: {snapshot_path}",
                exit_code=EXIT_VALIDATION_ERROR,
            )
            raise typer.Exit(code=code)

        from deeptutor.extensions.pentagram.snapshots import StudySnapshotStore

        try:
            raw = snapshot_path.read_text(encoding="utf-8-sig")
            format_hint = "json" if snapshot_path.suffix.lower() == ".json" else "markdown"
            learning_store = None
            if path_id:
                from deeptutor.learning.storage import LearningStore

                learning_store = LearningStore()
            result = StudySnapshotStore().ingest(
                raw,
                format_hint=format_hint,
                learning_store=learning_store,
                path_id=path_id,
            )
        except Exception as exc:
            code = emit_cli_result(
                None,
                fmt=fmt,
                json_flag=json_flag,
                ok=False,
                error=str(exc),
                exit_code=EXIT_RUNTIME_ERROR,
            )
            raise typer.Exit(code=code)

        code = emit_cli_result(
            result,
            fmt=fmt,
            json_flag=json_flag,
            ok=True,
            exit_code=EXIT_OK,
            text_renderer=lambda d: typer.echo(
                f"Ingested snapshot {d['xref_id']} (cluster={d['cluster_slug'] or '-'}, depth={d['mastery_depth']:.2f})"
            ),
        )
        raise typer.Exit(code=code)

    @pentagram_app.command("sync-lapses")
    def sync_lapses(
        path_id: str | None = typer.Option(
            None, "--path-id", help="Optional LearningProgress path ID."
        ),
        min_lapses: int = typer.Option(
            1, "--min-lapses", min=0, help="Minimum card lapses to pull back."
        ),
        fmt: str = typer.Option("text", "--format", "-f", help="Output format: text | json."),
        json_flag: bool = typer.Option(False, "--json", help="Emit JSON output envelope."),
    ) -> None:
        """Pull lapsed / leech cards from Anki (:8765 / :8766) into DeepTutor mastery evidence."""
        from deeptutor.extensions.pentagram.anki_proxy import sync_anki_lapses
        from deeptutor.learning.storage import LearningStore

        try:
            store = LearningStore()
            result = asyncio.run(
                sync_anki_lapses(
                    learning_store=store,
                    path_id=path_id,
                    min_lapses=min_lapses,
                )
            )
        except Exception as exc:
            code = emit_cli_result(
                None,
                fmt=fmt,
                json_flag=json_flag,
                ok=False,
                error=str(exc),
                exit_code=EXIT_RUNTIME_ERROR,
            )
            raise typer.Exit(code=code)

        code = emit_cli_result(
            result,
            fmt=fmt,
            json_flag=json_flag,
            ok=True,
            exit_code=EXIT_OK,
            text_renderer=lambda d: typer.echo(
                f"Anki lapse sync: found={d['lapsed_count']}, evidence_added={d['evidence_added']}, bridge_flushed={d['bridge_flushed']}"
            ),
        )
        raise typer.Exit(code=code)
