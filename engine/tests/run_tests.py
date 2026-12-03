"""End-to-end tests for the engine layer. Run: python3 tests/run_tests.py"""

import hashlib
import json
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from PIL import Image  # noqa: E402

from flect_engine import archive, folder, image, inspect_op, media, text  # noqa: E402

PASS = 0


def check(name: str, cond: bool):
    global PASS
    assert cond, f"FAILED: {name}"
    PASS += 1
    print(f"ok: {name}")


def digest(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def main() -> int:
    tmp = Path(tempfile.mkdtemp(prefix="flect-test-"))

    # --- fixtures ---
    img_path = tmp / "photo.png"
    Image.new("RGB", (200, 100), (30, 120, 200)).save(img_path)
    img_before = digest(img_path)

    fake = tmp / "fake.txt"  # PNG content with a .txt extension
    fake.write_bytes(img_path.read_bytes())

    sjis = tmp / "memo.txt"
    sjis.write_bytes("こんにちは世界".encode("shift_jis"))

    crlf = tmp / "lines.txt"
    crlf.write_bytes(b"a\r\nb\r\n")

    js = tmp / "data.json"
    js.write_text('{"b":1,"a":{"z":2,"y":3}}', encoding="utf-8")

    tree_root = tmp / "proj"
    (tree_root / "sub" / "empty").mkdir(parents=True)
    (tree_root / "a.txt").write_text("same content", encoding="utf-8")
    (tree_root / "sub" / "b.txt").write_text("same content", encoding="utf-8")
    (tree_root / "c.txt").write_text("different", encoding="utf-8")

    # --- inspect ---
    r = inspect_op.inspect_file(img_path)
    check("inspect png", r["detected"] == "PNG" and not r["mismatch"])
    r = inspect_op.inspect_file(fake)
    check("inspect detects fake extension", r["detected"] == "PNG" and r["mismatch"])

    # --- image ---
    webp = image.convert(img_path, ".webp")
    check("img convert to webp", webp.exists() and webp.suffix == ".webp")
    half = image.resize(img_path, percent=50)
    with Image.open(half) as im:
        check("img resize 50%", im.size == (100, 50))
    rot = image.rotate(img_path, 90)
    with Image.open(rot) as im:
        check("img rotate 90 swaps sides", im.size == (100, 200))
    comp = image.compress_to_size(img_path, 2 * 1024)
    check("img compress under target", comp.exists() and comp.stat().st_size <= 2 * 1024 + 4096)
    check("original image untouched", digest(img_path) == img_before)

    # --- text ---
    enc = text.convert_encoding(sjis, "utf-8")
    check("sjis -> utf-8", enc.read_text(encoding="utf-8") == "こんにちは世界")
    eol = text.convert_line_endings(crlf, "lf")
    check("crlf -> lf", eol.read_bytes() == b"a\nb\n")
    fmt = text.format_json(js, sort_keys=True)
    parsed = json.loads(fmt.read_text(encoding="utf-8"))
    check("json format keeps data", parsed == {"a": {"y": 3, "z": 2}, "b": 1})
    check("json keys sorted", fmt.read_text(encoding="utf-8").index('"a"') < fmt.read_text(encoding="utf-8").index('"b"'))

    # --- folder ---
    t = folder.tree(tree_root)
    check("tree lists files", "a.txt" in t and "empty" in t)
    empties = folder.find_empty_dirs(tree_root)
    check("find empty dir", [d.name for d in empties] == ["empty"])
    dupes = folder.find_duplicates(tree_root)
    flat = sorted(p.name for g in dupes for p in g)
    check("duplicates found (a.txt, b.txt)", flat == ["a.txt", "b.txt"])
    plan = folder.plan_rename(tree_root, prefix="doc_", numbering=True)
    check("rename plan built", len(plan) == 2 and plan[0][1].name.startswith("doc_001_"))

    # --- archive ---
    z = archive.compress_folder(tree_root, "zip")
    check("folder -> zip", z.exists() and zipfile.is_zipfile(z))
    out = archive.extract(z)
    check("zip extracted", (out / "proj" / "a.txt").exists())
    tg = archive.compress_folder(tree_root, "tar.gz")
    check("folder -> tar.gz", tg.exists() and tg.suffix == ".gz")

    # --- media (ffmpeg) ---
    wav = tmp / "tone.wav"
    subprocess.run(
        ["ffmpeg", "-y", "-f", "lavfi", "-i", "sine=frequency=440:duration=2", str(wav)],
        check=True, capture_output=True,
    )
    mp3 = media.convert(wav, ".mp3")
    check("media convert wav->mp3", mp3.exists() and mp3.stat().st_size > 0)
    info = media.probe(mp3)
    check("ffprobe reads mp3", info["format"]["format_name"].startswith("mp3"))
    clip = tmp / "clip.mp4"
    subprocess.run(
        ["ffmpeg", "-y", "-f", "lavfi", "-i", "testsrc=duration=3:size=128x128:rate=10",
         "-f", "lavfi", "-i", "sine=frequency=220:duration=3", "-shortest", str(clip)],
        check=True, capture_output=True,
    )
    frame = media.extract_frame(clip, at_seconds=1.0)
    check("frame extracted", frame.exists() and frame.suffix == ".png")
    audio = media.extract_audio(clip, ".mp3")
    check("audio extracted", audio.exists() and audio.stat().st_size > 0)
    trimmed = media.trim(clip, 0.0, 1.0)
    tinfo = media.probe(trimmed)
    check("trimmed duration ~1s", float(tinfo["format"]["duration"]) < 2.0)

    # --- CLI smoke ---
    r = subprocess.run(
        [sys.executable, "-m", "flect_engine.cli", "inspect", str(fake)],
        capture_output=True, text=True,
        cwd=str(Path(__file__).resolve().parent.parent),
    )
    check("CLI inspect flags mismatch", r.returncode == 0 and "mismatch" in r.stdout)

    print(f"\nALL {PASS} CHECKS PASSED (fixtures in {tmp})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
