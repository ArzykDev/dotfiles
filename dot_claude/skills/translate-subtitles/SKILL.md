---
name: translate-subtitles
description: >-
  Translate subtitles for video into another language, end to end: pick the right
  source tracks, build a glossary, translate with parallel agents, QA it, fix what
  QA finds, and mux back with mkvmerge. Handles SRT, WebVTT and ASS/SSA (anime
  fansubs with styles, signs and karaoke), soft-subbed MKV or loose subtitle
  files. Use whenever the user wants subtitles translated, localized, dubbed into
  text, re-translated, or wants an existing translation reviewed/QA'd — including
  "translate this anime", "make Czech subs for this", "the subs are bad, fix
  them", or backfilling missing on-screen/sign text. Especially for target
  languages with grammatical gender (Czech, Polish, Slovak, Russian, Hebrew,
  Arabic, Spanish…) where the English source is genderless.
---

# Subtitle translation pipeline

## The five hard rules

1. **Timestamps are frozen.** Translate text only. Never edit a line containing
   `-->` (SRT/VTT) or the Start/End fields (ASS). Never add, remove, merge or
   split a cue. Cue count in == cue count out.
2. **On-screen text is transcribed from the video frame, never from another
   translation.** See `references/on-screen-text.md`.
3. **Establish the speaker AND the addressee before writing any gendered word.**
   English is genderless; guessing is the largest defect class. See
   `references/gender-and-agreement.md`.
4. **Verify with `scripts/verify.py` after every batch.** It catches dropped
   cues, edited timestamps, mangled ASS tags and corrupted vector drawings —
   all invisible until playback.
5. **Snapshot before you start** if the files aren't in git:
   `tar czf /var/tmp/<title>-subs.tgz <the subtitle files>`. There is no undo.
   Delete it once the user accepts the result.

## Phase 0 — inventory and track selection

```
python3 scripts/probe_tracks.py FILE.mkv --source-lang eng
```

Needs `mkvmerge`, `mkvextract` and `ffmpeg`, with libass for the check frames. If
they are in a container, run the scripts there.

The script classifies every subtitle track by evidence (cue density, share of
bracket-only sound cues, speaker labels, ASS styles) rather than by track name,
which is unreliable. It reports three picks:

| | |
|---|---|
| **BASE** | full dialogue in the source language — translate from this |
| **SIGNS** | forced/signs track carrying on-screen text, if one exists |
| **SPEAKERS** | the track that attributes lines to characters |

Notes that matter:
- **SDH vs clean.** An SDH track adds `[sound]` cues and often `[Name]:` speaker
  labels. Prefer a clean track as BASE, but keep the SDH one — its speaker
  labels are the cheapest source of gender evidence you will get.
- **ASS files answer this internally.** The `Style` field separates dialogue from
  signs/OP/ED, and the `Name` field often names the speaker outright. Check
  those before hunting for extra tracks.
- **`mkvextract` cannot extract `D_WEBVTT/SUBTITLES`.** The script falls back to
  `ffmpeg -map 0:<id> out.vtt` automatically.
- **No signs track?** A full track in *another language* usually carries the
  on-screen text. Use it to learn **when** text is on screen — never **what** it
  says. Rule 2.

Decide the output track layout now (`references/muxing.md`): usually a clean
non-SDH track as default plus a full SDH track.

## Phase 1 — glossary  ⟨CHECKPOINT⟩

Build `glossary.txt` from `references/glossary-template.md` before translating a
single line. It must cover: character names and **genders**, how to establish
speaker/addressee, terminology, register per character, interjection table,
sound-cue conventions, censored-swearing shape, song policy, quote marks.

Research the source on the web for canonical character genders, existing official
translations and lore names — guessing a gender wrong propagates everywhere.

**Stop and show the user the glossary.** Names, genders, register and key term
choices are cheap to change now and expensive after 24 episodes.

## Phase 2 — translate one episode  ⟨CHECKPOINT⟩

Translate the first episode yourself, not via an agent. It calibrates the
glossary, surfaces terminology the glossary missed, and gives the user a style
sample. Run `verify.py`, then **show the user** a representative chunk.

Update the glossary with whatever the episode taught you.

## Phase 3 — translate the rest (parallel agents)

One agent per file. One file, one owner — never two agents in one file.
Each brief must carry: its single file path, the glossary path, the statement
that **the glossary outranks the agent's own judgement**, the hard rules above,
the edit idiom and self-checks from `references/qa-and-fix.md`, and an explicit
list of what NOT to touch.

## Phase 4 — QA pass (parallel reviewers)

One reviewer per file, reading source and translation cue-by-cue against the
glossary. Dimensions and severity in `references/qa-and-fix.md`. Reviewers
**report, never edit**.

Reviewers calibrate severity differently — normalize before acting on counts,
and rank by defect class rather than by raw per-file totals.

## Phase 5 — fix pass

Feed each reviewer's report back as a work order. Same one-file-one-owner rule.
Hold creative work — songs, rebuilt jokes, rewritten puns — for a separate
specialist pass afterwards, so the mechanical agents don't half-do it.

Record everything settled-as-correct in the glossary's "do not fix" section, with
the reason. Without it the next pass re-raises the same items.

## Phase 6 — verify and mux

```
python3 scripts/verify.py SOURCE TRANSLATED     # every file, must PASS
```
Then mux per `references/muxing.md` — **mkvmerge, never ffmpeg**, write to a temp
file, verify the temp, and only then replace the original.

Then render a real frame to confirm (last section of `references/muxing.md`).

## Gotchas worth knowing before you hit them

| Symptom | Cause |
|---|---|
| Only the first cue shows in mpv-based players | WebVTT muxed by ffmpeg; use SRT + mkvmerge |
| Sign covers or shoves the dialogue | on-screen cue added as a separate overlapping cue; prefix `{\an8}` |
| Karaoke highlight desyncs | `\k` durations are tied to audio, not text; only text between tags may change |
| Sign floats to the wrong corner | a `\pos`/`\move` tag was altered or dropped |
| Garbled diacritics | `sed -i` on multibyte text, or a legacy fansub encoding |
| Sound cue appears in the non-SDH track | bleep/SFX detection is matching on case; use an explicit token list |
| A "sign" nobody can see on screen | it was a subber's aside in the reference track, not on-screen text |

## Files

- `scripts/probe_tracks.py` — classify tracks, recommend BASE/SIGNS/SPEAKERS
- `scripts/verify.py` — the invariant gate; run after every batch
- `scripts/subs.py` — shared SRT/VTT/ASS parser used by both
- `references/on-screen-text.md` — signs, forced text, why the frame is the source
- `references/ass-format.md` — ASS/SSA: tags, styles, karaoke, drawings
- `references/gender-and-agreement.md` — the largest defect class
- `references/glossary-template.md` — what the glossary must contain
- `references/qa-and-fix.md` — QA dimensions, severity, agent briefs, edit idiom
- `references/muxing.md` — track layout, flags, mkvmerge invocation
