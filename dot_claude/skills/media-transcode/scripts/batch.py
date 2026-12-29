#!/usr/bin/env python3
"""
batch.py — run transcode.py over a whole folder tree, mirroring subfolders
(Extras/, Specials/, ...), resuming past already-encoded files, and running a
track-integrity QA on each result. Prints a running summary and a final table.

Usage:
  batch.py --input-dir SRC --output-dir DST --crf 30 --preset 6 [options]

Options mirror transcode.py: --svt-params, --transcode-codecs,
--opus-stereo-kbps, --pix-fmt. Plus:
  --qa tracks|none   per-file QA (default tracks; cheap). Full VMAF is slow, so
                     do it separately on a spot file with qa.py.
  --no-skip-existing encode again even if the output exists.

Encoding is CPU-bound and already multi-threaded, so this runs files
sequentially — that's the fastest wall-clock for a single machine.
"""
from __future__ import annotations
import argparse
import subprocess
import sys
import time
from pathlib import Path

VIDEO_EXTS = {".mkv", ".mp4", ".m4v", ".mov", ".webm", ".avi", ".ts"}
HERE = Path(__file__).resolve().parent


def find_videos(root: Path) -> list[Path]:
    return sorted(p for p in root.rglob("*") if p.suffix.lower() in VIDEO_EXTS)


def size_mib(p: Path) -> float:
    return p.stat().st_size / 2**20 if p.exists() else 0.0


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--input-dir", required=True, type=Path)
    ap.add_argument("--output-dir", required=True, type=Path)
    ap.add_argument("--crf", type=int, default=30)
    ap.add_argument("--preset", type=int, default=6)
    ap.add_argument("--svt-params",
                    default="tune=0:film-grain=0:enable-variance-boost=1:enable-qm=1:qm-min=0:luminance-qp-bias=25:tf-strength=0")
    ap.add_argument("--pix-fmt", default="yuv420p10le")
    ap.add_argument("--opus-stereo-kbps", type=int, default=160)
    ap.add_argument("--transcode-codecs", default=None)
    ap.add_argument("--qa", choices=["tracks", "none"], default="tracks")
    ap.add_argument("--no-skip-existing", dest="skip_existing", action="store_false")
    args = ap.parse_args()

    src_root = args.input_dir
    vids = find_videos(src_root)
    if not vids:
        raise SystemExit(f"no videos under {src_root}")
    if len({v.with_suffix("") for v in vids}) < len(vids):
        raise SystemExit("two videos differ only in their extension and would share one output name")

    print(f"Batch: {len(vids)} files  {src_root}  ->  {args.output_dir}\n")
    results = []
    src_total = out_total = 0.0
    t_start = time.time()

    for i, src in enumerate(vids, 1):
        rel = src.relative_to(src_root)
        out = (args.output_dir / rel).with_suffix(".mkv")  # mkvmerge always writes Matroska
        s_in = size_mib(src)
        header = f"[{i}/{len(vids)}] {rel}"
        if args.skip_existing and out.exists() and size_mib(out) > 1:
            s_out = size_mib(out)
            print(f"{header}\n  SKIP (exists) {s_in:,.0f} -> {s_out:,.0f} MiB")
            results.append((str(rel), s_in, s_out, "skipped"))
            src_total += s_in
            out_total += s_out
            continue

        print(f"{header}\n  encoding {s_in:,.0f} MiB ...", flush=True)
        t0 = time.time()
        cmd = [sys.executable, str(HERE / "transcode.py"), "encode",
               "-i", str(src), "-o", str(out),
               "--crf", str(args.crf), "--preset", str(args.preset),
               "--svt-params", args.svt_params, "--pix-fmt", args.pix_fmt,
               "--opus-stereo-kbps", str(args.opus_stereo_kbps)]
        if args.transcode_codecs is not None:
            cmd += ["--transcode-codecs", args.transcode_codecs]
        r = subprocess.run(cmd)
        dt = time.time() - t0
        if r.returncode != 0:
            print(f"  \033[31mENCODE FAILED\033[0m (exit {r.returncode})")
            results.append((str(rel), s_in, 0.0, "encode-failed"))
            continue

        s_out = size_mib(out)
        qa_note = ""
        if args.qa == "tracks":
            q = subprocess.run(
                [sys.executable, str(HERE / "qa.py"), "tracks",
                 "-s", str(src), "-o", str(out)],
                capture_output=True, text=True)
            ok = "ALL INTACT" in q.stdout
            qa_note = "tracks OK" if ok else "\033[31mTRACKS MISMATCH\033[0m"
            if not ok:
                print(q.stdout)
        pct = 100 * s_out / s_in if s_in else 0
        print(f"  done in {dt/60:.1f} min  {s_in:,.0f} -> {s_out:,.0f} MiB "
              f"({pct:.1f}%)  {qa_note}")
        results.append((str(rel), s_in, s_out,
                        "ok" if "MISMATCH" not in qa_note else "tracks-mismatch"))
        src_total += s_in
        out_total += s_out

    dt_all = (time.time() - t_start) / 60
    print("\n" + "=" * 60)
    print(f"DONE  {len(results)} files in {dt_all:.0f} min")
    print(f"  {src_total/1024:,.2f} GiB -> {out_total/1024:,.2f} GiB "
          f"({100*out_total/src_total:.1f}% of source, "
          f"saved {(src_total-out_total)/1024:,.2f} GiB)")
    bad = [r for r in results if r[3] not in ("ok", "skipped")]
    if bad:
        print(f"  \033[31m{len(bad)} file(s) need attention:\033[0m")
        for r in bad:
            print(f"    {r[3]}: {r[0]}")
    else:
        print("  \033[32mall files ok\033[0m")


if __name__ == "__main__":
    main()
