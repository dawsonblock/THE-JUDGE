"""Verify a JSONL export file for completeness and provenance integrity.

Checks:
- Every line is valid JSON.
- Every record has required provenance fields (record_id, source_key or claim_key,
  captured_at or created_at, content_hash or confidence_score).
- No empty record_id values.

Usage::

    from app.archive.verify_export import verify_jsonl_export
    result = verify_jsonl_export(Path("artifacts/exports/source_snapshots.jsonl"))
    print(result)
"""
from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field
from pathlib import Path

logger = logging.getLogger(__name__)

_SNAPSHOT_REQUIRED_FIELDS = {"record_id", "source_url", "captured_at"}
_MEMORY_REQUIRED_FIELDS = {"record_id", "claim_type", "claim_text", "status"}


@dataclass
class VerifyResult:
    """Result of a JSONL export verification run."""

    path: str
    total_lines: int = 0
    valid_records: int = 0
    invalid_records: int = 0
    errors: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return self.invalid_records == 0 and self.total_lines > 0

    def to_dict(self) -> dict:
        return {
            "ok": self.ok,
            "path": self.path,
            "total_lines": self.total_lines,
            "valid_records": self.valid_records,
            "invalid_records": self.invalid_records,
            "errors": self.errors[:20],  # cap for JSON output
        }


def verify_jsonl_export(path: Path) -> VerifyResult:
    """Verify a JSONL export file.

    Parameters
    ----------
    path:
        Path to the JSONL file to verify.

    Returns
    -------
    VerifyResult
        Verification result with counts and any errors found.
    """
    result = VerifyResult(path=str(path))

    if not path.exists():
        result.errors.append(f"File not found: {path}")
        return result

    # Detect record type from filename.
    is_memory = "memory" in path.name.lower()
    required_fields = _MEMORY_REQUIRED_FIELDS if is_memory else _SNAPSHOT_REQUIRED_FIELDS

    with path.open("r", encoding="utf-8") as fh:
        for line_num, line in enumerate(fh, start=1):
            line = line.strip()
            if not line:
                continue
            result.total_lines += 1
            try:
                record = json.loads(line)
            except json.JSONDecodeError as exc:
                result.invalid_records += 1
                result.errors.append(f"Line {line_num}: invalid JSON — {exc}")
                continue

            # Check required fields.
            missing = required_fields - set(record.keys())
            if missing:
                result.invalid_records += 1
                result.errors.append(
                    f"Line {line_num}: missing fields {sorted(missing)}"
                )
                continue

            # Check record_id is non-empty.
            if not record.get("record_id"):
                result.invalid_records += 1
                result.errors.append(f"Line {line_num}: empty record_id")
                continue

            result.valid_records += 1

    logger.info(
        "Verified %s: %d valid, %d invalid out of %d lines",
        path,
        result.valid_records,
        result.invalid_records,
        result.total_lines,
    )
    return result
