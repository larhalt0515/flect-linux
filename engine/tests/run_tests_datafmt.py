"""Tests for datafmt, image.remove_background_color and media.compress_to_size.

Same style as run_tests.py. Run: python3 tests/run_tests_datafmt.py
"""

import configparser
import hashlib
import json
import subprocess
import sys
import tempfile
from pathlib import Path
from xml.etree import ElementTree

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from PIL import Image  # noqa: E402

from flect_engine import datafmt, image, media  # noqa: E402

PASS = 0


def check(name: str, cond: bool):
    global PASS
    assert cond, f"FAILED: {name}"
    PASS += 1
    print(f"ok: {name}")


def digest(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def main() -> int:
    tmp = Path(tempfile.mkdtemp(prefix="flect-datafmt-test-"))

    # --- fixtures ---
    csv_path = tmp / "table.csv"
    csv_path.write_text("name,age\nAoi,20\nBen,31\n", encoding="utf-8")

    arr_path = tmp / "people.json"
    arr_path.write_text(
        '[{"name": "Aoi", "age": 20}, {"name": "Ben", "age": 31}]', encoding="utf-8"
    )
    non_array = tmp / "scalar.json"
    non_array.write_text('{"a": 1}', encoding="utf-8")

    xml_path = tmp / "note.xml"
    xml_path.write_text(
        "<root><title>メモ</title><tags><tag>a</tag><tag>b</tag></tags></root>",
        encoding="utf-8",
    )

    ini_path = tmp / "settings.ini"
    ini_path.write_text(
        "[ui]\ntheme = dark\nsize = 14\n[network]\nretries = 3\n", encoding="utf-8"
    )

    bad_key = tmp / "odd.json"
    bad_key.write_text('{"a b": [{"c/d": 1}]}', encoding="utf-8")

    # --- CSV -> JSON ---
    out = datafmt.convert(csv_path, "json")
    parsed = json.loads(out.read_text(encoding="utf-8"))
    check("csv->json content", parsed == [{"name": "Aoi", "age": "20"}, {"name": "Ben", "age": "31"}])
    check("csv->json values stay strings", all(isinstance(r["age"], str) for r in parsed))
    check("csv->json suffix", out.suffix == ".json")

    # --- JSON -> CSV roundtrip ---
    back = datafmt.convert(arr_path, "csv")
    with back.open(newline="", encoding="utf-8") as f:
        import csv as _csv
        rows = list(_csv.DictReader(f))
    check("json->csv roundtrip", rows == [{"name": "Aoi", "age": "20"}, {"name": "Ben", "age": "31"}])

    # --- CSV -> XML / HTML / MD ---
    out = datafmt.convert(csv_path, "xml")
    root = ElementTree.parse(out).getroot()
    names = [e.text for e in root.iter("name")]
    check("csv->xml", names == ["Aoi", "Ben"])

    out = datafmt.convert(csv_path, "html")
    htxt = out.read_text(encoding="utf-8")
    check("csv->html has table", "<table>" in htxt and "<th>name</th>" in htxt and "<td>Aoi</td>" in htxt)

    out = datafmt.convert(csv_path, "md")
    mlines = out.read_text(encoding="utf-8").splitlines()
    check("csv->md table", mlines[0].strip() == "| name | age |" and "| Aoi | 20 |" in mlines)

    # --- XML -> JSON ---
    out = datafmt.convert(xml_path, "json")
    parsed = json.loads(out.read_text(encoding="utf-8"))
    check("xml->json content", parsed == {"title": "メモ", "tags": {"tag": ["a", "b"]}})

    # --- INI -> JSON / XML ---
    out = datafmt.convert(ini_path, "json")
    parsed = json.loads(out.read_text(encoding="utf-8"))
    check("ini->json content", parsed == {"ui": {"theme": "dark", "size": "14"}, "network": {"retries": "3"}})
    out = datafmt.convert(ini_path, "xml")
    root = ElementTree.parse(out).getroot()
    check("ini->xml", [e.text for e in root.iter("theme")] == ["dark"])

    # --- invalid conversions ---
    try:
        datafmt.convert(non_array, "csv")
        check("json->csv non-array raises", False)
    except ValueError:
        check("json->csv non-array raises", True)

    try:
        datafmt.convert(bad_key, "xml")
        check("bad xml key raises", False)
    except ValueError as e:
        check("bad xml key raises", "a b" in str(e))

    try:
        datafmt.convert(ini_path, "csv")
        check("ini->csv rejected", False)
    except ValueError:
        check("ini->csv rejected", True)

    # --- original untouched (datafmt) ---
    check("datafmt originals untouched",
          digest(csv_path) == hashlib.sha256(b"name,age\nAoi,20\nBen,31\n").hexdigest())

    # --- image background removal ---
    img = tmp / "pic.png"
    bg = Image.new("RGB", (60, 60), (255, 0, 0))
    for x in range(20, 40):
        for y in range(20, 40):
            bg.putpixel((x, y), (0, 0, 255))
    bg.save(img)
    before = digest(img)

    out = image.remove_background_color(img)  # key color from top-left
    with Image.open(out) as im:
        check("bgremove output png", out.suffix == ".png" and "_transparent" in out.stem)
        corner = im.getpixel((0, 0))
        center = im.getpixel((30, 30))
        check("bgremove corner transparent", corner[3] == 0)
        check("bgremove center opaque", center == (0, 0, 255, 255))

    # explicit color + tolerance
    out2 = image.remove_background_color(img, color=(0, 0, 255), tolerance=10)
    with Image.open(out2) as im:
        check("bgremove explicit color keeps corner", im.getpixel((0, 0)) == (255, 0, 0, 255))
        check("bgremove explicit color clears center", im.getpixel((30, 30))[3] == 0)
    check("bgremove original untouched", digest(img) == before)

    # --- media compress to size ---
    clip = tmp / "clip.mp4"
    subprocess.run(
        ["ffmpeg", "-y", "-f", "lavfi", "-i", "testsrc=duration=4:size=320x240:rate=15",
         "-f", "lavfi", "-i", "sine=frequency=220:duration=4", "-shortest", str(clip)],
        check=True, capture_output=True,
    )
    clip_before = digest(clip)
    target = 200 * 1024
    out = media.compress_to_size(clip, target)
    info = media.probe(out)
    dur = float(info["format"]["duration"])
    expected_kbps = max(8, int(target * 8 / dur / 1000) - 128)
    check("media compress under target", out.stat().st_size <= target)
    check("media compress duration kept", 3.0 < dur < 5.0)
    # video bitrate + 128k audio budget: video stream stays under its budget
    actual_kbps = int(info["streams"][0]["bit_rate"]) / 1000
    check("media compress video under budget", actual_kbps <= expected_kbps + 1)
    check("media compress original untouched", digest(clip) == clip_before)

    print(f"\nALL {PASS} CHECKS PASSED (fixtures in {tmp})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
