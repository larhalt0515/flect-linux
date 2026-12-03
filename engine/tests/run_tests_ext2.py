"""Tests for extension set 2: settings, pdf, rename execution, trash,
video rotate/resize, OCR. Same style as run_tests.py.
Run: python3 tests/run_tests_ext2.py
"""

import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from PIL import Image, ImageDraw  # noqa: E402
from pypdf import PdfReader, PdfWriter  # noqa: E402

from flect_engine import folder, image, media, pdf, settings  # noqa: E402

PASS = 0


def check(name: str, cond: bool):
    global PASS
    assert cond, f"FAILED: {name}"
    PASS += 1
    print(f"ok: {name}")


def digest(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def make_pdf(path: Path, text: str, pages: int = 1):
    writer = PdfWriter()
    for _ in range(pages):
        writer.add_blank_page(width=300, height=300)
    # embed text via reportlab is easier; simplest: draw with reportlab
    from reportlab.pdfgen import canvas

    c = canvas.Canvas(str(path))
    for i in range(pages):
        c.drawString(72, 720, text)
        c.showPage()
    c.save()


def main() -> int:
    tmp = Path(tempfile.mkdtemp(prefix="flect-ext2-test-"))
    old_env = dict(os.environ)

    # --- fixtures ---
    pdf_a = tmp / "a.pdf"
    pdf_b = tmp / "b.pdf"
    make_pdf(pdf_a, "FLECT-PDF-MARKER-ALPHA", pages=2)
    make_pdf(pdf_b, "FLECT-PDF-MARKER-BETA", pages=3)

    img_before = tmp / "orig.png"
    Image.new("RGB", (120, 80), (200, 30, 30)).save(img_before)
    img_hash = digest(img_before)
    pdf_a_hash = digest(pdf_a)

    # --- pdf ---
    merged = pdf.merge_pdfs([pdf_a, pdf_b])
    check("pdf merge page count", pdf_info_pages(merged) == 5)
    parts = pdf.split_pdf(pdf_b)
    check("pdf split count + numbering",
          len(parts) == 3 and [p.name for p in parts] == ["b_p1.pdf", "b_p2.pdf", "b_p3.pdf"])
    txt = pdf.pdf_to_text(pdf_a)
    body = txt.read_text(encoding="utf-8")
    check("pdf text extracted", "FLECT-PDF-MARKER-ALPHA" in body)
    imgs = [tmp / "one.png", tmp / "two.png", tmp / "three.png"]
    for i, p in enumerate(imgs, start=1):
        Image.new("RGB", (60 * i, 40 * i), (10, 200, 10)).save(p)
    imgpdf = pdf.images_to_pdf(imgs)
    check("images_to_pdf page count", pdf_info_pages(imgpdf) == 3)
    info = pdf.pdf_info(pdf_b)
    check("pdf_info pages/encrypted", info == {"pages": 3, "encrypted": False})
    check("pdf originals untouched", digest(pdf_a) == pdf_a_hash)

    # --- settings ---
    cfg_dir = tmp / "cfg" / "flect"
    cfg_dir.mkdir(parents=True)
    os.environ["XDG_CONFIG_HOME"] = str(tmp / "cfg")
    check("settings defaults when missing", settings.load_settings() == settings.DEFAULTS)
    (cfg_dir / "settings.json").write_text(
        json.dumps({"jpeg_quality": 55, "unknown_key": 1}), encoding="utf-8"
    )
    s = settings.load_settings()
    check("settings override known key only",
          s["jpeg_quality"] == 55 and "unknown_key" not in s and s["webp_quality"] == 85)
    (cfg_dir / "settings.json").write_text("{not json", encoding="utf-8")
    check("settings defaults on broken json", settings.load_settings() == settings.DEFAULTS)
    cli = subprocess.run(
        [sys.executable, "-m", "flect_engine.cli", "config-show"],
        capture_output=True, text=True, cwd=str(Path(__file__).resolve().parent.parent),
        env={**os.environ},
    )
    shown = json.loads(cli.stdout)
    check("cli config-show", cli.returncode == 0 and isinstance(shown, dict) and "jpeg_quality" in shown)

    # --- rename execution ---
    rn = tmp / "rename"
    rn.mkdir()
    (rn / "x.txt").write_text("X", encoding="utf-8")
    (rn / "y.txt").write_text("Y", encoding="utf-8")
    xh, yh = digest(rn / "x.txt"), digest(rn / "y.txt")
    plan = [(rn / "x.txt", rn / "X1.txt"), (rn / "y.txt", rn / "Y1.txt")]
    done = folder.execute_rename(plan)
    check("rename executed",
          [p.name for p in done] == ["X1.txt", "Y1.txt"]
          and (rn / "x.txt").exists() is False and digest(rn / "X1.txt") == xh)
    (rn / "collide.txt").write_text("C", encoding="utf-8")
    bad = [(rn / "X1.txt", rn / "Y1.txt")]  # target exists
    before = sorted(p.name for p in rn.iterdir())
    try:
        folder.execute_rename(bad)
        check("rename collision raises", False)
    except ValueError:
        pass
    check("rename collision changes nothing", sorted(p.name for p in rn.iterdir()) == before)
    missing = [(rn / "nope.txt", rn / "whatever.txt")]
    try:
        folder.execute_rename(missing)
        check("rename missing source raises", False)
    except ValueError:
        pass

    # --- trash ---
    os.environ["XDG_DATA_HOME"] = str(tmp / "xdgdata")
    tr = tmp / "trashsrc"
    tr.mkdir()
    (tr / "keep.txt").write_text("keep me", encoding="utf-8")
    gone = folder.trash_path(tr / "keep.txt")
    troot = tmp / "xdgdata" / "Trash"
    check("trash moves file", not (tr / "keep.txt").exists()
          and gone.exists() and gone.parent == troot / "files")
    inf = troot / "info" / f"{gone.name}.trashinfo"
    body = inf.read_text(encoding="utf-8")
    check("trashinfo written",
          body.startswith("[Trash Info]")
          and "Path=" in body and "DeletionDate=" in body)

    # trash duplicates
    dup = tmp / "dup"
    dup.mkdir()
    (dup / "same1.txt").write_text("IDENTICAL", encoding="utf-8")
    (dup / "same2.txt").write_text("IDENTICAL", encoding="utf-8")
    (dup / "other.txt").write_text("DIFFERENT", encoding="utf-8")
    trashed = folder.trash_duplicates(dup)
    remaining = sorted(p.name for p in dup.iterdir())
    check("trash_duplicates keeps one, trashes rest",
          len(trashed) == 1 and remaining == ["other.txt", "same1.txt"]
          and (troot / "files" / trashed[0].name).exists())

    # --- video rotate ---
    clip = tmp / "clip.mp4"
    subprocess.run(
        ["ffmpeg", "-y", "-f", "lavfi", "-i", "testsrc=duration=2:size=128x64:rate=10",
         str(clip)],
        check=True, capture_output=True,
    )
    clip_hash = digest(clip)
    rot = media.rotate(clip, 90)
    dims = media_dims(rot)
    check("video rotate 90 swaps dims", dims == (64, 128))
    enc = media.probe(rot)
    enc_st = next(s for s in enc["streams"] if s.get("codec_type") == "video")
    check("video rotate 90 swaps encoded dims (no displaymatrix)",
          (int(enc_st["width"]), int(enc_st["height"])) == (64, 128)
          and not enc_st.get("side_data_list"))
    try:
        media.rotate(clip, 45)
        check("video rotate 45 raises", False)
    except ValueError:
        check("video rotate 45 raises", True)
    check("video original untouched", digest(clip) == clip_hash)

    # --- video resize ---
    half = media.resize_video(clip, scale=0.5)
    dims = media_dims(half)
    check("video resize scale 0.5", dims == (64, 32))

    # --- ocr ---
    ocr_img = tmp / "ocr.png"
    im = Image.new("L", (420, 120), 255)
    d = ImageDraw.Draw(im)
    d.text((20, 30), "HELLO", fill=0, font_size=72)
    im.save(ocr_img)
    ocr_img_hash = digest(ocr_img)
    out_txt = image.ocr(ocr_img, lang="eng")
    text = out_txt.read_text(encoding="utf-8").upper()
    check("ocr finds HELLO", "HELLO" in text)

    # --- originals untouched across modules ---
    check("image original untouched (ocr)", digest(ocr_img) == ocr_img_hash)
    check("image original untouched (resize)", digest(img_before) == img_hash)

    os.environ.clear()
    os.environ.update(old_env)
    print(f"\nALL {PASS} CHECKS PASSED (fixtures in {tmp})")
    return 0


def pdf_info_pages(p: Path) -> int:
    return len(PdfReader(str(p)).pages)


def media_dims(p: Path) -> tuple[int, int]:
    """Displayed dimensions: swap if the stream carries a rotation tag."""
    info = media.probe(p)
    st = next(s for s in info["streams"] if s.get("codec_type") == "video")
    w, h = int(st["width"]), int(st["height"])
    for sd in st.get("side_data_list", []):
        if sd.get("side_data_type", "").startswith("3x3 displaymatrix") or "rotation" in sd:
            rot = int(sd.get("rotation", 0))
            if rot % 180 != 0:
                w, h = h, w
    return w, h


if __name__ == "__main__":
    sys.exit(main())
