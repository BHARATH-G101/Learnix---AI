"""Portable file paths for uploads, datasets and trained models.

Files live under DATA_DIR (backend/data by default). The database stores their location *relative* to that
folder (e.g. "uploads/ab12.pdf"), so a cloned copy of the project works on any computer and in any folder.
Older databases that still hold full paths from another machine are resolved by their uploads/datasets/models
part and converted to relative paths at start-up.
"""
from __future__ import annotations

import re
from pathlib import Path, PurePosixPath, PureWindowsPath

from app.core.config import get_settings

DATA_SUBDIRS = ("uploads", "datasets", "models")
_WINDOWS_ABS = re.compile(r"^[A-Za-z]:[\\/]|^\\\\")


def _parts(p: str) -> tuple[str, ...]:
    if _WINDOWS_ABS.match(p) or "\\" in p:
        return PureWindowsPath(p).parts
    return PurePosixPath(p).parts


def to_stored(path: Path | str) -> str:
    """Path to save in the database: relative to DATA_DIR when the file is inside it."""
    data = get_settings().data_dir.resolve()
    p = Path(path).resolve()
    try:
        return p.relative_to(data).as_posix()
    except ValueError:
        return str(p)


def resolve_stored(stored: str | None) -> Path | None:
    """Turn a stored path (relative, or absolute from any machine) into a real path on this computer."""
    if not stored:
        return None
    data = get_settings().data_dir
    is_abs = bool(_WINDOWS_ABS.match(stored)) or stored.startswith("/")
    if not is_abs:
        return data / Path(*_parts(stored))
    own = Path(stored)
    if own.is_absolute() and own.exists():
        return own
    parts = _parts(stored)
    for i in range(len(parts) - 1, -1, -1):  # last uploads/datasets/models segment wins
        if parts[i] in DATA_SUBDIRS:
            return data.joinpath(*parts[i:])
    return own


def portable(stored: str | None) -> str | None:
    """Convert any stored path to the relative form if it points inside DATA_DIR (used by the start-up migration)."""
    if not stored:
        return stored
    resolved = resolve_stored(stored)
    return to_stored(resolved) if resolved is not None else stored
