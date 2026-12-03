"""Tests for extension set 3: real-pixel rotation, subtitle extraction,
folder analyze, ICO/EXIF/SVG, settings wiring. Run: python3 tests/run_tests_ext3.py"""

import hashlib
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from PIL import Image  # noqa: E402

from flect_engine import folder, image, media, settings  # noqa: E402

PASS = 0


def check(name: str, cond: bool):
    global PASS
    assert cond, f"FAILED: {name}"
    PASS += 1
    print(f"ok: {name}")


def digest(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def encoded_dims(p: Path) -> tuple[int, int]:
    """Raw coded dimensions from ffprobe (no displaymatrix adjustment)."""
    info = media.probe(p)
    st = next(s for s in info["streams"] if s.get("codec_type") == "video")
    return int(st["width"]), int(st["height"])


def make_clip(path: Path, w: int, h: int, with_subs: bool = False, srt_text: str = ""):
    cmd = ["ffmpeg", "-y", "-f", "lavfi", "-i", f"testsrc=duration=2:size={w}x{h}:rate=10"]
    if with_subs:
        srt = path.with_suffix(".srt")
        srt.write_text(
            "1\n00:00:00,000 --> 00:00:01,000\n" + srt_text + "\n", encoding="utf-8"
        )
        cmd += ["-f", "srt", "-i", str(srt),
                "-map", "0:v", "-map", "1:s", "-c:s", "srt"]
    cmd.append(str(path))
    subprocess.run(cmd, check=True, capture_output=True)


def main() -> int:
    tmp = Path(tempfile.mkdtemp(prefix="flect-ext3-test-"))
    old_env = dict(os.environ)

    # --- fixtures ---
    img = tmp / "pic.png"
    Image.new("RGB", (200, 100), (30, 120, 200)).save(img)
    img_hash = digest(img)

    # --- video rotate (real pixels) ---
    clip = tmp / "clip.mp4"
    make_clip(clip, 128, 64)
    clip_hash = digest(clip)
    rot = media.rotate(clip, 90)
    check("rotate 90 encoded dims 64x128", encoded_dims(rot) == (64, 128))
    info = media.probe(rot)
    st = next(s for s in info["streams"] if s.get("codec_type") == "video")
    check("rotate 90 no displaymatrix", not st.get("side_data_list"))
    rot180 = media.rotate(clip, 180)
    check("rotate 180 encoded dims 128x64", encoded_dims(rot180) == (128, 64))
    rot270 = media.rotate(clip, 270)
    check("rotate 270 encoded dims 64x128", encoded_dims(rot270) == (64, 128))
    try:
        media.rotate(clip, 45)
        check("rotate 45 raises", False)
    except ValueError:
        check("rotate 45 raises", True)
    check("rotate original untouched", digest(clip) == clip_hash)

    # --- subtitle extraction ---
    subbed = tmp / "subbed.mkv"
    make_clip(subbed, 64, 32, with_subs=True, srt_text="FLECT-SUB-MARKER")
    sub_hash = digest(subbed)
    srt = media.extract_subtitles(subbed)
    check("subs extracted", srt.exists() and srt.suffix == ".srt")
    check("subs content", "FLECT-SUB-MARKER" in srt.read_text(encoding="utf-8"))
    try:
        media.extract_subtitles(subbed, index=5)
        check("subs index out of range raises", False)
    except ValueError:
        check("subs index out of range raises", True)
    check("subs original untouched", digest(subbed) == sub_hash)
    nosub = tmp / "nosub.mp4"
    make_clip(nosub, 64, 32)
    try:
        media.extract_subtitles(nosub)
        check("no-subs raises ValueError", False)
    except ValueError:
        check("no-subs raises ValueError", True)

    # --- folder analyze ---
    root = tmp / "proj"
    subd = root / "sub"
    subd.mkdir(parents=True)
    (root / "big.bin").write_bytes(b"x" * 500)
    (root / "small.txt").write_bytes(b"y" * 100)
    (subd / "tiny.txt").write_bytes(b"z" * 30)
    (root / "noext").write_bytes(b"w" * 7)
    (subd / "link.bin").symlink_to(root / "big.bin")
    r = folder.analyze(root)
    check("analyze totals",
          r["total_bytes"] == 637 and r["file_count"] == 4 and r["dir_count"] == 1)
    check("analyze symlink not double-counted", r["by_extension"]["bin"] == {"count": 1, "bytes": 500})
    check("analyze by_extension values",
          r["by_extension"]["txt"] == {"count": 2, "bytes": 130}
          and r["by_extension"][""] == {"count": 1, "bytes": 7})
    check("analyze order by bytes desc",
          list(r["by_extension"]) == ["bin", "txt", ""])

    # --- ICO ---
    ico = image.to_ico(img)
    with Image.open(ico) as im:
        check("ico format", im.format == "ICO")
        ico_sizes = set(im.ico.sizes())
    check("ico contains sizes", {(16, 16), (32, 32), (256, 256)} <= ico_sizes)
    non_square = tmp / "wide.png"
    Image.new("RGB", (300, 120), (10, 10, 10)).save(non_square)
    ico2 = image.to_ico(non_square)
    with Image.open(ico2) as im:
        check("ico non-square ok", im.format == "ICO")
    check("ico original untouched", digest(img) == img_hash)

    # --- EXIF ---
    exif_img = tmp / "exif.jpg"
    ex = Image.Exif()
    ex[271] = "FlectCam"          # Make
    ex[272] = "Model-X"           # Model
    Image.new("RGB", (40, 40), (0, 0, 0)).save(exif_img, exif=ex)
    ev = image.exif_view(exif_img)
    check("exif Make/Model", ev.get("Make") == "FlectCam" and ev.get("Model") == "Model-X")
    plain_png = tmp / "plain.png"
    Image.new("RGB", (10, 10), (255, 255, 255)).save(plain_png)
    check("exif empty dict", image.exif_view(plain_png) == {})

    # --- SVG ---
    svg = tmp / "shape.svg"
    svg.write_text(
        '<svg xmlns="http://www.w3.org/2000/svg" width="120" height="80">'
        '<rect width="120" height="80" fill="#3366aa"/></svg>', encoding="utf-8"
    )
    svg_hash = digest(svg)
    png = image.svg_to_png(svg)
    with Image.open(png) as im:
        check("svg converted to png", im.format == "PNG" and im.size == (120, 80))
    png_w = image.svg_to_png(svg, width=240)
    with Image.open(png_w) as im:
        check("svg width honored", im.size[0] == 240)
    check("svg original untouched", digest(svg) == svg_hash)

    # --- settings wiring: jpeg_quality ---
    cfg_dir = tmp / "cfg" / "flect"
    cfg_dir.mkdir(parents=True)
    os.environ["XDG_CONFIG_HOME"] = str(tmp / "cfg")
    (cfg_dir / "settings.json").write_text('{"jpeg_quality": 20}', encoding="utf-8")
    check("settings jpeg read", settings.load_settings()["jpeg_quality"] == 20)
    big_target = 10 * 1024 * 1024
    comp20 = image.compress_to_size(img, big_target)
    (cfg_dir / "settings.json").unlink()
    check("settings default 90 when missing", settings.load_settings()["jpeg_quality"] == 90)
    comp90 = image.compress_to_size(img, big_target)
    check("jpeg_quality 20 yields smaller output",
          comp20.stat().st_size < comp90.stat().st_size)

    # --- settings wiring: video audio bitrate ---
    os.environ["XDG_CONFIG_HOME"] = str(tmp / "cfg2")
    (tmp / "cfg2" / "flect").mkdir(parents=True)
    clip2 = tmp / "clip2.mp4"
    subprocess.run(
        ["ffmpeg", "-y", "-f", "lavfi", "-i", "testsrc=duration=3:size=128x64:rate=10",
         "-f", "lavfi", "-i", "sine=frequency=440:duration=3", "-shortest", str(clip2)],
        check=True, capture_output=True,
    )
    target = 100 * 1024
    (tmp / "cfg2" / "flect" / "settings.json").write_text(
        '{"video_audio_bitrate_kbps": 16}', encoding="utf-8"
    )
    comp_low = media.compress_to_size(clip2, target)
    (tmp / "cfg2" / "flect" / "settings.json").write_text(
        '{"video_audio_bitrate_kbps": 128}', encoding="utf-8"
    )
    comp_high = media.compress_to_size(clip2, target)
    info_low = media.probe(comp_low)
    br_low = next(s for s in info_low["streams"] if s.get("codec_type") == "audio").get("bit_rate")
    check("audio bitrate follows settings (low)", br_low is not None and int(br_low) < 40000)
    check("audio bitrate high config produces bigger audio",
          comp_low.stat().st_size < comp_high.stat().st_size
          or int(next(s for s in media.probe(comp_high)["streams"]
                      if s.get("codec_type") == "audio").get("bit_rate", 0)) > 40000)

    os.environ.clear()
    os.environ.update(old_env)
    print(f"\nALL {PASS} CHECKS PASSED (fixtures in {tmp})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
