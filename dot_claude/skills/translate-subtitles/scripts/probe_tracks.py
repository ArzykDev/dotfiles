#!/usr/bin/env python3
"""Classify the subtitle tracks in a container and recommend which to use.

usage: probe_tracks.py FILE.mkv [--source-lang eng] [--keep-extracts DIR]

Answers the three questions the pipeline needs before anything else:
  BASE      which track to translate from (full dialogue, source language)
  SIGNS     which track carries on-screen/forced text
  SPEAKERS  which track attributes lines to characters (SDH labels, ASS Name
            field, or a foreign full track) - the input that decides grammatical
            gender in Czech/Polish/Hebrew/... where the English is genderless

Classification is evidence-based (cue density, bracket ratio, speaker labels,
ASS styles), not name-based, because track_name is unreliable in the wild.
"""
import json, re, subprocess, sys, tempfile
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from subs import load, ass_visible_text   # noqa: E402

BRACKET_ONLY = re.compile(r'^\s*[\[(][^\])]*[\])]\s*$')
SPEAKER_LAB  = re.compile(r'^\s*-?\s*[\[(]?[A-ZŠČŘŽÝÁÍÉÚŮĎŤŇÖÄÜ][\w .\'-]{1,24}[\])]?\s*:', re.M)
SDH_WORDS    = ('sdh', 'cc', 'hearing', 'hoh', 'hi]', '(hi)', 'closed caption')
SIGN_WORDS   = ('sign', 'forced', 'song', 'typeset', 'caption')


def probe(path):
    j = json.loads(subprocess.run(['mkvmerge', '-J', str(path)],
                                  capture_output=True, text=True, check=True).stdout)
    return [t for t in j['tracks'] if t['type'] == 'subtitles']


def extract(path, tid, codec, outdir):
    ext = {'SubRip/SRT': 'srt', 'SubStationAlpha': 'ass',
           'D_WEBVTT/SUBTITLES': 'vtt', 'WebVTT': 'vtt'}.get(codec)
    if ext is None:
        ext = 'ass' if 'SubStation' in codec else 'srt' if 'SRT' in codec else 'vtt'
    dst = Path(outdir) / f'track{tid}.{ext}'
    r = subprocess.run(['mkvextract', str(path), 'tracks', f'{tid}:{dst}'],
                       capture_output=True, text=True)
    if r.returncode != 0 or not dst.exists():
        # mkvextract cannot extract D_WEBVTT/SUBTITLES; ffmpeg can.
        # Let the output extension select the muxer; forcing -c:s fails on WebVTT.
        subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', str(path),
                        '-map', f'0:{tid}', str(dst)], capture_output=True, check=True)
    return dst


def features(f):
    cues, kind, meta = load(f)
    dlg = [c for c in cues if c.kind == 'dialogue']
    if not dlg:
        return None
    texts = [ass_visible_text(c.text) if kind == 'ass' else c.text for c in dlg]
    joined = '\n'.join(texts)
    styles = {}
    named = 0
    for c in dlg:
        if kind == 'ass':
            styles[c.style] = styles.get(c.style, 0) + 1
            if c.name.strip():
                named += 1
    span = max((c.end for c in dlg), default=0) - min((c.start for c in dlg), default=0)
    return {
        'kind': kind, 'n': len(dlg),
        'bracket_only': sum(bool(BRACKET_ONLY.match(t)) for t in texts) / len(dlg),
        'speaker_lab': len(SPEAKER_LAB.findall(joined)) / len(dlg),
        'named': named / len(dlg) if kind == 'ass' else 0.0,
        'styles': styles,
        'per_min': len(dlg) / (span / 60000) if span else 0,
    }


def classify(tr, ft):
    """-> (label, reasons). Evidence first; track_name only as a tiebreaker."""
    name = (tr['properties'].get('track_name') or '').lower()
    forced = bool(tr['properties'].get('forced_track'))
    why = []
    if forced:
        why.append('forced flag set')
    if any(w in name for w in SIGN_WORDS):
        why.append(f'name says {name!r}')
    if ft is None:
        return 'empty', ['no dialogue events']
    if ft['per_min'] and ft['per_min'] < 2.0 and ft['n'] < 120:
        why.append(f'only {ft["n"]} cues, {ft["per_min"]:.1f}/min')
        return 'signs', why
    if forced or (any(w in name for w in SIGN_WORDS) and ft['n'] < 150):
        return 'signs', why
    if ft['bracket_only'] > 0.05 or any(w in name for w in SDH_WORDS):
        why.append(f'{ft["bracket_only"]:.0%} bracket-only (sound) cues, '
                   f'{ft["speaker_lab"]:.0%} speaker-labelled')
        return 'sdh', why
    why.append(f'{ft["n"]} cues, {ft["per_min"]:.1f}/min, '
               f'{ft["bracket_only"]:.0%} sound cues -> not SDH')
    if ft['speaker_lab'] > 0.10:
        why.append(f'{ft["speaker_lab"]:.0%} speaker-labelled (useful for SPEAKERS)')
    return 'dialogue', why


def main(path, keep=None, srclang=None):
    tracks = probe(path)
    if not tracks:
        print('no subtitle tracks'); return 1
    tmp = keep or tempfile.mkdtemp()
    rows = []
    for t in tracks:
        p = t['properties']
        try:
            f = extract(path, t['id'], t['codec'], tmp)
            ft = features(f)
        except Exception as e:                       # noqa: BLE001
            ft = None
            print(f'  (track {t["id"]}: {e})', file=sys.stderr)
        label, why = classify(t, ft)
        rows.append((t, ft, label, why))

    print(f'{Path(path).name}\n')
    print(f'{"id":>3}  {"lang":5} {"codec":18} {"cues":>5} {"label":9} {"track name"}')
    print('-' * 78)
    for t, ft, label, why in rows:
        p = t['properties']
        print(f'{t["id"]:>3}  {p.get("language","und"):5} {t["codec"][:18]:18} '
              f'{ft["n"] if ft else 0:>5} {label:9} {p.get("track_name","-")}')
        for w in why:
            print(f'{"":32}   - {w}')
        if ft and ft['kind'] == 'ass':
            top = sorted(ft['styles'].items(), key=lambda x: -x[1])[:5]
            print(f'{"":32}   - ASS styles: ' + ', '.join(f'{k}×{v}' for k, v in top))
            if ft['named'] > 0.2:
                print(f'{"":32}   - Name field filled on {ft["named"]:.0%} of events '
                      f'(speaker source!)')

    print('\nRECOMMENDATION')
    langs = {}
    for t, ft, label, why in rows:
        langs.setdefault(t['properties'].get('language', 'und'), []).append((t, ft, label))
    def pick(label):
        c = [t for t, ft, l in rows_of(rows) if l == label]
        if srclang:                      # prefer the source language when told
            c.sort(key=lambda t: t['properties'].get('language') != srclang)
        return c[0] if c else None

    # BASE may be a plain dialogue track or an SDH one; language match wins first,
    # then prefer non-SDH (fewer sound cues to strip later).
    cands = [(t, l) for t, ft, l in rows_of(rows) if l in ('dialogue', 'sdh')]
    cands.sort(key=lambda x: (x[0]['properties'].get('language') != srclang if srclang
                              else False, x[1] == 'sdh'))
    base = cands[0][0] if cands else None
    sdh  = pick('sdh')
    sign = pick('signs')
    if srclang and base is not None and base['properties'].get('language') != srclang:
        print(f'  ! No {srclang} subtitle track in this file; falling back to '
              f'{base["properties"].get("language")}.')
    if base is not None and next((l for t, l in cands if t is base), '') == 'sdh':
        print('  ! BASE is an SDH track - it carries [sound] cues and speaker labels.')
        print('    Good for speaker attribution; strip the sound cues for the clean track.')
    say('BASE    ', base, 'full dialogue in the source language - translate from this')
    say('SIGNS   ', sign or sdh, 'on-screen / forced text' if sign else
        'no forced track; SDH may carry some on-screen text')
    cand = [(t, ft) for t, ft, l in rows_of(rows) if ft]
    cand.sort(key=lambda x: -max(x[1]['named'], x[1]['speaker_lab']))
    spk, spkft = (cand[0] if cand else (None, None))
    if spkft and max(spkft['named'], spkft['speaker_lab']) < 0.10:
        spk = None
    say('SPEAKERS', spk, 'speaker attribution for grammatical gender'
        + (f' ({max(spkft["named"], spkft["speaker_lab"]):.0%} of lines attributed)'
           if spk else ''))
    if spk is None:
        print('      ! No track attributes lines to characters. In a gendered target')
        print('        language you must establish speaker AND addressee some other')
        print('        way - a full track in another language, or the video itself.')
    if not sign:
        print('\n  ! No signs/forced track. On-screen text must be found another way:')
        print('    a full track in ANOTHER language usually carries it. Use it only to')
        print('    locate WHEN text is on screen - transcribe WHAT it says from the')
        print('    video frame, never from that translation. See references/on-screen-text.md')
    return 0


def rows_of(rows):
    for t, ft, label, why in rows:
        yield t, ft, label


def say(slot, t, note):
    if t is None:
        print(f'  {slot}  (none found)   {note}')
    else:
        p = t['properties']
        print(f'  {slot}  track {t["id"]} [{p.get("language","und")}] '
              f'{p.get("track_name") or t["codec"]}   - {note}')


if __name__ == '__main__':
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    keep = srclang = None
    if '--keep-extracts' in sys.argv:
        keep = sys.argv[sys.argv.index('--keep-extracts') + 1]
        Path(keep).mkdir(parents=True, exist_ok=True)
    if '--source-lang' in sys.argv:
        srclang = sys.argv[sys.argv.index('--source-lang') + 1]
    sys.exit(main(sys.argv[1], keep, srclang))
