"""Output path resolution: beside the original, never overwriting."""

from pathlib import Path


def unique_output_path(src: Path, new_suffix: str | None = None, stem_suffix: str = "") -> Path:
    """Return a path next to `src` that does not exist yet.

    Collision rule (same as the original Flect): append " (2)", " (3)", ...
    to the stem. The original file itself is never a valid output.
    """
    suffix = new_suffix if new_suffix is not None else src.suffix
    stem = src.stem + stem_suffix
    candidate = src.with_name(stem + suffix)
    n = 2
    while candidate.exists() or candidate == src:
        candidate = src.with_name(f"{stem} ({n}){suffix}")
        n += 1
    return candidate
