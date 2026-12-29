# ASS / SSA (anime fansubs, typesetting, karaoke)

ASS is a styled document, not a list of lines. Translating it naively destroys
work a typesetter spent hours on. `scripts/subs.py` parses it safely; this is
what it is protecting you from.

## Structure

```
[Script Info]     ScriptType, PlayResX/Y  (the resolution \pos coordinates assume)
[V4+ Styles]      Format: line, then Style: lines  ([V4 Styles] in legacy SSA)
[Events]          Format: line, then Dialogue: / Comment: lines
```

**Always read the `Format:` line.** Field order legitimately varies between
files; assuming positions is the most common way to corrupt an ASS file.
Typical event fields: `Layer, Start, End, Style, Name, MarginL, MarginR,
MarginV, Effect, Text`.

- `Text` is **last** and may contain commas — split on the first *n-1* commas only.
- `Comment:` events are not rendered. Leave them alone (they are TL notes,
  disabled karaoke, work-in-progress).
- Times are `H:MM:SS.cc` — **centiseconds**, not milliseconds.
- Colours are `&HAABBGGRR` — alpha first, then **B, G, R**. Not web hex.

## Two fields do the pipeline's work for it

- **`Style`** separates dialogue from signs, OP/ED, narration. This is track
  selection *inside* one file: translate the dialogue styles, treat sign styles
  as on-screen text, decide on OP/ED separately.
- **`Name`** is the character speaking. Fansubs often fill it. It is the single
  best answer to the gender problem — see `gender-and-agreement.md`.

## Never touch

| Thing | Why |
|---|---|
| Anything inside `{...}` | override tags: `\pos \move \fad \clip \t \c \fn \fs \frz \b \i \an` |
| `\k \K \kf \ko` durations | karaoke timing is tied to the **audio**, not the text |
| `\p1 ... \p0` contents | vector drawing coordinates. `\pos` is NOT a drawing tag — match `\p` + digit |
| `\N` `\n` `\h` | hard break, soft break, non-breaking space. Must not become real newlines |
| Layer numbers | layered signs (glow behind sharp text) flatten if reordered |
| Line count | one event in, one event out |

`verify.py` checks the override-tag sequence per event, the `\N` count and the
drawing payloads, so a mangled tag fails loudly instead of at playback.

## Karaoke (OP/ED)

`{\k58}Zan{\k42}koku{\k38}na` — each `\k` is the duration of the syllable that
follows, in centiseconds. Only the text between tags may change, and the
syllable *count* is fixed by the melody. Translating a karaoke line so it still
scans is genuinely hard.

Decide up front, with the user:
- leave OP/ED untranslated (common, and what many official releases do),
- translate as a plain non-karaoke line at the top of the screen, or
- do a full singable translation, syllable-matched — treat it like the song rules
  in `glossary-template.md` and expect it to take real effort.

## Signs and typesetting

Sign events carry `\pos`, `\frz`, `\clip`, sometimes `\t` animation, and are
placed against `PlayResX/Y`. Translate the text, keep every tag, and remember the
translated string may be much longer — a sign that fitted a shop window in
English may overflow. Adjust `\fs` (font size) only if the user accepts it, and
say so.

## Encoding

Fansubs are frequently in legacy codepages (CP1250, Shift-JIS). Convert to UTF-8
before translating and keep it UTF-8; a mismatched `Encoding` field in a style
can also force a codepage. If text looks garbled, fix encoding *first* — do not
"translate" mojibake.

## Converting

Going ASS→SRT discards positioning, colour, fonts, fades, rotation and karaoke.
Only do it if the target platform cannot take ASS, and tell the user what is
lost. SRT→ASS cannot invent styling.
