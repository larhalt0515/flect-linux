"""Regression tests for CLI_SPEC.md §3 diffs 3/4/5/8/9 (mid/low remainder).

Run: python3 tests/run_tests_ext5.py

Covers:
  (a) folder-rename --yes actually applies the plan (no longer a dead flag);
  (b) folder-rename's canonical flag --yes and its legacy alias --execute
      both work; the help text shows only --yes;
  (c) folder-empty --yes moves the empty dir to the trash (XDG layout), not
      permanent deletion (fixtures only, real trash untouched);
  (d) img-convert / text-encoding reject a --to value outside choices with
      argparse's exit code 2;
  (e) folder-analyze's positional is now named `files` in help.
"""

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


def run_cli(args: list[str], env: dict | None = None) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, "-m", "flect_engine.cli", *args],
        capture_output=True, text=True,
        cwd=str(Path(__file__).resolve().parent.parent),
        env=env,
    )


def help_text(cmd: str) -> str:
    return subprocess.run(
        [sys.executable, "-m", "flect_engine.cli", cmd, "--help"],
        capture_output=True, text=True,
        cwd=str(Path(__file__).resolve().parent.parent),
    ).stdout


def main() -> int:
    tmp = Path(tempfile.mkdtemp(prefix="flect-ext5-test-"))

    # --- (a)+(b) folder-rename --yes applies; --execute is a working alias ---
    rn = tmp / "rename"
    rn.mkdir()
    (rn / "a.txt").write_text("A", encoding="utf-8")
    (rn / "b.txt").write_text("B", encoding="utf-8")
    r = run_cli(["folder-rename", str(rn), "--prefix", "doc_", "--yes"])
    names = sorted(p.name for p in rn.iterdir())
    check("folder-rename --yes applies plan", r.returncode == 0 and names == ["doc_a.txt", "doc_b.txt"])
    check("folder-rename --yes no dry-run notice", "(dry-run" not in r.stderr)

    rn2 = tmp / "rename2"
    rn2.mkdir()
    (rn2 / "x.txt").write_text("X", encoding="utf-8")
    r2 = run_cli(["folder-rename", str(rn2), "--prefix", "p_", "--execute"])
    names2 = sorted(p.name for p in rn2.iterdir())
    check("folder-rename --execute alias works", r2.returncode == 0 and names2 == ["p_x.txt"])

    rh = help_text("folder-rename")
    check("folder-rename help shows --yes", "--yes" in rh)
    check("folder-rename help hides --execute", "--execute" not in rh)

    # --- (c) folder-empty --yes trashes, does not permanently delete ---
    xdg = tmp / "xdgdata"
    xdg.mkdir()
    env = {**os.environ, "XDG_DATA_HOME": str(xdg)}
    root = tmp / "tree"
    (root / "sub" / "empty").mkdir(parents=True)
    (root / "sub" / "keep.txt").write_text("keep", encoding="utf-8")
    r3 = run_cli(["folder-empty", str(root), "--yes"], env=env)
    trash_files = xdg / "Trash" / "files"
    trash_info = xdg / "Trash" / "info"
    check("folder-empty exit 0", r3.returncode == 0)
    check("folder-empty prints path", str(root / "sub" / "empty") in r3.stdout)
    check("empty dir removed from source", not (root / "sub" / "empty").exists())
    check("empty dir moved to trash", (trash_files / "empty").exists())
    check("non-empty dir untouched", (root / "sub" / "keep.txt").exists())
    check("trashinfo written", (trash_info / "empty.trashinfo").exists())
    # dry-run still reports without touching anything
    (root / "sub" / "empty2").mkdir()
    r3b = run_cli(["folder-empty", str(root)], env=env)
    check("folder-empty dry-run keeps dir", (root / "sub" / "empty2").exists())
    check("folder-empty dry-run notice", "(dry-run; pass --yes to trash)" in r3b.stderr)

    # --- (d) --to choices reject out-of-range values (exit code 2) ---
    png = tmp / "pix.png"
    with open(png, "wb") as f:
        # minimal 1x1 PNG
        f.write(bytes.fromhex(
            "89504e470d0a1a0a0000000d4948445200000001000000010806000000"
            "1f15c4890000000d49444154789c6360000002000100"
            "05fe02fe"
        ))
    r4 = run_cli(["img-convert", str(png), "--to", "foo"])
    check("img-convert invalid --to exit 2", r4.returncode == 2)
    check("img-convert invalid --to argparse error", "invalid choice" in r4.stderr)

    txt = tmp / "note.txt"
    txt.write_text("hello", encoding="utf-8")
    r5 = run_cli(["text-encoding", str(txt), "--to", "bogus"])
    check("text-encoding invalid --to exit 2", r5.returncode == 2)
    check("text-encoding invalid --to argparse error", "invalid choice" in r5.stderr)

    # --- (e) folder-analyze positional renamed to `files` ---
    ah = help_text("folder-analyze")
    check("folder-analyze help uses files", "files" in ah and "folders" not in ah)

    print(f"\nALL {PASS} CHECKS PASSED (fixtures in {tmp})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
