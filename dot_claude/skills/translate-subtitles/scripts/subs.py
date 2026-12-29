#!/usr/bin/env python3
"""Shared subtitle parsing for the translate-subtitles pipeline.

Handles SRT, WebVTT and ASS/SSA behind one cue interface, so the pipeline's
invariant checks work the same regardless of source format.

The ASS side is deliberately conservative: it reads the [Events] `Format:` line
rather than assuming field positions (field order legitimately varies between
files), and it never touches anything inside {...} override blocks or between
\\p1 ... \\p0 drawing-mode markers.
"""
import re
from pathlib import Path

# ---------------------------------------------------------------- time parsing
def srt_ms(t):
    """'HH:MM:SS,mmm' / 'MM:SS.mmm' -> int ms. VTT may omit the hours field."""
    t = t.strip().replace(',', '.')
    p = t.split(':')
    if len(p) == 2:
        p = ['0'] + p
    return int(round((int(p[0]) * 3600 + int(p[1]) * 60 + float(p[2])) * 1000))


def ass_ms(t):
    """'H:MM:SS.cc' -> int ms. ASS uses CENTIseconds, not milliseconds."""
    h, m, s = t.strip().split(':')
    return int(round((int(h) * 3600 + int(m) * 60 + float(s)) * 1000))


def fmt_ass(ms):
    cs = int(round(ms / 10.0))
    h, cs = divmod(cs, 360000)
    m, cs = divmod(cs, 6000)
    s, cs = divmod(cs, 100)
    return f'{h:d}:{m:02d}:{s:02d}.{cs:02d}'


# ---------------------------------------------------------------- cue model
class Cue:
    __slots__ = ('idx', 'start', 'end', 'text', 'raw', 'style', 'name', 'kind')

    def __init__(self, idx, start, end, text, raw=None, style='', name='', kind='dialogue'):
        self.idx, self.start, self.end = idx, start, end
        self.text, self.raw = text, raw
        self.style, self.name, self.kind = style, name, kind

    def __repr__(self):
        return f'<Cue {self.idx} {self.start}-{self.end} {self.text[:30]!r}>'


def detect(path):
    p = Path(path)
    suf = p.suffix.lower()
    if suf in ('.ass', '.ssa'):
        return 'ass'
    if suf == '.vtt':
        return 'vtt'
    if suf == '.srt':
        return 'srt'
    head = p.read_text(encoding='utf-8', errors='replace')[:400]
    if '[Script Info]' in head or '[Events]' in head:
        return 'ass'
    if head.lstrip().startswith('WEBVTT'):
        return 'vtt'
    return 'srt'


# ---------------------------------------------------------------- SRT / VTT
def parse_srt_vtt(path):
    txt = Path(path).read_text(encoding='utf-8')
    cues, i = [], 0
    for block in re.split(r'\n\s*\n', txt.strip()):
        lines = [l for l in block.split('\n') if l.strip()]
        if not lines:
            continue
        ti = next((n for n, l in enumerate(lines) if '-->' in l), None)
        if ti is None:
            continue
        a, b = [x.strip() for x in lines[ti].split('-->')[:2]]
        b = b.split()[0]  # VTT cue settings live after the end time
        cues.append(Cue(i, srt_ms(a), srt_ms(b), '\n'.join(lines[ti + 1:])))
        i += 1
    return cues


# ---------------------------------------------------------------- ASS / SSA
ASS_OVERRIDE = re.compile(r'\{[^}]*\}')
ASS_DRAW = re.compile(r'\\p[1-9](?![0-9a-zA-Z]).*?(?:\\p0(?![0-9a-zA-Z])|$)', re.S)


def parse_ass(path):
    """Return (cues, meta). meta carries the header so the file can be rebuilt."""
    txt = Path(path).read_text(encoding='utf-8')
    lines = txt.split('\n')
    fmt, cues, i = None, [], 0
    for ln in lines:
        s = ln.strip()
        if s.lower().startswith('format:') and fmt is None and _in_events(lines, ln):
            fmt = [f.strip().lower() for f in s.split(':', 1)[1].split(',')]
        if not (s.startswith('Dialogue:') or s.startswith('Comment:')):
            continue
        if fmt is None:                       # tolerate a missing Format line
            fmt = ['layer', 'start', 'end', 'style', 'name',
                   'marginl', 'marginr', 'marginv', 'effect', 'text']
        kind = 'comment' if s.startswith('Comment:') else 'dialogue'
        body = s.split(':', 1)[1]
        parts = body.split(',', len(fmt) - 1)   # Text is last and may contain commas
        rec = dict(zip(fmt, [p.strip() for p in parts[:-1]] + [parts[-1]]))
        cues.append(Cue(i, ass_ms(rec['start']), ass_ms(rec['end']),
                        rec.get('text', ''), raw=ln,
                        style=rec.get('style', ''), name=rec.get('name', ''),
                        kind=kind))
        i += 1
    return cues, {'format': fmt, 'lines': lines}


def _in_events(lines, target):
    sec = None
    for ln in lines:
        s = ln.strip()
        if s.startswith('[') and s.endswith(']'):
            sec = s.lower()
        if ln is target:
            return sec == '[events]'
    return False


def ass_visible_text(text):
    """The translatable part of an ASS Text field: override blocks and vector
    drawings removed, \\N kept as a marker."""
    t = ASS_DRAW.sub('', text)
    t = ASS_OVERRIDE.sub('', t)
    return t


def ass_drawings(text):
    """Vector-drawing payloads (\\p1 ... \\p0). These are coordinate paths, NOT
    text - translating inside one corrupts the shape. Note \\p must be followed
    by a digit: \\pos is a positioning tag, not a drawing."""
    return ASS_DRAW.findall(text)


def ass_tag_signature(text):
    """Every override block in order. Must be identical before and after
    translation — this is what catches mangled \\pos, \\k and \\fad tags."""
    return ASS_OVERRIDE.findall(text)


def load(path):
    """Format-agnostic loader -> (cues, kind, meta)."""
    k = detect(path)
    if k == 'ass':
        c, m = parse_ass(path)
        return c, 'ass', m
    return parse_srt_vtt(path), k, None


if __name__ == '__main__':
    import sys
    for f in sys.argv[1:]:
        c, k, _ = load(f)
        d = [x for x in c if x.kind == 'dialogue']
        print(f'{f}: {k}, {len(c)} events ({len(d)} dialogue)')
