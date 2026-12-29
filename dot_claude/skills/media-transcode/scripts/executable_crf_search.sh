#!/usr/bin/env bash
# crf_search.sh — find the smallest CRF that still meets a VMAF target for a
# given file, using ab-av1's sample-based binary search. This is the core
# "find good parameters without guessing" step. It only encodes a few short
# samples, so it is much faster than a full encode.
#
# Usage:
#   crf_search.sh <input> [extra ab-av1 args...]
#
# Env overrides (defaults tuned for 1080p anime, SVT-AV1 10-bit):
#   PRESET=6        SVT-AV1 preset. MUST match the final encode preset, because
#                   the ideal CRF shifts with preset. 4=archival/slow, 6=balanced,
#                   8=fast. Search at the same preset you will encode at.
#   MIN_VMAF=95     Quality floor. NOTE: VMAF averages frames and under-weights
#                   small-region / motion artifacts (e.g. mosquito noise around a
#                   talking mouth on an otherwise static anime frame), so target
#                   95+ here, not 93 — 93 can look fine on paper yet show visible
#                   noise in limited animation. For a more motion-aware search use
#                   ab-av1's --min-xpsnr instead. 95≈transparent, 90≈aggressive.
#   MAX_PCT=90      Reject a CRF whose predicted size exceeds this % of source.
#   SVT=tune=0:film-grain=0:enable-variance-boost=1:enable-qm=1:qm-min=0:luminance-qp-bias=25:tf-strength=0
#                   tune=0 → visual quality; grain off for clean anime;
#                   variance-boost + quant-matrices push bits into flat regions
#                   (anime faces/gradients) where that mouth-noise artifact lives;
#                   luminance-qp-bias=25 feeds bits to dark frames (SVT starves
#                   them → blocky fades/dark scenes); tf-strength=0 kills the
#                   alt-ref ghost of the previous scene on fades to/from black.
#                   For live-action grain (keep tf-strength up) see baseline.md.
#   PIXFMT=yuv420p10le
#
# The last line starts with the CRF to use; feed it to transcode.py --crf.
set -euo pipefail
export PATH="$HOME/.cargo/bin:$PATH"

INPUT="${1:?usage: crf_search.sh <input> [extra ab-av1 args...]}"; shift || true

PRESET="${PRESET:-6}"
MIN_VMAF="${MIN_VMAF:-95}"
MAX_PCT="${MAX_PCT:-90}"
SVT="${SVT:-tune=0:film-grain=0:enable-variance-boost=1:enable-qm=1:qm-min=0:luminance-qp-bias=25:tf-strength=0}"
PIXFMT="${PIXFMT:-yuv420p10le}"

# ab-av1 takes each svt param separately, so split the ffmpeg-style colon list.
SVT_ARGS=()
IFS=':' read -ra parts <<< "$SVT"
for p in "${parts[@]}"; do
  [ -n "$p" ] && SVT_ARGS+=(--svt "$p")
done

set -x
ab-av1 crf-search \
  -i "$INPUT" \
  --encoder libsvtav1 \
  --preset "$PRESET" \
  --pix-format "$PIXFMT" \
  --min-vmaf "$MIN_VMAF" \
  --max-encoded-percent "$MAX_PCT" \
  --min-samples 3 \
  --crf-increment 1 \
  "${SVT_ARGS[@]}" \
  "$@"
