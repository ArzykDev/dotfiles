# The glossary

The glossary is the durable artifact. Translation agents come and go; the
glossary is what stops the same defect being reintroduced. It is the authority —
say so at the top, and say that it outranks any per-file work order.

Copy this skeleton to `glossary.txt` in the working folder.

---

## §1 Method — before any gendered word
How to establish speaker AND addressee for this specific source: which track has
the labels, what to do when it is silent. See `gender-and-agreement.md`.
State explicitly: *if it is not settled, leave the line and report it.*

## §2 Characters
Name · gender · one-line register note. Include:
- names kept vs translated, and the full declension paradigm for translated ones
- the decision for any non-binary/ungendered character, applied everywhere
- real-world names, nicknames, and how they decline (or that they don't)

## §3 Terminology
Source term → fixed target term. Cover invented lore words, place names,
institutions, and anything the audience will hear repeatedly.
**One name per referent** — the spoken line, the on-screen sign and the title
card must agree.

## §4 Tone and register
Per character. Formality (T/V) per character-pair. A note that register must stay
consistent *within a scene* — mixing standard and colloquial endings three lines
apart is a defect, not a style.

## §5 Interjections
A canonical table. This is where "leftover English" hides: `Hmm`, `Ugh`, `Hah`,
`Heh`, `Oh`, `Yeah`, `Guh`, `Aagh`, `Boo`, `Oof`, `Phew`. Decide each once.
Watch for interjections that are *wrong*, not merely untranslated — e.g. mapping
"Phew!" (relief) onto a disgust interjection.

## §6 Sound cues `[ ... ]`
- verb form vs noun form — pick one (`[sighs]` → `[he sighs]`, not `[a sigh]`)
- singular for one actor; plural only when several genuinely act
- lowercase inside brackets
- a voice-manner tag is **not** a speaker label — `[deep voice]:` used as a name
  leaks into the non-SDH track

## §7 Censored swearing
Two parts, and the second is the one that gets skipped:

**Tokens** — a closed, canonical list. Decide whether the beep is localised
(a Czech viewer reads `[BLEEP!]` as an English word) and whether cartoon-noise
bleeps are respelled to target-language orthography. Keep the list in sync with
whatever filter builds the clean track.

**Sentence shape** — the bleep must fill exactly one syntactic slot:
- do not also supply the word it replaces (`can't be [BLEEP!] bothered` + an
  explicit verb = the bleep does nothing)
- put clitics/particles where the target language wants them, not where English
  had them
- never calque English verb+object; many languages need a preposition
- target-language morphology *may* attach to the bleep; English morphology never
  survives (`[HONKS!]` with an English 3rd-person -s)
- a word split by a bleep must leave a deducible half — if the visible half is
  already a complete inoffensive word, nothing is censored
- do not pair a bleep with a real swear; that is two swears where the source has
  one censored one

## §8 Quote marks and punctuation
The target language's quote pair (Czech `„…“`, German `„…“`, French `« … »`),
nesting, and where punctuation sits relative to the closing quote. Mismatched
quotes are the highest-volume mechanical defect and the cheapest to sweep.

## §9 Songs
- syllable count matches the source line, cue by cue — a line 50% over cannot be
  sung
- reproduce end-rhyme wherever the source rhymes
- keep proper names
- one marker glyph throughout (`♪`; avoid `🎵`, which renders as a colour emoji
  box in some libass configs)
- repeated source lines repeat identically in translation
- a theme and its later reprise are the same song — identical wording bar for bar
- decide OP/ED and karaoke policy explicitly (see `ass-format.md`)

## §10 On-screen text
Where it lives (one place, never inside the dialogue track), how it is positioned,
that it is transcribed from the frame, and the CAPS/sentence-case convention.
See `on-screen-text.md`.

## §11 Credits
How the source's own credit lines are handled, consistently across files.

## §12 Settled — do not "fix" these
Every item checked and deliberately kept, **with the reason**. Without this
section each pass re-raises the same items and may "correct" them wrongly.
Include ambiguities that were investigated and left alone, so they read as
decided rather than as oversights.
