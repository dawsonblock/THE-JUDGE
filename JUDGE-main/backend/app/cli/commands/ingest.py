"""judgectl ingest — run and check ingestion jobs."""

from __future__ import annotations

from datetime import datetime, timezone

import click

from app.cli.db import get_db_session
from app.cli.output import emit, emit_error
from app.ingestion.statuses import RUNNING
from app.models.entities import IngestionRun, SourceRegistry


@click.group()
def ingest() -> None:
    """Ingestion run management."""


@ingest.command("enqueue")
@click.argument("source_key")
@click.pass_context
def ingest_enqueue(ctx: click.Context, source_key: str) -> None:
    """Enqueue an ingestion job for SOURCE_KEY (preferred for production use)."""
    as_json: bool = ctx.obj.get("as_json", False)
    with get_db_session() as db:
        row = db.query(SourceRegistry).filter_by(source_key=source_key).first()
        if row is None:
            emit_error(
                f"Source '{source_key}' not found.",
                command="ingest.enqueue",
                error_code="SOURCE_NOT_FOUND",
                next_action="Run 'judgectl sources list' to see available sources.",
                source_key=source_key,
                as_json=as_json,
            )
            raise SystemExit(1)
        if row.source_class != "machine_ingest":
            emit_error(
                f"Source '{source_key}' cannot be enqueued (source_class={row.source_class!r}).",
                command="ingest.enqueue",
                error_code="SOURCE_NOT_RUNNABLE",
                next_action="Only sources with source_class='machine_ingest' can be enqueued.",
                source_key=source_key,
                source_class=row.source_class,
                as_json=as_json,
            )
            raise SystemExit(1)
    # In this runtime, enqueue is a thin wrapper that records intent.
    # A real deployment would push to a task queue (Celery, ARQ, etc.).
    emit(
        {
            "source_key": source_key,
            "status": "enqueued",
            "note": "Use 'judgectl ingest run SOURCE_KEY --sync' for synchronous execution.",
        },
        ok=True,
        command="ingest.enqueue",
        as_json=as_json,
    )


@ingest.command("run")
@click.argument("source_key")
@click.option("--limit", default=None, type=int, help="Max items to ingest.")
@click.option("--sync", is_flag=True, default=True, help="Run synchronously (default; use for local debug).")
@click.pass_context
def ingest_run(ctx: click.Context, source_key: str, limit: int | None, sync: bool) -> None:
    """Run ingestion for SOURCE_KEY (synchronous by default; use --sync for local debug)."""
    # Lightweight registry-control import — no adapter chain triggered here.
    from app.ingestion.source_registry_ctl import check_ingestion_allowed

    as_json: bool = ctx.obj.get("as_json", False)

    with get_db_session() as db:
        row = db.query(SourceRegistry).filter_by(source_key=source_key).first()
        if row is None:
            emit_error(
                f"Source '{source_key}' not found.",
                command="ingest.run",
                error_code="SOURCE_NOT_FOUND",
                next_action="Run 'judgectl sources list' to see available sources.",
                source_key=source_key,
                as_json=as_json,
            )
            raise SystemExit(1)

        if row.source_class != "machine_ingest":
            emit_error(
                f"Source '{source_key}' cannot be run directly (source_class={row.source_class!r}).",
                command="ingest.run",
                error_code="SOURCE_NOT_RUNNABLE",
                next_action="Only sources with source_class='machine_ingest' can be run via judgectl.",
                source_key=source_key,
                source_class=row.source_class,
                as_json=as_json,
            )
            raise SystemExit(1)

        allowed, reason = check_ingestion_allowed(row)
        if not allowed:
            emit_error(
                reason,
                command="ingest.run",
                error_code="SOURCE_NOT_RUNNABLE",
                next_action=(
                    f"Enable the source first: judgectl sources enable {source_key} --yes"
                ),
                source_key=source_key,
                source_class=row.source_class,
                as_json=as_json,
            )
            raise SystemExit(1)

        # All gates passed — now safe to import heavy adapter deps (may pull in bs4, etc.)
        from app.core.config import get_settings
        from app.ingestion.source_adapter_factory import build_adapter
        from app.ingestion.source_runner import persist_ingestion_result

        settings = get_settings()
        adapter = build_adapter(row, settings)
        if adapter is None:
            emit_error(
                f"No adapter registered for source '{source_key}'.",
                command="ingest.run",
                error_code="NO_ADAPTER",
                next_action="Verify the source's parser field in the source registry.",
                source_key=source_key,
                as_json=as_json,
            )
            raise SystemExit(1)

        run = IngestionRun(
            source_name=source_key,
            started_at=datetime.now(timezone.utc),
            status=RUNNING,
        )
        db.add(run)
        db.commit()
        db.refresh(run)
        run_id = run.id

        try:
            result = adapter.run()
            persist_ingestion_result(db=db, source=row, run_record=run, result=result)
        except Exception as exc:
            from app.ingestion.statuses import FAILED

            run.status = FAILED
            run.finished_at = datetime.now(timezone.utc)
            db.commit()
            emit_error(
                str(exc),
                command="ingest.run",
                error_code="RUN_FAILED",
                next_action=(
                    f"Check logs. Use 'judgectl ingest status {run_id}' for details."
                ),
                source_key=source_key,
                run_id=run_id,
                as_json=as_json,
            )
            raise SystemExit(1)

        db.refresh(run)
        emit(
            {
                "run_id": run_id,
                "source_key": source_key,
                "status": run.status,
                "persisted_count": run.persisted_count,
                "error_count": run.error_count,
            },
            ok=True,
            command="ingest.run",
            as_json=as_json,
        )


@ingest.command("status")
@click.argument("run_id", type=int)
@click.pass_context
def ingest_status(ctx: click.Context, run_id: int) -> None:
    """Show status for ingestion run RUN_ID."""
    as_json: bool = ctx.obj.get("as_json", False)

    with get_db_session() as db:
        run = db.query(IngestionRun).filter_by(id=run_id).first()

    if run is None:
        emit_error(
            f"Run {run_id} not found.",
            command="ingest.status",
            error_code="RUN_NOT_FOUND",
            next_action="Verify the run_id is correct.",
            run_id=run_id,
            as_json=as_json,
        )
        raise SystemExit(1)

    data = {
        "run_id": run.id,
        "source_name": run.source_name,
        "status": run.status,
        "started_at": run.started_at,
        "finished_at": run.finished_at,
        "fetched_count": run.fetched_count,
        "parsed_count": run.parsed_count,
        "persisted_count": run.persisted_count,
        "skipped_count": run.skipped_count,
        "error_count": run.error_count,
        "pipeline_stage": run.pipeline_stage,
        "quarantine_reason": run.quarantine_reason,
    }
    emit(data, ok=True, command="ingest.status", as_json=as_json)
