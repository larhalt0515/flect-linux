"""Archive operations. ZIP/TAR via stdlib; 7z/RAR need the external 7z tool."""

import shutil
import subprocess
import tarfile
import zipfile
from pathlib import Path

from .atomic import atomic_dir, atomic_file
from .errors import ToolMissingError
from .naming import unique_output_path


def extract(src: Path) -> Path:
    out_dir = unique_output_path(src, new_suffix="", stem_suffix="_extracted")
    name = src.name.lower()
    if name.endswith(".zip"):
        with atomic_dir(out_dir) as tmp:
            with zipfile.ZipFile(src) as z:
                z.extractall(tmp)
    elif name.endswith((".tar", ".tar.gz", ".tgz", ".tar.bz2", ".tar.xz")):
        with atomic_dir(out_dir) as tmp:
            with tarfile.open(src) as t:
                t.extractall(tmp, filter="data")
    elif name.endswith((".7z", ".rar")):
        seven = shutil.which("7z")
        if seven is None:
            raise ToolMissingError("7z/rar extraction requires the '7z' tool (p7zip) installed")
        with atomic_dir(out_dir) as tmp:
            subprocess.run([seven, "x", str(src), f"-o{tmp}"], check=True, capture_output=True)
    else:
        raise ValueError(f"unsupported archive: {src.name}")
    return out_dir


def compress_folder(folder: Path, fmt: str = "zip") -> Path:
    fmt = fmt.lower()
    if fmt == "zip":
        out = unique_output_path(folder, new_suffix=".zip")
        with atomic_file(out) as tmp:
            with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as z:
                for p in sorted(folder.rglob("*")):
                    if p.is_file():
                        z.write(p, p.relative_to(folder.parent))
        return out
    if fmt in ("tar", "tar.gz", "tgz"):
        suffix = ".tar.gz" if fmt != "tar" else ".tar"
        mode = "w:gz" if suffix == ".tar.gz" else "w"
        out = unique_output_path(folder, new_suffix=suffix)
        with atomic_file(out) as tmp:
            with tarfile.open(tmp, mode) as t:
                t.add(folder, arcname=folder.name)
        return out
    if fmt == "7z":
        seven = shutil.which("7z")
        if seven is None:
            raise ToolMissingError("7z compression requires the '7z' tool (p7zip) installed")
        out = unique_output_path(folder, new_suffix=".7z")
        with atomic_file(out) as tmp:
            subprocess.run([seven, "a", str(tmp), str(folder)], check=True, capture_output=True)
        return out
    raise ValueError(f"unsupported archive format: {fmt}")
