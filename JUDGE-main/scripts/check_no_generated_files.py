#!/usr/bin/env python3
"""CI guard: fail if generated/cache files are committed to the repository.

Checks for patterns that must not be committed:
  - __pycache__/ directories with .pyc/.pyo files
  - .pytest_cache/ directories
  - .mypy_cache/ directories
  - node_modules/ directories
  - .next/ build output
  - dist/ build output
  - build/ build output
  - artifacts/proof/temp/ temp artifacts
  - *.egg-info/ directories

Usage:
    python scripts/check_no_generated_files.py [--root PATH]

Exits 1 if any prohibited generated files are found.
"""

from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path


# Patterns of committed files that must not exist.
# Each entry is a tuple of (description, glob_pattern_relative_to_root).
PROHIBITED_PATTERNS: list[tuple[str, str]] = [
    ("Python bytecode (.pyc)", "**/*.pyc"),
    ("Python bytecode (.pyo)", "**/*.pyo"),
    ("Python bytecode dir", "**/__pycache__"),
    ("pytest cache", "**/.pytest_cache"),
    ("mypy cache", "**/.mypy_cache"),
    ("npm modules", "**/node_modules"),
    ("Next.js build", "**/.next"),
    ("dist build output", "**/dist"),
    ("build output", "**/build"),
    ("egg-info", "**/*.egg-info"),
    ("proof temp artifacts", "**/artifacts/proof/temp"),
]

# Directories to always skip when walking
SKIP_DIRS: frozenset[str] = frozenset({
    ".git",
    ".venv",
    "venv",
    ".nox",
    ".tox",
})


def is_git_tracked(path: Path, root: Path) -> bool:
    """Return True if path is tracked by git."""
    try:
        result = subprocess.run(
            ["git", "ls-files", "--error-unmatch", str(path.relative_to(root))],
            cwd=str(root),
            capture_output=True,
            text=True,
        )
        return result.returncode == 0
    except Exception:
        return False


def check_committed_generated_files(root: Path) -> list[str]:
    """Return a list of committed generated files that should not be in the repo."""
    violations: list[str] = []

    # Use git ls-files to check tracked files
    try:
        result = subprocess.run(
            ["git", "ls-files"],
            cwd=str(root),
            capture_output=True,
            text=True,
            check=True,
        )
        tracked_files = set(result.stdout.strip().split("\n"))
    except (subprocess.CalledProcessError, FileNotFoundError):
        # If git is not available, fall back to filesystem scan
        print("WARNING: git not available, using filesystem scan", file=sys.stderr)
        tracked_files = None

    if tracked_files is not None:
        for filepath in tracked_files:
            if not filepath:
                continue
            path_parts = Path(filepath).parts
            for desc, pattern in PROHIBITED_PATTERNS:
                # Check if any part of the path matches a prohibited pattern
                for part in path_parts:
                    if part == "__pycache__":
                        violations.append(f"[{desc}] {filepath}")
                        break
                    if part == ".pytest_cache":
                        violations.append(f"[{desc}] {filepath}")
                        break
                    if part == ".mypy_cache":
                        violations.append(f"[{desc}] {filepath}")
                        break
                    if part == "node_modules":
                        violations.append(f"[{desc}] {filepath}")
                        break
                    if part == ".next":
                        violations.append(f"[{desc}] {filepath}")
                        break
                if filepath.endswith(".pyc") or filepath.endswith(".pyo"):
                    violations.append(f"[Python bytecode] {filepath}")
                    break
                if ".egg-info" in filepath and filepath.endswith(".egg-info"):
                    violations.append(f"[egg-info] {filepath}")
                    break
    else:
        # Filesystem scan fallback
        for desc, glob_pattern in PROHIBITED_PATTERNS:
            for match in root.glob(glob_pattern):
                # Skip .git, .venv, etc.
                parts = match.relative_to(root).parts
                if any(p in SKIP_DIRS for p in parts):
                    continue
                violations.append(f"[{desc}] {match.relative_to(root)}")

    return sorted(set(violations))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--root",
        default=".",
        help="Repository root to scan (default: current directory)",
    )
    args = parser.parse_args()
    root = Path(args.root).resolve()

    print(f"Checking for committed generated files in: {root}")
    violations = check_committed_generated_files(root)

    if violations:
        print(f"\n❌  FAIL: {len(violations)} committed generated file(s) found:\n")
        for v in violations:
            print(f"  {v}")
        print(
            "\nThese files must be removed from git tracking and added to .gitignore.\n"
            "Run: git rm -r --cached <path>"
        )
        return 1

    print(f"✅  PASS: No committed generated files found.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
