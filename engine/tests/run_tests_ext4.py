"""Regression tests for CLI_SPEC.md §3 diff 1 (traceback leak) and diff 2
(atomic output). Run: python3 tests/run_tests_ext4.py

Covers:
  (a) an external tool's non-zero exit is reported as `error: …` on stderr
      with the spec's exit code, with no traceback;
  (b) an environment-missing tool returns exit code 3 (not 1);
  (c) a failed conversion leaves no final-name artifact and does not corrupt
      a pre-existing file of the same name.
"""

import hashlib
import os
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

PASS = 0


def check(name: str, cond: bool):
    global PASS
    assert cond, f"FAILED: {name}"
    PASS += 1
    print(f"ok: {name}")


def digest(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def run_cli(args: list[str], env: dict | None = None) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, "-m", "flect_engine.cli", *args],
        capture_output=True, text=True,
        cwd=str(Path(__file__).resolve().parent.parent),
        env=env,
    )


def leftover_tmp(dirpath: Path) -> list[Path]:
    return sorted(p for p in dirpath.iterdir() if ".flect-tmp." in p.name)


def main() -> int:
    tmp = Path(tempfile.mkdtemp(prefix="flect-ext4-test-"))

    # --- (a) external tool failure: no traceback, spec error form, code 1 ---
    bogus = tmp / "bogus.txt"
    bogus.write_text("not a media file", encoding="utf-8")
    r = run_cli(["media-convert", str(bogus), "--to", "mp4"])
    check("tool failure exit code 1", r.returncode == 1)
    check("tool failure no traceback", "Traceback" not in r.stderr)
    check("tool failure error form", r.stderr.startswith("error: "))

    # --- (b) environment-missing tool returns code 3 ---
    empty_bin = tmp / "emptybin"
    empty_bin.mkdir()
    stripped_env = {**os.environ, "PATH": str(empty_bin)}
    r2 = run_cli(["media-convert", str(bogus), "--to", "mp4"], env=stripped_env)
    check("missing tool exit code 3", r2.returncode == 3)
    check("missing tool no traceback", "Traceback" not in r2.stderr)
    check("missing tool error form",
          r2.stderr.startswith("error: ") and "ffmpeg is not installed" in r2.stderr)

    # --- (c) failed conversion leaves no final name / keeps same-name file ---
    existing = tmp / "bogus.mp4"
    existing.write_bytes(b"PRECIOUS-EXISTING")
    existing_hash = digest(existing)
    r3 = run_cli(["media-convert", str(bogus), "--to", "mp4"])
    check("failed convert still code 1", r3.returncode == 1)
    # unique_output_path would target "bogus (2).mp4" here; it must not appear.
    collided = tmp / "bogus (2).mp4"
    check("no final-name artifact on failure", not collided.exists())
    check("same-name existing file untouched", digest(existing) == existing_hash)
    check("no leftover temp files", leftover_tmp(tmp) == [])

    # --- success path still works end-to-end through atomic rename ---
    wav = tmp / "tone.wav"
    subprocess.run(
        ["ffmpeg", "-y", "-f", "lavfi", "-i", "sine=frequency=440:duration=1", str(wav)],
        check=True, capture_output=True,
    )
    r4 = run_cli(["media-convert", str(wav), "--to", "mp3"])
    out = tmp / "tone.mp3"
    check("success exit code 0", r4.returncode == 0)
    check("success prints output path", r4.stdout.strip() == str(out))
    check("success output exists", out.exists() and out.stat().st_size > 0)
    check("success no leftover temp", leftover_tmp(tmp) == [])

    print(f"\nALL {PASS} CHECKS PASSED (fixtures in {tmp})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
