"""Text operations: encoding conversion, line endings, JSON formatting."""

import json
from pathlib import Path

from .atomic import atomic_file
from .naming import unique_output_path

_ENCODINGS = {
    "utf-8": "utf-8",
    "utf-8-bom": "utf-8-sig",
    "utf-16": "utf-16",
    "shift_jis": "shift_jis",
    "sjis": "shift_jis",
}


def detect_encoding(data: bytes) -> str:
    if data.startswith(b"\xef\xbb\xbf"):
        return "utf-8-sig"
    if data.startswith((b"\xff\xfe", b"\xfe\xff")):
        return "utf-16"
    try:
        data.decode("utf-8")
        return "utf-8"
    except UnicodeDecodeError:
        return "shift_jis"


def convert_encoding(src: Path, to_encoding: str) -> Path:
    target = _ENCODINGS.get(to_encoding.lower())
    if target is None:
        raise ValueError(f"unsupported encoding: {to_encoding}")
    data = src.read_bytes()
    text = data.decode(detect_encoding(data))
    out = unique_output_path(src, stem_suffix="_enc")
    with atomic_file(out) as tmp:
        tmp.write_bytes(text.encode(target))
    return out


def convert_line_endings(src: Path, style: str) -> Path:
    if style.lower() not in ("crlf", "lf"):
        raise ValueError(f"unsupported line ending style: {style}")
    data = src.read_bytes()
    text = data.decode(detect_encoding(data))
    normalized = text.replace("\r\n", "\n").replace("\r", "\n")
    if style.lower() == "crlf":
        normalized = normalized.replace("\n", "\r\n")
    out = unique_output_path(src, stem_suffix="_eol")
    with atomic_file(out) as tmp:
        tmp.write_bytes(normalized.encode("utf-8"))
    return out


def format_json(src: Path, sort_keys: bool = False) -> Path:
    data = json.loads(src.read_text(encoding="utf-8"))
    out = unique_output_path(src, stem_suffix="_formatted")
    with atomic_file(out) as tmp:
        tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2, sort_keys=sort_keys) + "\n", encoding="utf-8")
    return out
