# Grammatical gender and agreement

The largest defect class when translating from English into Czech, Polish,
Slovak, Russian, Ukrainian, Serbian/Croatian, Hebrew, Arabic, Hindi, Spanish,
Portuguese, French, Italian…

English past tense, adjectives and many pronouns are genderless. The target
language forces a choice on nearly every line. Translating cue-by-cue without
knowing **who is speaking** and **who is being addressed** means guessing, and
guesses cluster into wrong runs.

## Method — do this before writing any gendered word

1. Find the cue in the **SPEAKERS** track (see `scripts/probe_tracks.py`).
   - SDH tracks label lines `[Name]:` or `- NAME:`
   - **ASS files have a `Name` field per event** — often filled in fansubs; it is
     the cheapest speaker source available
   - a full track in another language often labels speakers even when the
     source-language track does not
2. Establish **both**:
   - who **speaks** → past-tense endings, self-reference, participles
   - who is **addressed** → 2nd person forms, vocatives, insults, imperatives
3. A cue with no label continues the previous speaker.
4. If nothing settles it: **leave the line alone and say so**. Do not guess.
   Record it as checked-and-ambiguous so the next pass doesn't reopen it.

## Traps

- **Trust a reference track's speaker labels, not its wording.** It may rewrite
  jokes wholesale, which makes its line-to-speaker mapping follow *its* rewrite.
- **Groups.** Mixed-gender groups usually take the masculine plural; all-female
  groups the feminine. Getting "we"/"you" plural wrong is as visible as singular.
- **Agreement can be governed by a different noun.** "so that X turns into a
  slug" agrees with *slug*, not with X. A blanket "this character is feminine"
  rule mis-fires here.
- **Flashbacks and off-screen lines** are where it goes wrong most — the source
  gives no speaker tag and the scene has no visual cue.
- **Non-binary or ungendered characters** need one decision up front: consistent
  feminine, consistent masculine, slash forms, or avoidance (rephrasing so gender never surfaces). Slash
  forms (`rád/a`) read badly in speech-like subtitles. Whatever you pick, apply it
  everywhere, *including when other characters speak about them*.
- **Formality.** Many languages distinguish T/V (tykání/vykání, tu/vous, ty/wy).
  Decide per character-pair in the glossary; drifting mid-scene is a defect.

## What "wrong" looks like

None of these are exotic. They are what happens when the speaker isn't established:

```
a man saying               jsem si dost jistá        -> jistý
a woman addressed          nechal jsi to na mně      -> nechala
a neuter noun              tuhle rozbité okno         -> tohle
wrong case government      proč o mě záleží          -> na mně záleží
double object              ses ho nechtěla starat o něj -> ses o něj nechtěla starat
missing past auxiliary     Já si nemyslel            -> Já jsem si nemyslel
```

The last two are not gender errors at all — they are the collateral of editing
gendered lines without re-reading the whole sentence. Re-read the sentence.
