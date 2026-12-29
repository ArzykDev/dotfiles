#!/usr/bin/env python3
"""
qa.py — verify a re-encode did not silently drop or mangle anything, and
measure how close the picture stayed to the source.

Two checks:
  tracks  Compare source vs output track inventory: audio/subtitle count,
          languages, titles, default/forced flags, attachment (font) count,
          chapter count, container title. Reports any drift.
  vmaf    Full-file VMAF of output vs source (the real quality number, not the
          sampled prediction from crf-search).

Usage:
  qa.py tracks --source SRC --output OUT
  qa.py vmaf   --source SRC --output OUT [--model MODEL]
  qa.py all    --source SRC --output OUT
"""
from __future__ import annotations
import argparse
import json
import subprocess
import sys
import tempfile
from pathlib import Path


def probe(path: Path) -> dict:
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-print_format", "json",
         "-show_streams", "-show_format", "-show_chapters", str(path)],
        check=True, capture_output=True, text=True).stdout
    return json.loads(out)


def inventory(path: Path) -> dict:
    info = probe(path)
    inv = {"audio": [], "subs": [], "attachments": 0,
           "chapters": len(info.get("chapters", [])),
           "title": info.get("format", {}).get("tags", {}).get("title", "")}
    for s in info["streams"]:
        t = s.get("codec_type")
        tags = s.get("tags", {})
        disp = s.get("disposition", {})
        if t == "audio":
            inv["audio"].append((tags.get("language", ""), tags.get("title", ""),
                                 int(disp.get("default", 0)), int(disp.get("forced", 0))))
        elif t == "subtitle":
            inv["subs"].append((s.get("codec_name"), tags.get("language", ""),
                                tags.get("title", ""), int(disp.get("default", 0)),
                                int(disp.get("forced", 0))))
        elif t == "attachment":
            inv["attachments"] += 1
    return inv


def check_tracks(src: Path, out: Path) -> bool:
    a, b = inventory(src), inventory(out)
    ok = True

    def cmp(label, x, y):
        nonlocal ok
        status = "OK " if x == y else "\033[31mDIFF\033[0m"
        if x != y:
            ok = False
        print(f"  [{status}] {label}:\n      src: {x}\n      out: {y}")

    print(f"Track QA: {out.name}")
    cmp("audio tracks (lang,title,default,forced)", a["audio"], b["audio"])
    cmp("subtitle tracks (codec,lang,title,default,forced)", a["subs"], b["subs"])
    cmp("attachment (font) count", a["attachments"], b["attachments"])
    cmp("chapter count", a["chapters"], b["chapters"])
    cmp("container title", a["title"], b["title"])
    print("  => " + ("\033[32mALL INTACT\033[0m" if ok
                     else "\033[31mMISMATCH — investigate before batching\033[0m"))
    return ok


def measure_vmaf(src: Path, out: Path, model: str | None, ref_vf: str = "") -> float:
    # distorted (out) [0:v] vs reference (src) [1:v]
    libvmaf = "libvmaf=n_threads=%d" % max(1, __import__("os").cpu_count() or 4)
    if model:
        libvmaf += f":model=path={model}"
    with tempfile.TemporaryDirectory() as tmp:
        log = f"{tmp}/vmaf.json"
        libvmaf += f":log_fmt=json:log_path={log}"
        cmd = ["ffmpeg", "-hide_banner", "-i", str(out), "-i", str(src),
               "-lavfi", f"[0:v]setpts=PTS-STARTPTS[dist];"
                         f"[1:v]{ref_vf + ',' if ref_vf else ''}setpts=PTS-STARTPTS[ref];[dist][ref]{libvmaf}",
               "-f", "null", "-"]
        print("+ " + " ".join(cmd), file=sys.stderr)
        subprocess.run(cmd, check=True)
        data = json.loads(Path(log).read_text())
    return data["pooled_metrics"]["vmaf"]["mean"]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["tracks", "vmaf", "all"])
    ap.add_argument("--source", "-s", required=True, type=Path)
    ap.add_argument("--output", "-o", required=True, type=Path)
    ap.add_argument("--model", help="path to a VMAF model json (optional)")
    ap.add_argument("--ref-vf", default="",
                    help="filter applied to the reference, so VMAF measures only "
                         "encode loss when the encode used transcode.py --vf")
    args = ap.parse_args()

    ok = True
    if args.cmd in ("tracks", "all"):
        ok = check_tracks(args.source, args.output)
    if args.cmd in ("vmaf", "all"):
        v = measure_vmaf(args.source, args.output, args.model, args.ref_vf)
        print(f"\nFull-file VMAF (output vs source): \033[1m{v:.2f}\033[0m")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
