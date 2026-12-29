#!/usr/bin/env python3
"""
transcode.py — quality-first re-encode of a single video file, preserving
everything else (audio-track languages/titles/flags, ASS subtitles, font
attachments, chapters, container title).

Pipeline (two stages, by design):
  1. ffmpeg  : re-encode video (SVT-AV1 by default) + transcode lossless audio
               to Opus / copy lossy audio  ->  work/<name>.av.mkv
               (no subtitles, no attachments, no chapters here)
  2. mkvmerge: mux the new A/V with the ORIGINAL file's subtitles + font
               attachments + chapters + tags  ->  final output

Why two stages: mkvmerge is the reliable muxer for MKV (fonts, chapters,
ASS subtitle codec IDs, dispositions). ffmpeg is only used to produce the
elementary A/V, never to mux the final MKV.

Subcommands:
  plan     Print the per-stream decisions (no encoding).
  encode   Run the full pipeline.

See references/baseline.md for the reasoning behind the defaults.
"""
from __future__ import annotations
import argparse
import json
import shlex
import subprocess
import sys
from pathlib import Path

# Codecs that are lossless (or lossless-ish) and worth transcoding to Opus.
# DTS is left out: its core is lossy and DTS-HD MA detection is fiddly.
# Override with --transcode-codecs.
LOSSLESS = {"flac", "alac", "mlp", "pcm_s16le", "pcm_s24le", "pcm_s32le",
            "pcm_s16be", "pcm_s24be", "pcm_bluray", "pcm_dvd", "truehd"}


def run(cmd: list[str], dry: bool, ok: tuple[int, ...] = (0,)) -> None:
    print("+ " + " ".join(shlex.quote(c) for c in cmd), file=sys.stderr)
    if not dry and (code := subprocess.run(cmd).returncode) not in ok:
        raise SystemExit(f"{cmd[0]} failed with exit code {code}")


def probe(path: Path) -> dict:
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-print_format", "json",
         "-show_streams", "-show_format", str(path)],
        check=True, capture_output=True, text=True).stdout
    return json.loads(out)


def opus_bitrate(channels: int, stereo_kbps: int) -> tuple[str, list[str]]:
    """Return (bitrate, extra_args) for an Opus target given channel count."""
    if channels <= 2:
        return f"{stereo_kbps}k", []
    if channels <= 6:
        return "256k", ["-mapping_family", "1"]
    return "384k", ["-mapping_family", "1"]


def build_audio_plan(streams: list[dict], transcode_set: set[str],
                     stereo_kbps: int) -> list[dict]:
    plan = []
    a_idx = 0
    for s in streams:
        if s.get("codec_type") != "audio":
            continue
        codec = s.get("codec_name", "")
        ch = int(s.get("channels", 2) or 2)
        disp = s.get("disposition", {})
        item = {
            "a_idx": a_idx,
            "codec": codec,
            "channels": ch,
            "default": int(disp.get("default", 0)),
            "forced": int(disp.get("forced", 0)),
            "lang": s.get("tags", {}).get("language", ""),
            "title": s.get("tags", {}).get("title", ""),
        }
        if codec in transcode_set:
            br, extra = opus_bitrate(ch, stereo_kbps)
            item.update(action="opus", bitrate=br, extra=extra)
        else:
            item.update(action="copy")
        plan.append(item)
        a_idx += 1
    return plan


def video_stream(streams: list[dict]) -> dict:
    for s in streams:
        if s.get("codec_type") == "video":
            return s
    raise SystemExit("no video stream found")


def build_ffmpeg_cmd(src: Path, av_out: Path, crf: int, preset: int,
                     svt_params: str, pix_fmt: str, audio_plan: list[dict],
                     vstream: dict, vf: str = "") -> list[str]:
    cmd = ["ffmpeg", "-y", "-i", str(src),
           "-map", "0:v:0",
           "-c:v", "libsvtav1", "-preset", str(preset), "-crf", str(crf),
           "-g", "240", "-pix_fmt", pix_fmt,
           "-svtav1-params", svt_params]
    if vf:
        cmd += ["-vf", vf]
    # preserve video default flag
    cmd += ["-disposition:v:0",
            "default" if int(vstream.get("disposition", {}).get("default", 1)) else "0"]

    for a in audio_plan:
        cmd += ["-map", "0:a:%d" % a["a_idx"]]
    for a in audio_plan:
        i = a["a_idx"]
        if a["action"] == "opus":
            cmd += ["-c:a:%d" % i, "libopus", "-b:a:%d" % i, a["bitrate"]]
            if a["channels"] > 2:
                # libopus needs an explicit surround mapping family for >2ch
                cmd += ["-mapping_family:a:%d" % i, "1"]
        else:
            cmd += ["-c:a:%d" % i, "copy"]
        # disposition per audio track
        flags = []
        if a["default"]:
            flags.append("default")
        if a["forced"]:
            flags.append("forced")
        cmd += ["-disposition:a:%d" % i, "+".join(flags) if flags else "0"]

    # carry stream metadata (language/title) that ffmpeg copies by default;
    # drop everything we will re-add from source via mkvmerge.
    cmd += ["-map_metadata", "0", "-map_chapters", "-1", "-sn", "-dn",
            str(av_out)]
    return cmd


def build_mkvmerge_cmd(av: Path, src: Path, out: Path, title: str) -> list[str]:
    cmd = ["mkvmerge", "-o", str(out)]
    if title:
        cmd += ["--title", title]
    # A/V from the freshly encoded file
    cmd += [str(av)]
    # subtitles + attachments + chapters + tags from the original
    cmd += ["--no-video", "--no-audio", str(src)]
    return cmd


def human_plan(src: Path, vstream: dict, audio_plan: list[dict],
               crf: int, preset: int) -> str:
    lines = [f"# Plan for {src.name}",
             f"  video : {vstream.get('codec_name')} "
             f"{vstream.get('width')}x{vstream.get('height')} "
             f"{vstream.get('pix_fmt')} -> libsvtav1 crf={crf} preset={preset}"]
    for a in audio_plan:
        tag = f"{a['lang'] or '??'} {a['title'] or ''}".strip()
        if a["action"] == "opus":
            lines.append(f"  audio : [{tag}] {a['codec']} {a['channels']}ch "
                         f"-> opus {a['bitrate']}")
        else:
            lines.append(f"  audio : [{tag}] {a['codec']} {a['channels']}ch -> copy")
    lines.append("  subs/fonts/chapters/title : copied verbatim from source (mkvmerge)")
    return "\n".join(lines)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", choices=["plan", "encode"])
    ap.add_argument("--input", "-i", required=True, type=Path)
    ap.add_argument("--output", "-o", type=Path)
    ap.add_argument("--crf", type=int, default=30)
    ap.add_argument("--preset", type=int, default=6)
    ap.add_argument("--svt-params",
                    default="tune=0:film-grain=0:enable-variance-boost=1:enable-qm=1:qm-min=0:luminance-qp-bias=25:tf-strength=0",
                    help="SVT-AV1 params passed via -svtav1-params")
    ap.add_argument("--pix-fmt", default="yuv420p10le")
    ap.add_argument("--vf", default="",
                    help="ffmpeg video filter, e.g. comb-aware deinterlace "
                         "'idet,bwdif=mode=send_frame:deint=interlaced'")
    ap.add_argument("--opus-stereo-kbps", type=int, default=160)
    ap.add_argument("--transcode-codecs", default=",".join(sorted(LOSSLESS)),
                    help="comma list of source audio codecs to send to Opus")
    ap.add_argument("--workdir", type=Path,
                    help="where the intermediate A/V file lives (default: output dir)")
    ap.add_argument("--keep-intermediate", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    src = args.input
    if not src.exists():
        raise SystemExit(f"input not found: {src}")

    info = probe(src)
    streams = info["streams"]
    vstream = video_stream(streams)
    transcode_set = {c.strip() for c in args.transcode_codecs.split(",") if c.strip()}
    audio_plan = build_audio_plan(streams, transcode_set, args.opus_stereo_kbps)
    title = info.get("format", {}).get("tags", {}).get("title", "")

    print(human_plan(src, vstream, audio_plan, args.crf, args.preset), file=sys.stderr)
    if args.cmd == "plan":
        return

    if not args.output:
        raise SystemExit("--output is required for encode")
    out = args.output
    out.parent.mkdir(parents=True, exist_ok=True)
    workdir = args.workdir or out.parent
    workdir.mkdir(parents=True, exist_ok=True)
    av = workdir / (out.stem + ".av.mkv")

    ff = build_ffmpeg_cmd(src, av, args.crf, args.preset, args.svt_params,
                          args.pix_fmt, audio_plan, vstream, args.vf)
    run(ff, args.dry_run)

    # The final name appears only once the file is complete, because batch.py skips names that exist.
    part = out.with_name(out.stem + ".part.mkv")
    mm = build_mkvmerge_cmd(av, src, part, title)
    run(mm, args.dry_run, ok=(0, 1))  # mkvmerge exits 1 for warnings, the file is complete then
    if not args.dry_run:
        part.replace(out)

    if not args.keep_intermediate and not args.dry_run and av.exists():
        av.unlink()

    if not args.dry_run and out.exists():
        s0 = src.stat().st_size
        s1 = out.stat().st_size
        print(f"\n{src.name}\n  {s0/2**20:,.0f} MiB -> {s1/2**20:,.0f} MiB "
              f"({100*s1/s0:.1f}% of source, saved {(s0-s1)/2**20:,.0f} MiB)",
              file=sys.stderr)


if __name__ == "__main__":
    main()
