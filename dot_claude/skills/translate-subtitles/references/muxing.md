# Muxing subtitles back

## Use mkvmerge, never ffmpeg, for subtitles into MKV

ffmpeg writes WebVTT into MKV with codec ID `WebVTT` instead of
`D_WEBVTT/SUBTITLES`. mpv-based players then display **only the first
cue**. This is silent — the file looks fine until you play it.

Convert to SRT and mux with mkvmerge, or keep ASS as ASS (mkvmerge handles it
natively, including font attachments).

## Track layout

A good default for a translated release:

| order | track | flags |
|---|---|---|
| 1 | original source-language subs | keep, `--default-track-flag no` |
| 2 | translation, clean (non-SDH) | `--default-track-flag yes` |
| 3 | translation, full SDH | `--default-track-flag no` |

The clean track is what most viewers want by default; the SDH track keeps sound
cues, speaker labels and censored-swear bleeps.

If you generate a clean track by filtering the SDH one, **use an explicit keep
list**, not a pattern. A rule like "all-caps bracket = a censored swear, keep it"
drags ordinary loud sound effects (`[CRASH!]`, `[HONK!!]`) into the non-SDH
track. Keep the token list next to the filter and in the glossary.

## Invocation

The source subtitle track id varies per file — read it, never hardcode:

```bash
EN=$(mkvmerge -J "$f" | python3 -c \
  "import json,sys;print([t['id'] for t in json.load(sys.stdin)['tracks'] \
   if t['type']=='subtitles'][0])")

mkvmerge -o "tmp.mkv" \
  --subtitle-tracks "$EN" --default-track-flag "${EN}:no" "$f" \
  --language 0:cze --track-name 0:"Czech"       --default-track-flag 0:yes clean.srt \
  --language 0:cze --track-name 0:"Czech (SDH)" --default-track-flag 0:no  full.srt
```

- `--subtitle-tracks` keeps only the listed subtitle tracks from the source;
  video, audio, chapters and attachments pass through untouched.
- mkvmerge cannot write to its own input — write a temp file, **verify it**, then
  replace.
- Some files carry a second video track (cover art, `V_MJPEG`). Check the video
  track count survives.

## Verify before replacing

```bash
mkvmerge -J tmp.mkv | python3 -c "
import json,sys
t=json.load(sys.stdin)['tracks']
print([(x['properties'].get('language'),x['properties'].get('track_name'),
        x['properties'].get('default_track')) for x in t if x['type']=='subtitles'])
print('video',sum(1 for x in t if x['type']=='video'),
      'audio',sum(1 for x in t if x['type']=='audio'))"
```

Only `mv -f tmp.mkv "$f"` once that matches expectations.

## Language codes

MKV wants ISO 639-2/B: Czech `cze`, German `ger`, Japanese `jpn`. The /T forms
(`ces`, `deu`) are also seen. Match whatever the file already uses rather than mixing.

## Confirm it renders

File-level checks do not prove the viewer sees the right thing. Render a frame
through the same libass path the player uses:

```bash
ffmpeg -copyts -ss 00:15:57 -i in.mkv -vf "subtitles=in.mkv:si=1" -frames:v 1 out.png
```

`si=` is the **subtitle stream index** (0-based among subtitle streams). A
filename containing `:` breaks the filter parser — symlink to a plain name first.
