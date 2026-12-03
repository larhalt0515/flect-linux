"""PDF operations via pypdf and Pillow. Originals are never modified."""

from pathlib import Path

from pypdf import PdfReader, PdfWriter
from PIL import Image

from .atomic import atomic_file
from .naming import unique_output_path


def merge_pdfs(files: list[Path], out: Path | None = None) -> Path:
    """Merge PDFs in the given order. Default output: <first stem>_merged.pdf."""
    if not files:
        raise ValueError("no input files")
    if out is None:
        out = unique_output_path(files[0], stem_suffix="_merged", new_suffix=".pdf")
    writer = PdfWriter()
    for f in files:
        writer.append(str(f))
    with atomic_file(out) as tmp:
        with open(tmp, "wb") as fh:
            writer.write(fh)
    return out


def split_pdf(src: Path) -> list[Path]:
    """Split into one file per page: <stem>_p1.pdf, <stem>_p2.pdf, ..."""
    reader = PdfReader(str(src))
    outs: list[Path] = []
    for i, page in enumerate(reader.pages, start=1):
        out = unique_output_path(src, stem_suffix=f"_p{i}", new_suffix=".pdf")
        writer = PdfWriter()
        writer.add_page(page)
        with atomic_file(out) as tmp:
            with open(tmp, "wb") as fh:
                writer.write(fh)
        outs.append(out)
    return outs


def pdf_to_text(src: Path) -> Path:
    """Extract all pages' text; pages separated by two blank lines."""
    reader = PdfReader(str(src))
    parts = [page.extract_text() or "" for page in reader.pages]
    out = unique_output_path(src, new_suffix=".txt")
    with atomic_file(out) as tmp:
        tmp.write_text("\n\n\n".join(parts), encoding="utf-8")
    return out


def images_to_pdf(files: list[Path]) -> Path:
    """Turn images into a one-image-per-page PDF next to the first image."""
    if not files:
        raise ValueError("no input files")
    out = unique_output_path(files[0], stem_suffix="_images", new_suffix=".pdf")
    pages: list[Image.Image] = []
    for f in files:
        with Image.open(f) as img:
            pages.append(img.convert("RGB"))
    try:
        with atomic_file(out) as tmp:
            pages[0].save(tmp, format="PDF", save_all=True, append_images=pages[1:])
    finally:
        for p in pages:
            p.close()
    return out


def pdf_info(src: Path) -> dict:
    reader = PdfReader(str(src))
    return {"pages": len(reader.pages), "encrypted": reader.is_encrypted}
