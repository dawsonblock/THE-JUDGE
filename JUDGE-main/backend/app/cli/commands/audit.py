"""judgectl audit — CI guard runners."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import click

from app.cli.output import emit

_PROJECT_ROOT = Path(__file__).parents[4]
_SCRIPT_DIR = _PROJECT_ROOT / "scripts"


def _run_guard(script: Path, *args: str) -> dict:
    """Run a single guard script and return a structured result dict."""
    result = subprocess.run(
        [sys.executable, str(script), *args],
        capture_output=True,
        text=True,
        cwd=str(_PROJECT_ROOT),
    )
    return {
        "script": script.name,
        "returncode": result.returncode,
        "ok": result.returncode == 0,
        "stdout": result.stdout.strip(),
        "stderr": result.stderr.strip(),
    }


@click.group()
def audit() -> None:
    """CI guard runners."""


@audit.command("guards")
@click.pass_context
def audit_guards(ctx: click.Context) -> None:
    """Run all CI guard scripts and report pass/fail."""
    as_json: bool = ctx.obj.get("as_json", False)

    results = [
        _run_guard(
            _SCRIPT_DIR / "check_statuses.py",
            "--root", "backend/app",
        ),
        _run_guard(
            _SCRIPT_DIR / "check_source_keys.py",
            "--root", "backend/app",
            "--repo-root", ".",
        ),
        _run_guard(_SCRIPT_DIR / "validate_workflows.py"),
    ]

    all_ok = all(r["ok"] for r in results)
    emit(
        {"guards": results, "all_passed": all_ok},
        ok=all_ok,
        command="audit.guards",
        as_json=as_json,
    )
    if not all_ok:
        raise SystemExit(1)
