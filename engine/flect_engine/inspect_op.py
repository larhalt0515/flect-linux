"""Inspect: detect the real format from magic bytes, ignoring the extension."""

from pathlib import Path

# (prefix bytes, format name, typical extensions)
_SIGNATURES: list[tuple[bytes, str, set[str]]] = [
    (b"\x89PNG\r\n\x1a\n", "PNG", {".png"}),
    (b"\xff\xd8\xff", "JPEG", {".jpg", ".jpeg"}),
    (b"GIF87a", "GIF", {".gif"}),
    (b"GIF89a", "GIF", {".gif"}),
    (b"%PDF-", "PDF", {".pdf"}),
    (b"PK\x03\x04", "ZIP", {".zip", ".jar", ".docx", ".xlsx", ".odt"}),
    (b"7z\xbc\xaf\x27\x1c", "7z", {".7z"}),
    (b"Rar!\x1a\x07", "RAR", {".rar"}),
    (b"\x1f\x8b", "gzip", {".gz", ".tgz"}),
    (b"ID3", "MP3", {".mp3"}),
    (b"\xff\xfb", "MP3", {".mp3"}),
    (b"OggS", "Ogg", {".ogg", ".ogv", ".opus"}),
    (b"fLaC", "FLAC", {".flac"}),
    (b"\x1a\x45\xdf\xa3", "Matroska/WebM", {".mkv", ".webm", ".mka"}),
]

_RIFF_TYPES = {b"WEBP": ("WebP", {".webp"}), b"WAVE": ("WAV", {".wav"}), b"AVI ": ("AVI", {".avi"})}
_FTYP_BRANDS = {b"heic", b"heix", b"mif1", b"msf1"}
_MP4_BRANDS = {b"isom", b"iso2", b"mp41", b"mp42", b"avc1", b"M4V ", b"M4A "}


def detect_format(path: Path) -> str | None:
    """Return the detected format name, or None when unknown/binary."""
    with open(path, "rb") as f:
        head = f.read(16)
    for sig, name, _ in _SIGNATURES:
        if head.startswith(sig):
            return name
    if head[:4] == b"RIFF" and len(head) >= 12:
        kind = _RIFF_TYPES.get(head[8:12])
        if kind:
            return kind[0]
    if head[4:8] == b"ftyp" and len(head) >= 12:
        brand = head[8:12]
        if brand in _FTYP_BRANDS:
            return "HEIC"
        if brand in _MP4_BRANDS:
            return "MP4"
        return "ISO-BMFF"
    return None


def _expected_extensions(fmt: str) -> set[str]:
    for sig, name, exts in _SIGNATURES:
        if name == fmt:
            return exts
    for name, exts in _RIFF_TYPES.values():
        if name == fmt:
            return exts
    return {"HEIC": {".heic", ".heif"}, "MP4": {".mp4", ".m4v", ".m4a", ".mov"}}.get(fmt, set())


def inspect_file(path: Path) -> dict:
    """Inspect one file: size, extension, detected format, mismatch flag."""
    fmt = detect_format(path)
    ext = path.suffix.lower()
    result = {
        "path": str(path),
        "size": path.stat().st_size,
        "extension": ext or "(none)",
        "detected": fmt,
    }
    if fmt is None:
        # Fall back: is it plausibly text?
        try:
            path.read_bytes()[:4096].decode("utf-8")
            result["detected"] = "text (UTF-8)"
        except (UnicodeDecodeError, OSError):
            result["detected"] = "unknown binary"
        result["mismatch"] = False
    else:
        expected = _expected_extensions(fmt)
        result["mismatch"] = bool(expected) and ext not in expected
    return result
