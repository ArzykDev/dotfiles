#!/usr/bin/env python3
"""
analyze.py — walk a folder of video files and report what's inside each one,
so you can decide encode parameters. Prints a human table and, with --json,
a machine-readable summary.

Usage:
  analyze.py <folder-or-file> [--json]

For each video it reports: container size, video codec/resolution/bit-depth/
bitrate, every audio track (codec/channels/language/bitrate, lossless flag),
subtitle tracks (codec/language), attachment count (fonts), and chapters.
"""
from __future__ import annotations
import argparse
import json
import subprocess
from pathlib import Path

VIDEO_EXTS = {".mkv", ".mp4", ".m4v", ".mov", ".webm", ".avi", ".ts"}
LOSSLESS = {"flac", "alac", "mlp", "truehd", "pcm_s16le", "pcm_s24le",
            "pcm_s32le", "pcm_s16be", "pcm_s24be", "pcm_bluray", "pcm_dvd"}


def probe(path: Path) -> dict:
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-print_format", "json",
         "-show_streams", "-show_format", str(path)],
        check=True, capture_output=True, text=True).stdout
    return json.loads(out)


def find_videos(root: Path) -> list[Path]:
    if root.is_file():
        return [root]
    return sorted(p for p in root.rglob("*") if p.suffix.lower() in VIDEO_EXTS)


def br_mbps(v) -> str:
    try:
        return f"{int(v)/1e6:.2f}Mb/s"
    except (TypeError, ValueError):
        return "?"


def summarize(path: Path) -> dict:
    info = probe(path)
    fmt = info.get("format", {})
    size = int(fmt.get("size", 0))
    dur = float(fmt.get("duration", 0) or 0)
    d = {"file": str(path), "size_mib": round(size / 2**20, 1),
         "duration_s": round(dur, 1), "video": None, "audio": [],
         "subs": [], "attachments": 0, "chapters": 0}
    for s in info["streams"]:
        t = s.get("codec_type")
        tags = s.get("tags", {})
        if t == "video" and d["video"] is None:
            d["video"] = {
                "codec": s.get("codec_name"),
                "profile": s.get("profile"),
                "w": s.get("width"), "h": s.get("height"),
                "pix_fmt": s.get("pix_fmt"),
                "bit_depth": s.get("bits_per_raw_sample"),
                "bitrate": s.get("bit_rate") or fmt.get("bit_rate"),
                "color_transfer": s.get("color_transfer"),
                "color_primaries": s.get("color_primaries"),
            }
        elif t == "audio":
            codec = s.get("codec_name")
            d["audio"].append({
                "codec": codec, "channels": s.get("channels"),
                "lang": tags.get("language", ""), "title": tags.get("title", ""),
                "bitrate": s.get("bit_rate"),
                "lossless": codec in LOSSLESS,
                "default": int(s.get("disposition", {}).get("default", 0)),
            })
        elif t == "subtitle":
            d["subs"].append({
                "codec": s.get("codec_name"), "lang": tags.get("language", ""),
                "title": tags.get("title", ""),
                "forced": int(s.get("disposition", {}).get("forced", 0)),
            })
        elif t == "attachment":
            d["attachments"] += 1
    # chapters
    ch = subprocess.run(
        ["ffprobe", "-v", "error", "-print_format", "json", "-show_chapters",
         str(path)], check=True, capture_output=True, text=True).stdout
    d["chapters"] = len(json.loads(ch).get("chapters", []))
    return d


def print_human(items: list[dict]) -> None:
    total = 0
    hdr_flag = False
    for d in items:
        total += d["size_mib"]
        v = d["video"] or {}
        print(f"\n\033[1m{Path(d['file']).name}\033[0m  "
              f"({d['size_mib']:,.0f} MiB, {d['duration_s']/60:.0f} min)")
        ct = v.get("color_transfer")
        is_hdr = ct in ("smpte2084", "arib-std-b67")
        hdr_flag = hdr_flag or is_hdr
        print(f"  video : {v.get('codec')} {v.get('profile')} "
              f"{v.get('w')}x{v.get('h')} {v.get('pix_fmt')} "
              f"{br_mbps(v.get('bitrate'))}"
              + ("  \033[33m[HDR: %s]\033[0m" % ct if is_hdr else ""))
        for a in d["audio"]:
            mark = "\033[32mLOSSLESS\033[0m" if a["lossless"] else "lossy"
            dflt = " *default" if a["default"] else ""
            print(f"  audio : {a['codec']} {a['channels']}ch "
                  f"[{a['lang'] or '??'}] {a['title']} — {mark}"
                  f"{' ' + br_mbps(a['bitrate']) if a['bitrate'] else ''}{dflt}")
        for s in d["subs"]:
            forced = " (forced)" if s["forced"] else ""
            print(f"  sub   : {s['codec']} [{s['lang'] or '??'}] "
                  f"{s['title']}{forced}")
        print(f"  attachments(fonts): {d['attachments']}   chapters: {d['chapters']}")
    print(f"\n\033[1mTOTAL: {len(items)} files, {total/1024:.2f} GiB\033[0m")
    if hdr_flag:
        print("\033[33mNOTE: HDR content detected — read references/baseline.md "
              "'HDR' section before encoding (color metadata must be preserved).\033[0m")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("path", type=Path)
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()
    vids = find_videos(args.path)
    if not vids:
        raise SystemExit(f"no video files under {args.path}")
    items = [summarize(v) for v in vids]
    if args.json:
        print(json.dumps(items, indent=2))
    else:
        print_human(items)


if __name__ == "__main__":
    main()
