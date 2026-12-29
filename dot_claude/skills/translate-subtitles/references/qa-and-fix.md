# QA and fix passes

## QA reviewers report; they never edit

One reviewer per file, reading source and translation cue-by-cue against the
glossary, with the SPEAKERS track open for anything gendered.

### Dimensions

1. **Gender / agreement / case** — see `gender-and-agreement.md`. Expect this to
   be the largest category.
2. **Leftover source language** — cues byte-identical to the source. `verify.py`
   lists these. Names and numbers are legitimate; interjections are not.
3. **Censored swearing** — token consistency *and* sentence shape (glossary §7).
4. **Songs** — syllable counts, rhyme, singability, untranslated lyrics.
5. **Missing or inverted meaning** — dropped clauses, and the dangerous one:
   lines that now say the *opposite*. Litotes ("I didn't hate it"), detached
   negation across a cue break, and tag questions are where this happens.
6. **On-screen text** — present, correctly timed, not colliding, transcribed
   from the frame.
7. **Everything else** — quotes, typos, terminology drift, reading speed, line
   breaks.

### Severity

- **BLOCKER** — broken grammar or reversed meaning; a native speaker stops.
- **MEDIUM** — understandable but unnatural; calques, wrong register.
- **NIT** — polish.

Reviewers calibrate differently. One may rate leftover interjections BLOCKER
while another rates the same class NIT. **Normalize before acting on counts** and
rank work by defect class, not by per-file totals.

### Output format

A table per finding: timestamp · source line · current translation · **proposed
translation** · reason · severity. The proposed line is what makes the report a
work order instead of a complaint.

## Fix agents

One file, one owner. Never two agents in one file. Each brief carries:

- its single file path and its single report path
- the glossary path, and *the glossary outranks the report where they disagree*
- the scope: which severities to apply, which to skip
- **the timestamp format trap** — reports often cite `HH:MM:SS.mmm` while a VTT
  writes `MM:SS.mmm`. Tell agents to locate cues by **text**, not timestamp.
- the edit idiom below
- the explicit do-not-touch list (glossary §12)
- prohibitions: never edit a `-->` line; never add/remove/merge/split a cue;
  never touch other files, scripts, or the container; never write a report file

## The edit idiom

Agents' file-writing tools may be restricted. Prescribe one idiom so every agent
behaves identically. **Forbid `sed -i`** — these files are full of `„`, `♪` and
diacritics, and locale-dependent sed mangles them.

```python
python3 - <<'PY'
import pathlib
p = pathlib.Path('/abs/path/ep6.vtt')
t = p.read_text(encoding='utf-8')
edits = [("exact current text", "replacement"), ...]
for old, new in edits:
    n = t.count(old)
    assert n == 1, f'{n} matches for {old!r}'   # 0 = drifted, 2+ = ambiguous
    t = t.replace(old, new)
p.write_text(t, encoding='utf-8')
PY
```

The assert runs **before** anything is written, so a batch containing one stale
string is a no-op rather than half-applied. If a string is not unique, widen it
until it is — never fall back to a positional or regex edit. If it has zero
matches, the report drifted from the file: report it, do not invent a target.

## Self-check before an agent finishes

```
head -1 FILE                 # WEBVTT header intact (VTT only)
grep -c -- '-->' FILE        # equals the count recorded before editing
python3 scripts/verify.py SOURCE FILE
```

## Hold creative work for a separate pass

Songs, rebuilt puns, jokes that need restructuring, censored-swear rewrites where
the *gag* has to be rebuilt — give these to one specialist pass after the
mechanical agents finish, and tell the mechanical agents to skip those ranges
explicitly. Otherwise they half-do them.

A specialist pass owns cross-file consistency too: a theme song and its reprise
in a later episode can only be aligned by someone holding both.

## Close the loop

Write every settled decision into glossary §12 **with its reason**. A QA round
that doesn't update the glossary guarantees a round three finding the same things.
