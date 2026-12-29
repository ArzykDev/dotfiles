#!/usr/bin/env python3
"""
rename.py — after encoding, bring output filenames (and their folder) in line
with what the files now are:
  * swap codec descriptors in the name (e.g. "HEVC FLAC AAC" -> "AV1 Opus AAC"),
  * recompute the trailing [XXXXXXXX] CRC32 so it's valid for the new file (the
    source's CRC no longer matches once you re-encode),
  * optionally re-tag the release group so your own encodes are distinguishable
    from the source release,
  * optionally rename the containing folder too.

Release-name conventions vary too much to auto-parse reliably, so codec swaps
are given explicitly as literal substring replacements (derive them from the
analyze/plan step: video HEVC->AV1, lossless FLAC->Opus, etc.). Everything else
in the name is left alone.

Dry-run by default — pass --go to apply.

Examples:
  # codec tags + CRC, files and folder
  rename.py --dir "OUT" \
      --replace "HEVC FLAC AAC=AV1 Opus AAC" --replace "HEVC FLAC=AV1 Opus" \
      --rename-folder --go

  # also replace the group tag [OldGroup] -> [YourTag] everywhere
  rename.py --dir "OUT" --replace "HEVC=AV1" \
      --group "OldGroup=YourTag" --rename-folder --go

  # keep the source group but append your own encoder tag before the CRC
  rename.py --dir "OUT" --replace "HEVC=AV1" --group-add "YourTag" --go
"""
from __future__ import annotations
import argparse
import re
import zlib
from pathlib import Path

VIDEO_EXTS = {".mkv", ".mp4", ".m4v", ".mov"}
CRC_RE = re.compile(r"\[[0-9A-Fa-f]{8}\]")


def crc32(p: Path) -> str:
    c = 0
    with p.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            c = zlib.crc32(chunk, c)
    return f"{c & 0xFFFFFFFF:08X}"


def apply_text(name: str, replaces: list[tuple[str, str]],
               group_map: tuple[str, str] | None) -> str:
    for old, new in replaces:
        name = name.replace(old, new)
    if group_map:
        old, new = group_map
        name = name.replace(f"[{old}]", f"[{new}]")
    return name


def add_group_tag(name: str, tag: str) -> str:
    tok = f"[{tag}]"
    if tok in name:
        return name
    # insert before the CRC token if present, else before the extension
    m = CRC_RE.search(name)
    if m:
        return name[:m.start()] + tok + " " + name[m.start():]
    p = Path(name)
    return f"{p.stem} {tok}{p.suffix}"


def main() -> None:
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--dir", required=True, type=Path)
    ap.add_argument("--replace", action="append", default=[],
                    metavar="OLD=NEW", help="literal substring swap (repeatable)")
    ap.add_argument("--group", metavar="OLD=NEW",
                    help="replace the bracketed group token [OLD] -> [NEW]")
    ap.add_argument("--group-add", metavar="TAG",
                    help="append a [TAG] to each name (before the CRC token)")
    ap.add_argument("--no-crc", action="store_true",
                    help="do not recompute the CRC32 tag")
    ap.add_argument("--rename-folder", action="store_true",
                    help="also rename the --dir folder itself")
    ap.add_argument("--go", action="store_true", help="apply (default: dry-run)")
    args = ap.parse_args()

    replaces = []
    for r in args.replace:
        if "=" not in r:
            raise SystemExit(f"--replace needs OLD=NEW, got: {r}")
        old, new = r.split("=", 1)
        replaces.append((old, new))
    group_map = None
    if args.group:
        if "=" not in args.group:
            raise SystemExit("--group needs OLD=NEW")
        o, n = args.group.split("=", 1)
        group_map = (o, n)

    root = args.dir
    files = sorted(p for p in root.rglob("*") if p.suffix.lower() in VIDEO_EXTS)
    if not files:
        raise SystemExit(f"no video files under {root}")

    tag = "GO" if args.go else "DRY"
    n_changed = 0
    for p in files:
        name = apply_text(p.name, replaces, group_map)
        if args.group_add:
            name = add_group_tag(name, args.group_add)
        if not args.no_crc:
            name = CRC_RE.sub(f"[{crc32(p)}]", name)
        if name == p.name:
            continue
        n_changed += 1
        print(f"[{tag}] {p.name}\n    -> {name}")
        if args.go:
            p.rename(p.with_name(name))

    # rename the folder last so file paths above stay valid
    if args.rename_folder:
        new_dir_name = apply_text(root.name, replaces, group_map)
        if new_dir_name != root.name:
            print(f"[{tag}] folder: {root.name}\n    -> {new_dir_name}")
            if args.go:
                root.rename(root.with_name(new_dir_name))

    print(f"\n{n_changed} file(s) "
          + ("renamed" if args.go else "would change (dry-run; pass --go)"))


if __name__ == "__main__":
    main()
