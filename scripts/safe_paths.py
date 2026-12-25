#!/usr/bin/env python3
"""Path validation helpers for local CLI tools.

Restricts untrusted command-line paths to the repository root (and, when
explicitly enabled, the dedicated temporary workspace root).
"""

from __future__ import annotations

import tempfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
TMP_ROOT = (Path(tempfile.gettempdir()).resolve() / "opencode").resolve()
DEFAULT_BASES = (REPO_ROOT,)
TMP_BASES = (REPO_ROOT, TMP_ROOT)


def _normalize_bases(bases):
    if isinstance(bases, (str, Path)):
        bases = (bases,)
    return tuple(Path(base).resolve() for base in bases)


def _resolve_within(raw, bases=DEFAULT_BASES):
    value = str(raw)
    if not value or "\x00" in value:
        raise ValueError("invalid path")
    resolved = Path(value).resolve()
    if not any(resolved.is_relative_to(base) for base in _normalize_bases(bases)):
        raise ValueError(f"path outside allowed root: {raw}")
    return resolved


def safe_input_path(raw, bases=DEFAULT_BASES, must_exist=True):
    resolved = _resolve_within(raw, bases)
    if must_exist and not resolved.is_file():
        raise ValueError(f"not a file: {raw}")
    return resolved


def safe_output_path(raw, bases=DEFAULT_BASES):
    resolved = _resolve_within(raw, bases)
    if resolved.exists() and resolved.is_dir():
        raise ValueError(f"path is a directory: {raw}")
    return resolved


def safe_output_dir(raw, bases=DEFAULT_BASES):
    resolved = _resolve_within(raw, bases)
    if resolved.exists() and not resolved.is_dir():
        raise ValueError(f"not a directory: {raw}")
    return resolved


def safe_name(name):
    value = str(name)
    if (
        not value.strip()
        or value in {".", ".."}
        or any(char in value for char in "/\\\x00")
    ):
        raise ValueError(f"invalid name: {name!r}")
    return value
