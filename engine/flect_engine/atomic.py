"""Atomic output: write to a temporary sibling, then rename into place.

On success the temporary name is renamed over the final name in one step; on
failure the temporary artifact is removed and the final name is left untouched.
This keeps a failed conversion from leaving a half-written file at the final
path (DESIGN.md §2 / CLI_SPEC.md §3 diff 2).

The temporary name keeps the final file's extension so tools that infer the
format from the extension (ffmpeg, rsvg-convert, Pillow) keep working.
"""

import os
import shutil
import tempfile
from contextlib import contextmanager
from pathlib import Path


def temp_path(final: Path) -> Path:
    """A unique, currently-absent temp path in the same directory as `final`.

    The name is `.<stem>.flect-tmp.<random><suffix>` so it is (a) recognisable
    as ours for cleanup, (b) in the same directory as `final` (same filesystem,
    so the final rename is atomic), and (c) still ends in `final.suffix` so
    extension-driven tools write the right format.
    """
    fd, name = tempfile.mkstemp(
        dir=str(final.parent),
        prefix=f".{final.stem}.flect-tmp.",
        suffix=final.suffix or "",
    )
    os.close(fd)
    os.unlink(name)  # hand the bare name to the writer; it (re)creates the file
    return Path(name)


@contextmanager
def atomic_file(final: Path):
    """Yield a temp path to write to; rename it to `final` on success.

    On failure the temp file is removed and `final` is never created or
    modified.
    """
    tmp = temp_path(final)
    try:
        yield tmp
        tmp.replace(final)
    except BaseException:
        tmp.unlink(missing_ok=True)
        raise


@contextmanager
def atomic_dir(final: Path):
    """Yield a temp directory to fill; rename it to `final` on success.

    On failure the temp directory tree is removed and `final` is never
    created.
    """
    tmp = Path(tempfile.mkdtemp(dir=str(final.parent), prefix=f".{final.name}."))
    try:
        yield tmp
        tmp.replace(final)
    except BaseException:
        shutil.rmtree(tmp, ignore_errors=True)
        raise
