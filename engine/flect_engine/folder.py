"""Folder operations: tree, empty folders, duplicates, batch rename."""

import hashlib
import os
import re
import sys
import urllib.parse
from datetime import datetime, timezone
from pathlib import Path


def analyze(root: Path) -> dict:
    """Summarize a folder: total bytes, counts, and per-extension totals.

    by_extension is ordered by bytes descending. Extension-less files go
    under the "" key. Symlinked files are not counted (avoids double
    counting through links). Symlinked dirs are not followed (rglob
    follows them in pathlib >= 3.13; excluded via is_symlink check).
    """
    total_bytes = 0
    file_count = 0
    dir_count = 0
    by_ext: dict[str, dict] = {}

    for entry in root.rglob("*"):
        if entry.is_symlink():
            continue
        if entry.is_dir():
            dir_count += 1
            continue
        if not entry.is_file():
            continue
        size = entry.stat().st_size
        total_bytes += size
        file_count += 1
        ext = entry.suffix.lower().lstrip(".")
        bucket = by_ext.setdefault(ext, {"count": 0, "bytes": 0})
        bucket["count"] += 1
        bucket["bytes"] += size

    ordered = dict(sorted(by_ext.items(), key=lambda kv: -kv[1]["bytes"]))
    return {
        "total_bytes": total_bytes,
        "file_count": file_count,
        "dir_count": dir_count,
        "by_extension": ordered,
    }


def tree(root: Path) -> str:
    lines = [str(root)]

    def walk(d: Path, prefix: str):
        entries = sorted(d.iterdir(), key=lambda p: (p.is_file(), p.name))
        for i, e in enumerate(entries):
            last = i == len(entries) - 1
            lines.append(prefix + ("└── " if last else "├── ") + e.name)
            if e.is_dir():
                walk(e, prefix + ("    " if last else "│   "))

    walk(root, "")
    return "\n".join(lines)


def find_empty_dirs(root: Path) -> list[Path]:
    return sorted(
        (d for d in root.rglob("*") if d.is_dir() and not any(d.iterdir())),
        key=lambda p: len(p.parts),
        reverse=True,
    )


def _hash(path: Path, algo: str = "sha256") -> str:
    h = hashlib.new(algo)
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def find_duplicates(root: Path) -> list[list[Path]]:
    """Duplicate detection in three stages: size, hash, byte comparison."""
    by_size: dict[int, list[Path]] = {}
    # Sort the traversal: rglob order is filesystem-dependent, and the
    # duplicate groups (and which file trash_duplicates keeps) must be
    # deterministic across machines.
    for p in sorted(root.rglob("*"), key=lambda q: str(q)):
        if p.is_file():
            by_size.setdefault(p.stat().st_size, []).append(p)
    groups: list[list[Path]] = []
    for size, paths in by_size.items():
        if len(paths) < 2:
            continue
        by_hash: dict[str, list[Path]] = {}
        for p in paths:
            by_hash.setdefault(_hash(p), []).append(p)
        for hashed in by_hash.values():
            if len(hashed) < 2:
                continue
            # Final stage: byte-for-byte against the first of the group.
            first_bytes = hashed[0].read_bytes()
            confirmed = [hashed[0]] + [p for p in hashed[1:] if p.read_bytes() == first_bytes]
            if len(confirmed) >= 2:
                groups.append(confirmed)
    return groups


def plan_rename(
    root: Path,
    prefix: str = "",
    suffix: str = "",
    numbering: bool = False,
    pattern: str | None = None,
    replacement: str = "",
) -> list[tuple[Path, Path]]:
    """Build a rename plan (does not execute). Numbering is 001, 002, ...
    With pattern, names are rewritten via re.sub(pattern, replacement)."""
    files = sorted(p for p in root.iterdir() if p.is_file())
    plan = []
    for i, p in enumerate(files, start=1):
        if pattern is not None:
            target = p.with_name(re.sub(pattern, replacement, p.name))
        else:
            num = f"{i:03d}_" if numbering else ""
            target = p.with_name(f"{prefix}{num}{p.stem}{suffix}{p.suffix}")
        if target != p:
            plan.append((p, target))
    return plan


def execute_rename(plan: list[tuple[Path, Path]]) -> list[Path]:
    """Run a rename plan all-or-nothing.

    Every pair is validated first: if any source is missing or any target
    already exists, nothing is renamed and ValueError is raised.
    """
    for src, dst in plan:
        if not src.exists():
            raise ValueError(f"missing source: {src}")
        if dst.exists():
            raise ValueError(f"target already exists: {dst}")
    done: list[Path] = []
    try:
        for src, dst in plan:
            src.rename(dst)
            done.append(dst)
    except OSError:
        # Roll back what was already renamed so a failure never half-applies.
        for s, d in plan[: len(done)]:
            d.rename(s)
        raise
    return done


def trash_path(path: Path) -> Path:
    """Move a file or directory to the platform trash.

    Linux follows the freedesktop XDG trash: entries land in
    $XDG_DATA_HOME/Trash/files (or ~/.local/share/Trash/files) with a
    .trashinfo record in ../info. macOS uses the native ~/.Trash (flat,
    no .trashinfo). Setting XDG_DATA_HOME always selects the XDG layout,
    so Linux users can redirect the trash and tests can isolate it.
    Same-name collisions get " (2)", " (3)" numbering.
    """
    data_home = os.environ.get("XDG_DATA_HOME")
    if data_home:
        return _trash_xdg(path, Path(data_home) / "Trash")
    if sys.platform == "darwin":
        return _trash_flat(path, Path.home() / ".Trash")
    return _trash_xdg(path, Path.home() / ".local" / "share" / "Trash")


def _trash_xdg(path: Path, trash_root: Path) -> Path:
    """Move to an XDG-style trash (files/ + info/ + .trashinfo record)."""
    files_dir = trash_root / "files"
    info_dir = trash_root / "info"
    files_dir.mkdir(parents=True, exist_ok=True)
    info_dir.mkdir(parents=True, exist_ok=True)

    target = _trash_target(files_dir, path)
    abs_path = path.resolve()
    mtime = datetime.fromtimestamp(path.stat().st_mtime, tz=timezone.utc)
    info = (
        "[Trash Info]\n"
        f"Path={urllib.parse.quote(str(abs_path))}\n"
        f"DeletionDate={mtime.strftime('%Y-%m-%dT%H:%M:%S')}\n"
    )
    path.rename(target)
    (info_dir / f"{target.name}.trashinfo").write_text(info, encoding="utf-8")
    return target


def _trash_flat(path: Path, trash_root: Path) -> Path:
    """Move to a flat trash directory (macOS ~/.Trash)."""
    trash_root.mkdir(parents=True, exist_ok=True)
    target = _trash_target(trash_root, path)
    path.rename(target)
    return target


def _trash_target(dirpath: Path, path: Path) -> Path:
    """Collision-free target name for `path` inside `dirpath`."""
    target = dirpath / path.name
    n = 2
    while target.exists():
        target = dirpath / f"{path.stem} ({n}){path.suffix}"
        n += 1
    return target


def trash_duplicates(folder: Path) -> list[Path]:
    """Trash all but the first of each duplicate group."""
    trashed: list[Path] = []
    for group in find_duplicates(folder):
        for p in group[1:]:
            trashed.append(trash_path(p))
    return trashed
