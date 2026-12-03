"""Video/audio operations via ffmpeg/ffprobe."""

import json
import shutil
import subprocess
from pathlib import Path

from . import settings
from .atomic import atomic_file
from .errors import ToolMissingError
from .naming import unique_output_path


def _require_ffmpeg() -> str:
    ff = shutil.which("ffmpeg")
    if ff is None:
        raise ToolMissingError("ffmpeg is not installed")
    return ff


def probe(src: Path) -> dict:
    fp = shutil.which("ffprobe")
    if fp is None:
        raise ToolMissingError("ffprobe is not installed")
    r = subprocess.run(
        [fp, "-v", "quiet", "-print_format", "json", "-show_format", "-show_streams", str(src)],
        check=True, capture_output=True, text=True,
    )
    return json.loads(r.stdout)


def convert(src: Path, to_ext: str) -> Path:
    ff = _require_ffmpeg()
    if not to_ext.startswith("."):
        to_ext = "." + to_ext
    out = unique_output_path(src, new_suffix=to_ext.lower())
    with atomic_file(out) as tmp:
        subprocess.run([ff, "-y", "-i", str(src), str(tmp)], check=True, capture_output=True)
    return out


def extract_audio(src: Path, to_ext: str = ".mp3") -> Path:
    ff = _require_ffmpeg()
    if not to_ext.startswith("."):
        to_ext = "." + to_ext
    out = unique_output_path(src, new_suffix=to_ext.lower(), stem_suffix="_audio")
    with atomic_file(out) as tmp:
        subprocess.run([ff, "-y", "-i", str(src), "-vn", str(tmp)], check=True, capture_output=True)
    return out


def extract_frame(src: Path, at_seconds: float = 0.0, to_ext: str = ".png") -> Path:
    ff = _require_ffmpeg()
    if not to_ext.startswith("."):
        to_ext = "." + to_ext
    out = unique_output_path(src, new_suffix=to_ext.lower(), stem_suffix="_frame")
    with atomic_file(out) as tmp:
        subprocess.run(
            [ff, "-y", "-ss", str(at_seconds), "-i", str(src), "-frames:v", "1", str(tmp)],
            check=True, capture_output=True,
        )
    return out


def compress_to_size(src: Path, target_bytes: int) -> Path:
    """Re-encode toward a target file size.

    target bitrate = target_bytes * 8 / duration, minus 128 kbps for audio.
    If the result exceeds the target, retry with the resolution scaled by 0.75,
    up to 3 attempts total. Returns the last result even if still over target.
    """
    ff = _require_ffmpeg()
    out = unique_output_path(src, new_suffix=".mp4", stem_suffix="_compressed")
    audio_kbps = settings.load_settings()["video_audio_bitrate_kbps"]
    scale = 1.0
    result = out
    with atomic_file(out) as tmp:
        for _attempt in range(3):
            info = probe(src)
            duration = float(info["format"]["duration"])
            total_kbps = target_bytes * 8 / duration / 1000
            video_kbps = max(8, int(total_kbps - audio_kbps))
            w = int(int(info["streams"][0]["width"]) * scale) // 2 * 2
            h = int(int(info["streams"][0]["height"]) * scale) // 2 * 2
            subprocess.run(
                [ff, "-y", "-i", str(src),
                 "-c:v", "libx264", "-b:v", f"{video_kbps}k",
                 "-vf", f"scale={w}:{h}",
                 "-c:a", "aac", "-b:a", f"{audio_kbps}k",
                 str(tmp)],
                check=True, capture_output=True,
            )
            if tmp.stat().st_size <= target_bytes:
                return out
            result = out
            scale *= 0.75
    return result


def trim(src: Path, start: float, end: float | None = None, accurate: bool = False) -> Path:
    """Trim [start, end]. Stream copy by default (fast, keyframe-aligned);
    accurate=True re-encodes for an exact cut (same trade-off as the original)."""
    ff = _require_ffmpeg()
    out = unique_output_path(src, stem_suffix="_trimmed")
    cmd = [ff, "-y"]
    if not accurate:
        cmd += ["-ss", str(start), "-i", str(src)]
    else:
        cmd += ["-i", str(src), "-ss", str(start)]
    if end is not None:
        cmd += ["-t", str(end - start)]
    if not accurate:
        cmd += ["-c", "copy"]
    with atomic_file(out) as tmp:
        cmd.append(str(tmp))
        subprocess.run(cmd, check=True, capture_output=True)
    return out


def rotate(src: Path, degrees: int) -> Path:
    """Rotate a video by 90/180/270 degrees clockwise.

    Pixels are really rotated with the transpose filter and the video is
    re-encoded (libx264); audio is stream-copied. No displaymatrix tag.
    """
    if degrees not in (90, 180, 270):
        raise ValueError(f"degrees must be 90, 180 or 270, got {degrees}")
    ff = _require_ffmpeg()
    out = unique_output_path(src, stem_suffix=f"_rot{degrees}")
    if degrees == 90:
        vf = "transpose=1"
    elif degrees == 270:
        vf = "transpose=2"
    else:
        vf = "transpose=1,transpose=1"
    with atomic_file(out) as tmp:
        subprocess.run(
            [ff, "-y", "-i", str(src), "-vf", vf, "-c:v", "libx264", "-c:a", "copy", str(tmp)],
            check=True, capture_output=True,
        )
    return out


def extract_subtitles(src: Path, index: int = 0) -> Path:
    """Extract an embedded subtitle stream as .srt beside the original.

    Raises ValueError when the file has no subtitle stream or index is out
    of range (checked with ffprobe beforehand).
    """
    info = probe(src)
    n = sum(1 for s in info.get("streams", []) if s.get("codec_type") == "subtitle")
    if index < 0 or index >= n:
        raise ValueError(
            f"no subtitle stream at index {index}: file has {n} subtitle stream(s)"
        )
    ff = _require_ffmpeg()
    out = unique_output_path(src, new_suffix=".srt")
    with atomic_file(out) as tmp:
        subprocess.run(
            [ff, "-y", "-i", str(src), "-map", f"0:s:{index}", str(tmp)],
            check=True, capture_output=True,
        )
    return out


def resize_video(
    src: Path,
    width: int | None = None,
    height: int | None = None,
    scale: float | None = None,
) -> Path:
    """Resize a video. Give scale, or width and/or height (aspect kept,
    odd dimensions rounded to even with -2)."""
    given = [v for v in (width, height, scale) if v is not None]
    if len(given) == 0 or scale is not None and (width is not None or height is not None):
        raise ValueError("specify exactly one of: scale, or width/height")
    ff = _require_ffmpeg()
    out = unique_output_path(src, stem_suffix="_resized")
    if scale is not None:
        vf = f"scale=iw*{scale}:ih*{scale}"
    else:
        vf = f"scale={width or -2}:{height or -2}"
    with atomic_file(out) as tmp:
        subprocess.run(
            [ff, "-y", "-i", str(src), "-vf", vf, "-c:a", "copy", str(tmp)],
            check=True, capture_output=True,
        )
    return out
