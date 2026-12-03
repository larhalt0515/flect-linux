"""Data format conversion: CSV / JSON / XML / INI. Originals are never modified.

Input format is detected from the file extension. Output goes next to the
original via naming.unique_output_path, with the converted extension.
"""

import configparser
import csv
import html
import io
import json
import re
from pathlib import Path
from xml.etree import ElementTree

from .atomic import atomic_file
from .naming import unique_output_path

_EXT_KIND = {
    ".csv": "csv",
    ".json": "json",
    ".xml": "xml",
    ".ini": "ini",
    ".cfg": "ini",
    ".conf": "ini",
}

_ALLOWED = {
    "csv": {"json", "xml", "html", "md"},
    "json": {"csv", "xml"},
    "xml": {"json"},
    "ini": {"json", "xml"},
}

_EXT_BY_FORMAT = {"json": ".json", "csv": ".csv", "xml": ".xml", "html": ".html", "md": ".md"}

# A valid XML element name: letter or underscore first, then letters/digits/-/_/.
_XML_NAME_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_.\-]*")


def _check_name(key: str) -> str:
    if _XML_NAME_RE.fullmatch(key):
        return key
    raise ValueError(
        f"cannot use {key!r} as an XML element name: names must start with a letter or "
        "'_' and contain only letters, digits, '-', '.', '_'"
    )


def _xml_escape(text: str) -> str:
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def _xml_node(name: str, value, indent: str = "  ") -> list[str]:
    name = _check_name(name)
    if isinstance(value, dict):
        lines = [f"{indent}<{name}>"]
        for k, v in value.items():
            lines += _xml_node(str(k), v, indent + "  ")
        lines.append(f"{indent}</{name}>")
    elif isinstance(value, list):
        lines = [f"{indent}<{name}>"]
        for v in value:
            lines += _xml_node("item", v, indent + "  ")
        lines.append(f"{indent}</{name}>")
    else:
        if value is None:
            text = ""
        elif isinstance(value, bool):
            text = "true" if value else "false"
        else:
            text = str(value)
        lines = [f"{indent}<{name}>{_xml_escape(text)}</{name}>"]
    return lines


def _to_xml(data) -> str:
    return "\n".join(_xml_node("root", data)) + "\n"


# --- readers ---


def _read_csv(src: Path) -> list[dict[str, str]]:
    with src.open(newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))  # first row is the header; values stay strings


def _read_json(src: Path):
    return json.loads(src.read_text(encoding="utf-8"))


def _read_ini(src: Path) -> dict:
    cp = configparser.ConfigParser()
    cp.read(src, encoding="utf-8")
    data = {name: dict(cp[name]) for name in cp.sections()}
    if cp.defaults():
        data["DEFAULT"] = dict(cp.defaults())
    return data


# --- JSON / CSV row helpers ---


def _json_to_csv_rows(data) -> list[dict]:
    if not (isinstance(data, list) and all(isinstance(r, dict) for r in data)):
        raise ValueError("JSON -> CSV requires an array of objects (each row a JSON object)")
    return data


def _csv_cell(v) -> str:
    if v is None:
        return ""
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, (dict, list)):
        return json.dumps(v, ensure_ascii=False)
    return str(v)


def _to_csv(rows: list[dict]) -> str:
    buf = io.StringIO()
    fieldnames: list[str] = []
    for row in rows:
        for k in row:
            if k not in fieldnames:
                fieldnames.append(k)
    w = csv.DictWriter(buf, fieldnames=fieldnames, lineterminator="\n")
    w.writeheader()
    for row in rows:
        w.writerow({k: _csv_cell(row.get(k)) for k in fieldnames})
    return buf.getvalue()


# --- HTML / MD writers ---


def _rows_to_html(rows: list[dict]) -> str:
    fieldnames: list[str] = []
    for row in rows:
        for k in row:
            if k not in fieldnames:
                fieldnames.append(k)
    out = ["<!DOCTYPE html>", "<html>", "<body>", "<table>", "  <thead>", "    <tr>"]
    out += [f"      <th>{html.escape(k)}</th>" for k in fieldnames]
    out += ["    </tr>", "  </thead>", "  <tbody>"]
    for row in rows:
        out.append("    <tr>")
        out += [f"      <td>{html.escape(_csv_cell(row.get(k)))}</td>" for k in fieldnames]
        out.append("    </tr>")
    out += ["  </tbody>", "</table>", "</body>", "</html>"]
    return "\n".join(out) + "\n"


def _rows_to_md(rows: list[dict]) -> str:
    fieldnames: list[str] = []
    for row in rows:
        for k in row:
            if k not in fieldnames:
                fieldnames.append(k)

    def cell(v) -> str:
        return _csv_cell(v).replace("|", "\\|").replace("\n", " ")

    lines = ["| " + " | ".join(fieldnames) + " |", "| " + " | ".join("---" for _ in fieldnames) + " |"]
    lines += ["| " + " | ".join(cell(row.get(k)) for k in fieldnames) + " |" for row in rows]
    return "\n".join(lines) + "\n"


# --- XML reader (for XML -> JSON) ---


def _elem_to_data(elem) -> dict | str:
    """ElementTree element -> plain data. Text children collapse to strings;
    repeated tags become lists; attributes get an "@" prefix."""
    node: dict = {}
    node.update({f"@{k}": v for k, v in elem.attrib.items()})
    text = (elem.text or "").strip()
    children = list(elem)
    for child in children:
        val = _elem_to_data(child)
        if child.tag in node:
            if not isinstance(node[child.tag], list):
                node[child.tag] = [node[child.tag]]
            node[child.tag].append(val)
        else:
            node[child.tag] = val
    if not children:
        if not node:
            return text
        if text:
            node["#text"] = text
    elif text:
        node["#text"] = text
    return node


def _to_json(data) -> str:
    return json.dumps(data, ensure_ascii=False, indent=2) + "\n"


def convert(src: Path, to_format: str) -> Path:
    fmt = to_format.lower().lstrip(".")
    kind = _EXT_KIND.get(src.suffix.lower())
    if kind is None:
        raise ValueError(f"unsupported input format: {src.suffix!r}")
    if fmt not in _ALLOWED[kind]:
        raise ValueError(f"cannot convert {kind} to {fmt!r}; allowed targets: {sorted(_ALLOWED[kind])}")

    out = unique_output_path(src, new_suffix=_EXT_BY_FORMAT[fmt])

    if kind == "csv":
        rows = _read_csv(src)
        if fmt == "json":
            content = _to_json(rows)
        elif fmt == "csv":  # unreachable via _ALLOWED, kept for symmetry
            content = _to_csv(rows)
        elif fmt == "xml":
            content = _to_xml({"row": rows} if rows else {"row": []})
        elif fmt == "html":
            content = _rows_to_html(rows)
        else:  # md
            content = _rows_to_md(rows)
    elif kind == "json":
        data = _read_json(src)
        content = _to_csv(_json_to_csv_rows(data)) if fmt == "csv" else _to_xml(data)
    elif kind == "xml":
        root = ElementTree.parse(src).getroot()
        content = _to_json(_elem_to_data(root))
    else:  # ini / cfg / conf
        data = _read_ini(src)
        content = _to_json(data) if fmt == "json" else _to_xml(data)

    with atomic_file(out) as tmp:
        tmp.write_text(content, encoding="utf-8")
    return out
