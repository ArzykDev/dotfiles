# On-screen text (signs, title cards, screens, headlines)

Text that exists *in the picture* — a shop sign, an episode title, a phone
screen, a newspaper headline. Native speakers can read it, so the source-language
subtitle track usually **omits it entirely**. A viewer of the translation cannot
read it, so it has to be added.

## Rule: the reference track tells you WHEN. The video tells you WHAT.

A full subtitle track in another language is usually the only thing that flags
where on-screen text occurs. Use it as an *index*. Do not translate from it.

It is itself a translation, made for a different dub, and it paraphrases. Examples
with a German reference and a Czech target:

| On screen (actual) | The German reference said | The Czech inherited |
|---|---|---|
| "The lever will **stop the train**" | "the lever **keeps the train running**" | the opposite, in the scene the climax turns on |
| `Backups (Obsolete)` | `(Unbrauchbar)` = unusable | `Nepoužitelné` — wrong word |
| `Yikes!` | `[MIST!]` (a mild swear) | translated as a censored swear; it isn't one |
| `MAPLE CANYON` | `AHORN-KLIPPEN` = maple *cliffs* | the canyon disappeared |
| `B+` (a grade) | `2+` (German school scale) | the card contradicted the spoken line |

Grab the frame instead. It costs seconds:

```
ffmpeg -ss 00:27:58 -i FILE.mkv -frames:v 1 out.png     # then read out.png
```

For text that types out or builds up, take a strip and find the moment it is
complete:
```
for t in 27:57.5 27:58.5 27:59.5 28:00.5; do
  ffmpeg -v error -ss 00:$t -i FILE.mkv -frames:v 1 -vf scale=320:-1 s_$t.png; done
ffmpeg -pattern_type glob -i 's_*.png' -filter_complex tile=4x1 strip.png
```

## Rule: not every bracketed line in a reference track is on-screen text

Fansubbers write their own asides to the viewer in the same brackets they use for
signs, such as *"pause here and go frame by frame"*. Those are not signs.

Test before importing: if the source-language track has an **empty gap** there
and the frame shows **no text**, it is not on-screen text.

## Rule: an added sign must not collide with the dialogue

Appending a sign as a separate cue at the same timestamp makes the renderer stack
them; where the ranges are identical one simply hides the other.

Two correct options:

- **`{\an8}` prefix** (SRT/VTT) — renders the sign top-centre, dialogue stays at
  the bottom. Works in mpv-based players, and no dialogue is touched. In ASS use a signs
  style, or `\an8` / `\pos`.
- **Merge into the dialogue cue** on its own line, the way most dub-matched
  fansubs do. No positioning needed, works in every renderer — but you are then
  editing dialogue cues, and a sign spanning several cues must be repeated in
  each.

Whichever you choose, note that an overlap *report* will still show the overlap
afterwards — `{\an8}` moves the sign, it does not remove the time overlap. Say so
in the glossary or someone will "fix" it again.

## Rule: on-screen text lives in one place

Keep it in a single data structure (a dict keyed by episode, a signs `.ass`
file) — never pasted into the dialogue track. Two reasons: any non-SDH filter
will strip a bracketed line as if it were a sound cue, and regenerating the
dialogue track would silently drop it.

## Style

- CAPS for signs and title cards; sentence case for headlines, handwriting and
  screen prose.
- Localise to the **original**, not to another dub's localisation (the `B+`/`2+`
  case above).
- Keep a proper name untranslated if it is spoken aloud elsewhere, or the sign
  and the dialogue will disagree.
