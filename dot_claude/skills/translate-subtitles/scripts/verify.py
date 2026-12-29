#!/usr/bin/env python3
"""Invariant gate for translated subtitles.  usage: verify.py SOURCE TRANSLATED

Run after every translation/fix batch. Exits non-zero on any violation.
Catches the failure modes that are invisible until playback:
  * a cue added, dropped, merged or split
  * a timestamp edited
  * (ASS) a mangled or reordered override tag - broken \\pos, \\k, \\fad
  * (ASS) a translated vector drawing, which corrupts the path
  * \\N line breaks turned into real newlines
  * CRLF or non-UTF-8 output
It also reports cues still identical to the source, i.e. untranslated leftovers.
"""
import sys, unicodedata
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from subs import load, ass_visible_text, ass_tag_signature, ass_drawings  # noqa: E402

NAMEY = 2   # cues this short are probably names/numbers, not untranslated text


def main(src_path, dst_path):
    errs, warns = [], []

    for p in (src_path, dst_path):
        raw = Path(p).read_bytes()
        try:
            raw.decode('utf-8')
        except UnicodeDecodeError:
            errs.append(f'{p}: not valid UTF-8')
        if b'\r\n' in raw:
            warns.append(f'{p}: contains CRLF line endings')

    src, ksrc, _ = load(src_path)
    dst, kdst, _ = load(dst_path)

    if ksrc != kdst:
        warns.append(f'format differs: source {ksrc}, translation {kdst}')

    if len(src) != len(dst):
        errs.append(f'EVENT COUNT: source {len(src)}, translation {len(dst)} '
                    f'-- a cue was added, dropped, merged or split')
        report(errs, warns, 0, 0)
        return 1

    identical, drift = [], 0
    for a, b in zip(src, dst):
        if a.start != b.start or a.end != b.end:
            drift += 1
            if drift <= 5:
                errs.append(f'TIMESTAMP #{a.idx}: {a.start}-{a.end} -> {b.start}-{b.end}')
        if ksrc == 'ass':
            for f in ('style', 'name', 'kind'):
                if getattr(a, f) != getattr(b, f):
                    errs.append(f'ASS {f.upper()} #{a.idx}: {getattr(a,f)!r} -> {getattr(b,f)!r}')
            ta, tb = ass_tag_signature(a.text), ass_tag_signature(b.text)
            if ta != tb:
                errs.append(f'ASS TAGS #{a.idx}: override blocks changed\n'
                            f'    source: {ta}\n    trans : {tb}')
            if a.text.count(r'\N') != b.text.count(r'\N'):
                errs.append(f'ASS \\N #{a.idx}: {a.text.count(chr(92)+"N")} -> {b.text.count(chr(92)+"N")}')
            if ass_drawings(a.text) != ass_drawings(b.text):
                errs.append(f'ASS DRAWING #{a.idx}: vector path was modified '
                            f'(coordinates are not text)')
        vis_a = ass_visible_text(a.text) if ksrc == 'ass' else a.text
        vis_b = ass_visible_text(b.text) if ksrc == 'ass' else b.text
        if vis_a.strip() and not vis_b.strip():
            errs.append(f'EMPTY #{a.idx}: source had text, translation is blank')
        if vis_a.strip() == vis_b.strip() and len(strip_marks(vis_a)) > NAMEY:
            identical.append((a.idx, vis_a.replace('\n', ' / ')[:60]))

    if drift > 5:
        errs.append(f'... and {drift - 5} further timestamp changes')

    return report(errs, warns, len(identical), len(src), identical)


def strip_marks(s):
    """Length ignoring markers/punctuation, so '♪♪' and '- ...' don't count."""
    return ''.join(c for c in s if unicodedata.category(c)[0] in 'LN')


def report(errs, warns, n_ident, n_total, identical=()):
    for w in warns:
        print(f'WARN  {w}')
    for e in errs:
        print(f'FAIL  {e}')
    if n_total:
        print(f'\n{n_total} events checked')
    if n_ident:
        print(f'{n_ident} still identical to source (possible untranslated leftovers):')
        for i, t in list(identical)[:15]:
            print(f'    #{i}: {t!r}')
        if n_ident > 15:
            print(f'    ... and {n_ident - 15} more')
    print('\nVERIFY: ' + ('FAIL' if errs else 'PASS'))
    return 1 if errs else 0


if __name__ == '__main__':
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    sys.exit(main(sys.argv[1], sys.argv[2]))
