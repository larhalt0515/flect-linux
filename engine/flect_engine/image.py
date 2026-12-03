"""Image operations via Pillow. Originals are never modified."""

import io
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

from PIL import Image

from . import settings
from .atomic import atomic_file
from .errors import ToolMissingError
from .naming import unique_output_path

_FORMAT_BY_EXT = {
    ".png": "PNG",
    ".jpg": "JPEG",
    ".jpeg": "JPEG",
    ".webp": "WEBP",
    ".gif": "GIF",
    ".ico": "ICO",
    ".bmp": "BMP",
}


def _save(img: Image.Image, out: Path, **kw) -> Path:
    fmt = _FORMAT_BY_EXT.get(out.suffix.lower())
    if fmt is None:
        raise ValueError(f"unsupported output format: {out.suffix}")
    if fmt == "JPEG" and img.mode not in ("RGB", "L"):
        img = img.convert("RGB")
    with atomic_file(out) as tmp:
        img.save(tmp, format=fmt, **kw)
    return out


def convert(src: Path, to_ext: str) -> Path:
    if not to_ext.startswith("."):
        to_ext = "." + to_ext
    out = unique_output_path(src, new_suffix=to_ext.lower())
    with Image.open(src) as img:
        return _save(img.copy(), out)


def resize(src: Path, percent: float | None = None, width: int | None = None, height: int | None = None) -> Path:
    with Image.open(src) as img:
        w, h = img.size
        if percent is not None:
            new_size = (max(1, round(w * percent / 100)), max(1, round(h * percent / 100)))
        else:
            ratio = (width / w) if width else (height / h)
            new_size = (width or round(w * ratio), height or round(h * ratio))
        out = unique_output_path(src, stem_suffix="_resized")
        return _save(img.resize(new_size, Image.LANCZOS), out)


def rotate(src: Path, degrees: float) -> Path:
    with Image.open(src) as img:
        out = unique_output_path(src, stem_suffix="_rotated")
        return _save(img.rotate(-degrees, expand=True, resample=Image.BICUBIC), out)


def strip_metadata(src: Path) -> Path:
    with Image.open(src) as img:
        clean = Image.new(img.mode, img.size)
        clean.putdata(list(img.getdata()))
        out = unique_output_path(src, stem_suffix="_nometa")
        return _save(clean, out)


def remove_background_color(
    src: Path, color: tuple[int, int, int] | None = None, tolerance: int = 32
) -> Path:
    """Make pixels close to a key color transparent. Output is always PNG."""
    with Image.open(src) as img:
        rgba = img.convert("RGBA")
        if color is None:
            color = rgba.getpixel((0, 0))[:3]
        px = rgba.load()
        w, h = rgba.size
        tol_sq = tolerance * tolerance
        for y in range(h):
            for x in range(w):
                r, g, b, a = px[x, y]
                dr, dg, db = r - color[0], g - color[1], b - color[2]
                if dr * dr + dg * dg + db * db <= tol_sq:
                    px[x, y] = (r, g, b, 0)
        out = unique_output_path(src, new_suffix=".png", stem_suffix="_transparent")
        with atomic_file(out) as tmp:
            rgba.save(tmp, format="PNG")
        return out


def compress_to_size(src: Path, target_bytes: int, start_quality: int | None = None) -> Path:
    """Compress toward a target file size with a quality ladder (JPEG/WebP out).

    start_quality defaults to the configured jpeg_quality (settings.json).
    """
    if start_quality is None:
        start_quality = settings.load_settings()["jpeg_quality"]
    qualities = [q for q in (90, 80, 70, 60, 50, 40, 30, 20, 10) if q <= start_quality]
    if not qualities:
        qualities = [10]
    with Image.open(src) as img:
        rgb = img.convert("RGB")
    for quality in qualities:
        buf = io.BytesIO()
        rgb.save(buf, format="JPEG", quality=quality)
        if buf.tell() <= target_bytes or quality == 10:
            out = unique_output_path(src, new_suffix=".jpg", stem_suffix="_compressed")
            with atomic_file(out) as tmp:
                tmp.write_bytes(buf.getvalue())
            return out
    raise AssertionError("unreachable")


def ocr(src: Path, lang: str | None = None) -> Path:
    """OCR an image with the tesseract CLI. Output is <stem>.txt."""
    if shutil.which("tesseract") is None:
        raise ToolMissingError("tesseract is not installed")
    if lang is None:
        lang = settings.load_settings()["ocr_lang"]
    if lang is None:
        langs = _tesseract_langs()
        if "jpn" in langs:
            lang = "jpn+eng"
        else:
            lang = "eng"
    out = unique_output_path(src, new_suffix=".txt")
    fd, base = tempfile.mkstemp(dir=str(out.parent), prefix=f".{out.stem}.flect-tmp.")
    os.close(fd)
    os.unlink(base)
    tmp_out = Path(base + ".txt")
    try:
        subprocess.run(
            ["tesseract", str(src), base, "-l", lang],
            check=True, capture_output=True,
        )
        tmp_out.replace(out)
    except BaseException:
        tmp_out.unlink(missing_ok=True)
        raise
    return out


def _tesseract_langs() -> set[str]:
    r = subprocess.run(
        ["tesseract", "--list-langs"], check=True, capture_output=True, text=True
    )
    return {
        line.strip()
        for line in r.stdout.splitlines()
        if line.strip() and not line.startswith("List of available")
    }


def to_ico(src: Path, sizes: tuple[int, ...] = (16, 24, 32, 48, 64, 128, 256)) -> Path:
    """Create an .ico with the given sizes. A non-square source is centred
    on a square canvas of the largest size first (Pillow ICO `sizes`)."""
    with Image.open(src) as img:
        img = img.convert("RGBA")
        w, h = img.size
        largest = max(sizes)
        if w != h:
            canvas = Image.new("RGBA", (largest, largest), (0, 0, 0, 0))
            scale = min(largest / w, largest / h)
            nw, nh = max(1, round(w * scale)), max(1, round(h * scale))
            resized = img.resize((nw, nh), Image.LANCZOS)
            canvas.paste(resized, ((largest - nw) // 2, (largest - nh) // 2))
            img = canvas
        out = unique_output_path(src, new_suffix=".ico")
        with atomic_file(out) as tmp:
            img.save(tmp, format="ICO", sizes=[(s, s) for s in sizes])
    return out


def exif_view(src: Path) -> dict:
    """Return EXIF as {tag name: str(value)}. Empty dict when no EXIF."""
    with Image.open(src) as img:
        exif = img.getexif()
        return {Image.ExifTags.TAGS.get(k, k): str(v) for k, v in exif.items()}


def svg_to_png(src: Path, width: int | None = None) -> Path:
    """Rasterize an SVG with the rsvg-convert CLI. Output is <stem>.png."""
    rsvg = shutil.which("rsvg-convert")
    if rsvg is None:
        raise ToolMissingError("rsvg-convert is not installed")
    out = unique_output_path(src, new_suffix=".png")
    with atomic_file(out) as tmp:
        cmd = [rsvg, "-o", str(tmp)]
        if width is not None:
            cmd += ["-w", str(width)]
        cmd.append(str(src))
        subprocess.run(cmd, check=True, capture_output=True)
    return out
