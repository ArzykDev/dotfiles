# Baseline encode parameters & tuning

The job: **minimize file size without a visible quality drop**, while keeping
audio tracks, subtitles, fonts, chapters and track metadata intact. This file
holds the defaults the skill starts from and how to adapt them to the specific
media in front of you. Never batch-apply blindly — sample first, verify, then
scale out.

## Table of contents
- [Video: SVT-AV1 (default)](#video-svt-av1-default)
- [Video: x265 (HEVC fallback)](#video-x265-hevc-fallback)
- [Choosing the CRF (VMAF-targeted)](#choosing-the-crf-vmaf-targeted)
- [Audio policy](#audio-policy)
- [Subtitles, fonts, chapters, metadata](#subtitles-fonts-chapters-metadata)
- [Per-content-type tuning](#per-content-type-tuning)
- [HDR](#hdr)
- [When NOT to re-encode](#when-not-to-re-encode)

## Video: SVT-AV1 (default)
SVT-AV1 v3.x is the default video encoder: best compression for animation and
clean sources. See `compatibility.md` for where it plays.

ffmpeg (via `transcode.py`):
```
-c:v libsvtav1 -preset 6 -crf <found> -g 240 -pix_fmt yuv420p10le \
-svtav1-params tune=0:film-grain=0:enable-variance-boost=1:enable-qm=1:qm-min=0:luminance-qp-bias=25:tf-strength=0
```
Rationale:
- `tune=0` → SVT's **visual-quality** tune (shown as "VQ"); preserves line art
  and flat colour better than the PSNR-oriented default.
- `film-grain=0` → anime and clean digital sources have no real grain; grain
  synthesis would invent texture and can smear fine lines. Turn it **on**
  (`film-grain=8..15`) only for grainy live-action (see below).
- `enable-variance-boost=1` → allocates more bits to low-variance (flat) regions
  — anime faces, skies, gradients. **This is the key fix** for the classic
  artifact where a small changing area (a talking mouth) on an otherwise static
  frame gets starved of bits and shows mosquito noise / ringing around the line
  art. Default on for animation.
- `enable-qm=1:qm-min=0` → quantization matrices; cleaner gradients and flat
  fields, complements variance-boost.
- `luminance-qp-bias=25` → frame-level QP offset that gives **darker frames more
  bits**. SVT-AV1's rate control chronically *starves* dark scenes (low variance
  reads as "cheap"), producing blocky/banded fades and dim scenes. 25 is a
  moderate value; raise toward 40–50 for very dark shows. See "Fades & dark
  scenes" below. Default **on** here (quality-first).
- `tf-strength=0` → minimizes **alt-ref temporal filtering**, whose frame-blend
  leaves a ghost of the previous scene across fades to/from black. Anime is
  clean (no noise for TF to remove) so we lose ~nothing by turning it down.
  Live-action grain is the exception — keep TF up there (see per-content tuning).
- `-pix_fmt yuv420p10le` → keep 10-bit. 10-bit AV1 costs almost nothing and
  greatly reduces banding in gradients/skies/dark scenes, even from 8-bit
  sources. SVT-AV1 only supports 420p/420p10le.
- `-g 240` → ~10 s keyframe interval at 24 fps: good compression while keeping
  seeking responsive. `ab-av1` and the final encode both use scene-cut
  keyframes on top of this.

### tune=0 and edge ringing (documented gotcha)
`tune=0` (VQ) sharpens, but its psychovisual optimizer **can produce ringing /
mosquito noise around strong edges in flat-colour animation** — e.g. the line
art of a talking mouth on a flat face.
Documented mitigations, in order (SVT-AV1 guides):
1. Keep `tune=0` but **lower CRF by 2–4**.
2. Ensure **`film-grain=0`** (synthetic grain on animation looks wrong anyway).
3. Keep **variance-boost + QM on** (feeds bits to the flat region around the edge).
4. If it still persists, try **`tune=2`** (SSIM) — less aggressive on edges, and
   what the SVT-AV1-PSY forks default to; or **`variance-boost-strength=1`**,
   which the official Variance-Boost appendix calls best for "simple, untextured,
   or smooth animation" (we use the default strength 2, fine for detailed anime).

### Fades & dark scenes (residual "ghost of the previous frame")
Symptom: on a **fade to/from black** or in a **dark scene**, you see faint blocky
residue or a ghost of the *previous* frame. This is **not** a CRF-level
problem and cranking CRF is the wrong first move — it spends bits on the bright
scenes that already look fine. Two distinct, documented
SVT-AV1 mechanisms are at play, each with its own knob:

1. **Alt-ref temporal-filtering ghosting.** SVT builds hidden "alt-ref" reference
   frames by motion-blending neighbouring frames. Across a fade (a big
   illumination change) that blend smears the previous scene through, as blocking
   or a ghost. Known issue (SVT-AV1 tracker #1746 *"glitchy blocking when fading
   from black"*; TF blocking on fades is flagged in every encoding guide).
   - Fix: **`tf-strength=0`** (the 3.1.2 default of 1 still ghosts). 0 keeps
     `enable-tf=1` (its efficiency on noisy frames) but with minimal blend.
   - If it still shows on a hard fade, **`enable-tf=0`** (fully off): a touch
     larger, a touch more detail, zero alt-ref artifact.
2. **Dark-scene bit starvation.** SVT's rate control under-allocates bits to dark
   frames (low variance → deemed cheap), so fades/dim scenes go blocky and banded.
   - Fix: **`luminance-qp-bias=25`** (default is 0/off) — a frame-level QP boost
     proportional to how dark the frame is. It gives dark frames more bits; the
     official docs note you can raise CRF alongside it to hold size, but for a
     quality-first archive just add it. Push to 40–50 for very dark shows.
     Caveat: it's *frame*-level, so it doesn't help a mostly-bright frame with a
     small dark patch (variance-boost covers that case).

Both work in SVT-AV1 3.1.2 and are in the default recipe above. **CRF is the
backstop, not the primary lever**: try these two first; a small drop (e.g. 26→24)
only if a fade still isn't clean after them. SVT-AV1 4.0 adds psy-rd (`ac-bias`),
which 3.1.2 rejects.

### The VMAF blind spot (important)
VMAF averages per-frame scores and **under-weights small-region and temporal
artifacts** — exactly the mouth-noise-on-a-static-face case in limited
animation. A CRF that hits mean VMAF 93 can still show visible noise there,
because the bad region is small and only on a few frames. Mitigations, in order:
1. **Target VMAF ≥ 95**, not 93. This alone pulls the CRF down enough to help a lot.
2. Keep **variance-boost + QM on** (defaults above) — they directly attack this
   artifact by feeding bits to the flat facial region.
3. For a genuinely motion-aware target, use ab-av1's **`--min-xpsnr`** instead
   of VMAF; XPSNR tracks temporal/detail degradation better.
4. When in doubt, **eyeball a talking / limited-animation scene** — crop the
   face region and zoom (nearest-neighbour) to see ringing that metrics miss.
Measured on 1080p anime: at preset 6, CRF 30 (VMAF~93) showed the artifact;
CRF 26 + variance-boost + QM cleaned it up for only ~16% more size.

## Video: x265 (HEVC fallback)
Use when the target device can't handle AV1 (e.g. an older TV that would force
a server-side transcode). `crf_search.sh` is for SVT-AV1 only, so call ab-av1
directly:
```
ab-av1 crf-search -i IN --encoder libx265 --preset slow --min-vmaf 95 \
  --pix-format yuv420p10le --enc profile=main10 --crf-increment 0.5
```
`transcode.py` doesn't do x265 either, so run ffmpeg directly for the video, then
mux with mkvmerge as `transcode.py` does:
```
-c:v libx265 -preset slow -crf <found> -pix_fmt yuv420p10le \
-x265-params "profile=main10:aq-mode=3:psy-rd=2.0:psy-rdoq=1.0:no-sao=1:bframes=8"
```
x265 CRF is a different scale from AV1 (x265 ~19–23 for anime at this quality).
Always re-search; don't reuse an AV1 CRF number.

## Choosing the CRF (VMAF-targeted)
1. Pick the most complex file in the set (busy motion, fine detail, dark scenes
   — often the finale, or just the largest file as a proxy).
2. `scripts/crf_search.sh <file>`
3. Take the CRF from the last line. That CRF, at that preset+params, is what the
   whole set uses (consistent look, predictable size).
4. Optional per-episode optimum instead of one CRF: `ab-av1 auto-encode`
   searches and encodes each file at its own CRF — smaller total, more time.

The search only encodes a few 20 s samples, so it's cheap relative to a full
encode. Keep search preset == final preset; the ideal CRF drifts with preset.

## Audio policy
Handled automatically by `transcode.py` from ffprobe:
- **Lossless → Opus.** flac / alac / truehd / mlp / pcm* get re-encoded to Opus,
  which is transparent well below their size. Bitrate by channel count: stereo
  **160 kbps** (default, configurable), 5.1 **256 kbps**, 7.1 **384 kbps**
  (with `-mapping_family 1`). Opus at these rates is indistinguishable from the
  lossless source for normal listening.
- **Lossy → copy.** aac / ac3 / eac3 / opus / mp3 / dts are copied untouched —
  re-encoding lossy→lossy only loses quality and saves little.
- **DTS** is copied because DTS-HD MA detection is unreliable. Add `dts` to
  `--transcode-codecs` only when you're sure a track is lossless.
- **TrueHD** becomes Opus, which drops Atmos. To keep it, pass `--transcode-codecs`
  without `truehd` and `mlp`.
- Per-track language, title, and default/forced flags are preserved.
- If the user wants a true lossless master kept, pass `--transcode-codecs ""`
  to copy all audio.

## Subtitles, fonts, chapters, metadata
These are the parts that most often break in naive re-encodes, so the pipeline
is deliberate:
- The final MKV is muxed by **mkvmerge**, never ffmpeg. ffmpeg can write a bad
  WebVTT codec ID that makes mpv-based players show only
  the first subtitle cue. mkvmerge keeps `S_TEXT/ASS` correct.
- ASS subtitles are **copied verbatim** — no conversion, so styling/positioning/
  karaoke survive exactly.
- **All font attachments are copied.** ASS renders wrong without its fonts, so
  this is mandatory. `qa.py tracks` checks the attachment count matches.
- Chapters and the container title are carried from the source.
- `qa.py tracks` diffs the full track inventory (langs, titles, default/forced,
  font count, chapters, title) and flags any drift.

## Per-content-type tuning
- **Anime / 2D animation / clean digital**: the defaults above. Consider the
  variance-boost / qm knobs. film-grain stays 0.
- **Live-action with real grain (film)**: turn grain synthesis on
  (`film-grain=10..15`, and consider `film-grain-denoise=0`), or you'll either
  bloat the file preserving grain or smear it away. Grain synth lets you encode
  a denoised signal cheaply and re-add grain on playback. **Drop the anime
  `tf-strength=0`** here — temporal filtering genuinely helps noisy/grainy
  sources; leave it at the default (or `tf-strength=1`), since 0 forfeits its
  denoising benefit. `luminance-qp-bias` still helps dark scenes regardless.
- **Sharp/noisy modern live-action (no film grain)**: defaults, maybe
  `tune=0` still; test grain=0 vs a small value.
- **Low-motion talky content**: can push CRF higher (smaller) at the same VMAF.
- Always let the VMAF search set the actual CRF; these notes only change the
  *params*, and the search then finds the right CRF for those params.

## HDR
If `analyze.py` flags HDR (color_transfer `smpte2084`=HDR10 or `arib-std-b67`
=HLG), do **not** use the plain baseline — you must carry the mastering/color
metadata or the result looks washed out. At minimum preserve:
```
-color_primaries bt2020 -color_trc smpte2084 -colorspace bt2020nc
```
and pass HDR10 mastering-display / content-light metadata through
(`-svtav1-params ...:mastering-display=...:content-light=...` or via the
source's side data). Dolby Vision / HDR10+ dynamic metadata needs
`dovi_tool` / `hdr10plus_tool` ; tell the user.

## When NOT to re-encode
- The source is already efficiently encoded near your quality target (e.g. a
  web release at a sane bitrate) — re-encoding just adds a generation of loss
  for little size gain. Check the source bitrate first; big BD encodes
  (around 9 Mb/s at 1080p) have lots of headroom, streaming rips
  often don't.
- The user needs guaranteed device compatibility that only the source codec
  provides.
- The file is tiny already. Spend effort where the bytes are.

## Sources
Checked in July 2026 for SVT-AV1 3.1.2 against its docs (Parameters,
Appendix-Variance-Boost, Appendix-Alt-Refs), SVT-AV1 issue #1746 and the JET anime
guide. Check again when the encoder's version changes.
