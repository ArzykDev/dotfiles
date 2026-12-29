---
name: media-transcode
description: >-
  Quality-first re-encode/compression of video files and folders (anime, TV,
  movies, Blu-ray/BD rips) to shrink file size without a visible quality drop,
  while keeping audio tracks, ASS/SRT subtitles, font attachments, chapters and
  track metadata intact. Uses SVT-AV1 (or x265) with VMAF-targeted CRF search
  via ab-av1, transcodes lossless audio to Opus, and muxes with mkvmerge. Use
  this whenever the user wants to compress, transcode, re-encode, shrink, or
  "do home encodes" of media, reduce the size of a video library, convert a
  folder to AV1/HEVC, or optimize ffmpeg parameters for a show or movie — even
  if they don't name a codec. Especially for anime where ASS subtitles and
  fonts must keep working.
---

# Media transcode (quality-first size reduction)

Shrink video files as much as possible **without a visible quality loss**,
keeping everything else — every audio track, every subtitle, all fonts,
chapters, and track flags — intact. The video is re-encoded (SVT-AV1 10-bit by
default) at a CRF chosen by measuring VMAF, lossless audio becomes Opus, and the
final container is rebuilt with mkvmerge so ASS subtitles and fonts render
correctly in mpv-based players.

Don't hand-write ffmpeg: use the scripts and adapt parameters with
`references/baseline.md`.

## Tools this relies on
`ffmpeg`/`ffprobe` with libsvtav1, libopus and libvmaf (libx265 only for HEVC),
`ab-av1` (VMAF-targeted CRF search), `mkvmerge`. Check with `command -v` first.
The scripts call the tools themselves, so if the tools are in a container, run
every script there. Encode on the CPU: GPU encoding gives worse quality per bit.

Bundled files:
- `scripts/analyze.py` — inventory a folder/file (codecs, tracks, fonts, HDR).
- `scripts/crf_search.sh` — find the smallest CRF meeting a VMAF target.
- `scripts/transcode.py` — encode + mux one file (the core worker).
- `scripts/batch.py` — run transcode.py over a folder tree (mirror subfolders,
  resume, per-file track QA, summary).
- `scripts/qa.py` — verify tracks are intact + measure full-file VMAF.
- `scripts/rename.py` — after encoding, fix codec tags in filenames, recompute
  the CRC32 tag, re-tag the release group, rename the folder.
- `references/baseline.md` — all default parameters and how to tune per content
  type (anime/live-action/grain), audio policy, HDR, when NOT to re-encode.
  **Read this before choosing parameters.**
- `references/compatibility.md` — which codecs play without a server transcode.
  Read when deciding AV1 vs x265.

## Defaults
- **Video:** SVT-AV1, 10-bit (`yuv420p10le`), preset 6, `tune=0:film-grain=0`
  plus variance-boost + QM (flat-region noise) and `luminance-qp-bias=25` +
  `tf-strength=0` (dark-scene starvation & fade ghosting — see `baseline.md`).
- **Quality target:** VMAF 95, the default of `crf_search.sh`. 93 saves space but
  can show noise in flat animation.
- **Lossless audio → Opus** (stereo 160 kbps); lossy audio copied. This drops Atmos
  from TrueHD tracks, so ask first if there is one (see `baseline.md`).
- **Subtitles/fonts/chapters/flags:** copied verbatim, muxed by mkvmerge.
- **AV1 or x265** depends on what the user plays on. Check your memory for their
  devices, otherwise ask. Use AV1 unless one that matters can't play it; see
  `references/compatibility.md`.

## Workflow

Work through these in order. Sample and verify on one file before batching a
whole folder — this is the guardrail against wasting hours on a bad setting.

### 1. Analyze the source
```
python3 scripts/analyze.py "<folder-or-file>"
```
Read off: video codec/bitrate/bit-depth (is there real headroom to shrink?),
which audio tracks are lossless, subtitle formats, **font attachment count**,
chapters, and any HDR flag. If HDR, read the HDR section of `baseline.md` before
going further. If the source is already efficiently encoded near the target,
re-encoding may not be worth it (see "When NOT to re-encode").

### 2. Decide parameters
Start from the defaults above. Consult `references/baseline.md` to adapt
codec (AV1 vs x265), preset (speed/quality/time), grain handling (anime vs film),
and audio bitrate to *this* content. `transcode.py` derives the audio plan
automatically from the source; you choose video codec/CRF/preset.

### 3. Find the CRF (measure, don't guess)
Pick the most visually complex file (busy motion / fine detail / dark scenes —
often the finale or simply the largest file) as the reference:
```
scripts/crf_search.sh "<reference-file>"
```
Take the CRF from the last line. Note the **predicted size** and **predicted
time** there. If the final preset isn't 6, search with the same one (`PRESET=4`).

### 4. Estimate the time and confirm with the user
Time one file (step 5) and scale by total runtime. For a first guess, check your
memory for speeds measured on this machine. Preset 4 takes about twice as long as
6, preset 8 half; 1440p takes twice as long as 1080p, 4K four times. The CRF search
adds a few minutes once, a full VMAF check about an eighth of the video's length.
Confirm the scope, time and output location with the user. `batch.py` resumes, so
a job can be split. Run files one after another: encoding already uses all cores.
On a slow machine, suggest a faster one for long batches. After the job, save the
measured speed to memory, naming the machine.

### 5. Encode one file and QA it
```
python3 scripts/transcode.py encode -i "<src.mkv>" -o "<out-dir>/<src.mkv>" \
    --crf <best> --preset 6
python3 scripts/qa.py all -s "<src.mkv>" -o "<out-dir>/<src.mkv>"
```
`qa.py all` diffs the track inventory (langs, titles, default/forced, font
count, chapters, container title) and measures full-file VMAF. Require:
- Track QA = **ALL INTACT** (any DIFF → fix before batching).
- Full-file VMAF ≈ the target (a couple points of slack is fine; the sampled
  prediction and the full number differ slightly).
- Spot-check playback if possible: subtitles appear and are styled, fonts
  applied, audio in sync. Use an mpv-based player.

### 6. Batch the rest
Once one file passes, run the whole folder with `batch.py`, which mirrors
subfolders (`Extras`/`Specials`), **resumes past files already encoded**
(so the QA'd file from step 5 is reused, not redone), and runs `qa.py tracks`
on each result:
```
python3 scripts/batch.py --input-dir "<src-dir>" --output-dir "<out-dir>" \
    --crf <best> --preset 6
```
Run it in the background for long jobs (it prints a per-file line and a final
size/QA summary). Keep originals until the user confirms. Spot-check full VMAF
on the most complex file afterward with `qa.py vmaf`. It passes the same
`--svt-params`/`--opus-stereo-kbps`/`--transcode-codecs` through to each encode.

### 7. Rename & re-tag (optional but recommended)
Scene/fansub filenames encode the codecs and a trailing `[XXXXXXXX]` CRC32. After
re-encoding, both are stale — the name says HEVC/FLAC and the CRC no longer
matches the file. Fix them with `rename.py`:
```
python3 scripts/rename.py --dir "<out-dir>" \
    --replace "HEVC FLAC AAC=AV1 Opus AAC" --replace "HEVC FLAC=AV1 Opus" \
    --rename-folder --go        # omit --go first for a dry-run
```
- Derive the `--replace` swaps from the actual codec change (video HEVC/x265→AV1,
  lossless FLAC/TrueHD→Opus; leave copied lossy tags like AAC alone).
- The CRC32 is recomputed per file automatically (disable with `--no-crc`).
- **Release group**: re-encoding makes the user the releaser. Check your memory for
  their tag, otherwise ask. `--group "OldGroup=YourTag"` replaces the group everywhere;
  `--group-add "YourTag"` keeps the source group and appends yours (preserves
  provenance). Leaving only the old tag would credit the wrong group.

### 8. Report
Summarize per-file and total: original vs new size, % saved, VMAF, and confirm
all tracks intact. Point out anything that needed a non-default setting.

## Safety rules
- **Never overwrite or delete the source.** Encode to a new path; the user keeps
  originals until they've confirmed the results.
- **Never mux the final MKV with ffmpeg** — always mkvmerge (WebVTT codec-ID bug
  breaks subtitles in mpv-based players). `transcode.py` already does this.
- **Fonts are mandatory** for ASS. If the attachment count drops, subtitles will
  render with wrong fonts — treat a font-count DIFF as a failure.
- Large media files may be real working inputs — don't move/rename/remux
  anything outside the requested encode.
