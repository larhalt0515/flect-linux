"""Command line entry: flect-engine <command> ...

Each command prints the resulting path(s), one per line.
Destructive-adjacent operations (empty-dir removal, rename) are dry-run
unless --yes is given.
"""

import argparse
import json
import subprocess
import sys
from pathlib import Path

from . import archive, datafmt, folder, image, inspect_op, media, settings, text
from .errors import ToolMissingError
# pdf is imported lazily inside its handlers: pypdf is optional, and importing
# it at module load would break every command (even inspect) on systems without it.


def _paths(args) -> list[Path]:
    return [Path(p) for p in args.files]


def _parse_size(s: str) -> int:
    """Parse '500KB' / '10MB' style size notation to bytes."""
    m = s.upper().replace(" ", "")
    mult = 1024 * 1024 if m.endswith("MB") else 1024 if m.endswith("KB") else 1
    return int(float(m.rstrip("KMB")) * mult)


def _dot_ext(s: str) -> str:
    """Normalize a --to extension: optional leading dot, case-insensitive."""
    return s.lower() if s.startswith(".") else "." + s.lower()


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="flect-engine")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("inspect"); p.add_argument("files", nargs="+")
    p = sub.add_parser("img-convert"); p.add_argument("files", nargs="+")
    p.add_argument("--to", required=True, type=_dot_ext, choices=sorted(image._FORMAT_BY_EXT))
    p = sub.add_parser("img-resize"); p.add_argument("files", nargs="+")
    p.add_argument("--percent", type=float); p.add_argument("--width", type=int); p.add_argument("--height", type=int)
    p = sub.add_parser("img-rotate"); p.add_argument("files", nargs="+"); p.add_argument("--degrees", type=float, required=True)
    p = sub.add_parser("img-strip"); p.add_argument("files", nargs="+")
    p = sub.add_parser("img-compress"); p.add_argument("files", nargs="+"); p.add_argument("--to-size", required=True, help="e.g. 500KB, 10MB")
    p = sub.add_parser("img-bgremove"); p.add_argument("files", nargs="+"); p.add_argument("--tolerance", type=int, default=32)
    p = sub.add_parser("data-convert"); p.add_argument("files", nargs="+"); p.add_argument("--to", required=True, choices=["json", "csv", "xml", "html", "md"])

    p = sub.add_parser("media-convert"); p.add_argument("files", nargs="+"); p.add_argument("--to", required=True)
    p = sub.add_parser("media-compress"); p.add_argument("files", nargs="+"); p.add_argument("--to-size", required=True, help="e.g. 500KB, 10MB")
    p = sub.add_parser("media-audio"); p.add_argument("files", nargs="+"); p.add_argument("--to", default=".mp3")
    p = sub.add_parser("media-frame"); p.add_argument("files", nargs="+"); p.add_argument("--at", type=float, default=0.0)
    p = sub.add_parser("media-trim"); p.add_argument("files", nargs="+")
    p.add_argument("--start", type=float, required=True); p.add_argument("--end", type=float); p.add_argument("--accurate", action="store_true")

    p = sub.add_parser("text-encoding"); p.add_argument("files", nargs="+")
    p.add_argument("--to", required=True, type=str.lower, choices=list(text._ENCODINGS))
    p = sub.add_parser("text-eol"); p.add_argument("files", nargs="+"); p.add_argument("--style", choices=["crlf", "lf"], required=True)
    p = sub.add_parser("json-format"); p.add_argument("files", nargs="+"); p.add_argument("--sort-keys", action="store_true")

    p = sub.add_parser("archive-extract"); p.add_argument("files", nargs="+")
    p = sub.add_parser("archive-compress"); p.add_argument("files", nargs="+"); p.add_argument("--format", default="zip")

    p = sub.add_parser("folder-tree"); p.add_argument("files", nargs="+")
    p = sub.add_parser("folder-empty"); p.add_argument("files", nargs="+"); p.add_argument("--yes", action="store_true")
    p = sub.add_parser("folder-dupes"); p.add_argument("files", nargs="+")

    p = sub.add_parser("config-show")

    p = sub.add_parser("pdf-merge"); p.add_argument("files", nargs="+")
    p = sub.add_parser("pdf-split"); p.add_argument("files", nargs="+")
    p = sub.add_parser("pdf-text"); p.add_argument("files", nargs="+")
    p = sub.add_parser("pdf-from-images"); p.add_argument("files", nargs="+")

    p = sub.add_parser("folder-rename"); p.add_argument("files", nargs="+")
    p.add_argument("--prefix", default=""); p.add_argument("--suffix", default=""); p.add_argument("--numbering", action="store_true")
    p.add_argument("--pattern"); p.add_argument("--replacement", default="")
    p.add_argument("--yes", action="store_true", dest="yes",
                   help="apply the rename plan (default is dry-run)")
    p.add_argument("--execute", action="store_true", dest="yes",
                   help=argparse.SUPPRESS)  # deprecated alias of --yes
    p = sub.add_parser("folder-dedupe-trash"); p.add_argument("files", nargs="+"); p.add_argument("--yes", action="store_true")

    p = sub.add_parser("media-rotate"); p.add_argument("files", nargs="+"); p.add_argument("--deg", type=int, required=True, choices=[90, 180, 270])
    p = sub.add_parser("media-resize"); p.add_argument("files", nargs="+")
    p.add_argument("--width", type=int); p.add_argument("--height", type=int); p.add_argument("--scale", type=float)

    p = sub.add_parser("img-ocr"); p.add_argument("files", nargs="+"); p.add_argument("--lang")

    p = sub.add_parser("media-subs"); p.add_argument("files", nargs="+"); p.add_argument("--index", type=int, default=0)
    p = sub.add_parser("folder-analyze"); p.add_argument("files", nargs="+")
    p = sub.add_parser("img-ico"); p.add_argument("files", nargs="+")
    p = sub.add_parser("img-exif"); p.add_argument("files", nargs="+")
    p = sub.add_parser("img-svg"); p.add_argument("files", nargs="+"); p.add_argument("--width", type=int)

    args = ap.parse_args(argv)
    files = _paths(args) if getattr(args, "files", None) else []

    try:
        if args.cmd == "inspect":
            for f in files:
                r = inspect_op.inspect_file(f)
                warn = "  <-- extension mismatch" if r["mismatch"] else ""
                print(f"{r['path']}: {r['detected']} ({r['size']} bytes){warn}")
        elif args.cmd == "img-convert":
            for f in files: print(image.convert(f, args.to))
        elif args.cmd == "img-resize":
            for f in files: print(image.resize(f, args.percent, args.width, args.height))
        elif args.cmd == "img-rotate":
            for f in files: print(image.rotate(f, args.degrees))
        elif args.cmd == "img-strip":
            for f in files: print(image.strip_metadata(f))
        elif args.cmd == "img-compress":
            target = _parse_size(args.to_size)
            for f in files: print(image.compress_to_size(f, target))
        elif args.cmd == "img-bgremove":
            for f in files: print(image.remove_background_color(f, tolerance=args.tolerance))
        elif args.cmd == "data-convert":
            for f in files: print(datafmt.convert(f, args.to))
        elif args.cmd == "media-convert":
            for f in files: print(media.convert(f, args.to))
        elif args.cmd == "media-compress":
            target = _parse_size(args.to_size)
            for f in files: print(media.compress_to_size(f, target))
        elif args.cmd == "media-audio":
            for f in files: print(media.extract_audio(f, args.to))
        elif args.cmd == "media-frame":
            for f in files: print(media.extract_frame(f, args.at))
        elif args.cmd == "media-trim":
            for f in files: print(media.trim(f, args.start, args.end, args.accurate))
        elif args.cmd == "text-encoding":
            for f in files: print(text.convert_encoding(f, args.to))
        elif args.cmd == "text-eol":
            for f in files: print(text.convert_line_endings(f, args.style))
        elif args.cmd == "json-format":
            for f in files: print(text.format_json(f, args.sort_keys))
        elif args.cmd == "archive-extract":
            for f in files: print(archive.extract(f))
        elif args.cmd == "archive-compress":
            for f in files: print(archive.compress_folder(f, args.format))
        elif args.cmd == "folder-tree":
            for f in files: print(folder.tree(f))
        elif args.cmd == "folder-empty":
            for f in files:
                empties = folder.find_empty_dirs(f)
                for d in empties:
                    print(d)
                    if args.yes:
                        folder.trash_path(d)
                if not args.yes and empties:
                    print("(dry-run; pass --yes to trash)", file=sys.stderr)
        elif args.cmd == "folder-dupes":
            for f in files:
                for group in folder.find_duplicates(f):
                    print(" = ".join(str(p) for p in group))
        elif args.cmd == "folder-rename":
            for f in files:
                if args.pattern is not None:
                    plan = folder.plan_rename(f, pattern=args.pattern, replacement=args.replacement or "")
                else:
                    plan = folder.plan_rename(f, args.prefix, args.suffix, args.numbering)
                for old, new in plan:
                    print(f"{old} -> {new}")
                if args.yes:
                    folder.execute_rename(plan)
                else:
                    print("(dry-run; pass --yes to apply)", file=sys.stderr)
        elif args.cmd == "config-show":
            print(json.dumps(settings.load_settings(), ensure_ascii=False, indent=2))
        elif args.cmd == "pdf-merge":
            from . import pdf

            print(pdf.merge_pdfs(files))
        elif args.cmd == "pdf-split":
            from . import pdf

            for f in files:
                for out in pdf.split_pdf(f):
                    print(out)
        elif args.cmd == "pdf-text":
            from . import pdf

            for f in files:
                print(pdf.pdf_to_text(f))
        elif args.cmd == "pdf-from-images":
            from . import pdf

            print(pdf.images_to_pdf(files))
        elif args.cmd == "folder-dedupe-trash":
            for f in files:
                groups = folder.find_duplicates(f)
                n = sum(len(g) - 1 for g in groups)
                print(f"{n} duplicate file(s) in {len(groups)} group(s) would be trashed")
                if args.yes:
                    for p in folder.trash_duplicates(f):
                        print(p)
                elif n:
                    print("(dry-run; pass --yes to trash)", file=sys.stderr)
        elif args.cmd == "media-rotate":
            for f in files:
                print(media.rotate(f, args.deg))
        elif args.cmd == "media-resize":
            for f in files:
                print(media.resize_video(f, args.width, args.height, args.scale))
        elif args.cmd == "img-ocr":
            for f in files:
                print(image.ocr(f, args.lang))
        elif args.cmd == "media-subs":
            for f in files:
                print(media.extract_subtitles(f, args.index))
        elif args.cmd == "folder-analyze":
            for d in files:
                print(json.dumps(folder.analyze(d), ensure_ascii=False, indent=2))
        elif args.cmd == "img-ico":
            for f in files:
                print(image.to_ico(f))
        elif args.cmd == "img-exif":
            for f in files:
                print(json.dumps(image.exif_view(f), ensure_ascii=False, indent=2))
        elif args.cmd == "img-svg":
            for f in files:
                print(image.svg_to_png(f, args.width))
    except ToolMissingError as e:
        print(f"error: {e}", file=sys.stderr)
        return 3
    except subprocess.CalledProcessError as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    except (ValueError, RuntimeError, OSError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
