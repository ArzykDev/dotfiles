import type { Row } from '../types'

export type Running = {
  id: string
  command: string
  tails: string[]
  read: { name: string; percent: number } | null
}

export type Track = {
  label: string
  guessMs: number | null
  startedAt: number
  percent: number | null
  // Where the current climb began: a drop (the next file) starts a new one.
  from: { at: number; percent: number } | null
  hasMoved: boolean
}

const UNIT = { s: 1e3, m: 6e4, h: 36e5 }
const AMOUNT = String.raw`(\d+(?:\.\d+)?)\s*(h(?:(?:ou)?rs?)?|m(?:in(?:ute)?s?)?|s(?:ec(?:ond)?s?)?)`
// `(~90s)`, `(~1m30s)`, `(~10 minutes)`; of a range like `(~2-3m)` the upper end.
const GUESS = new RegExp(String.raw`\(?~\s*(?:[\d.]+\s*[-–]\s*)?((?:${AMOUNT}\s*)+)\b\)?`)

export function newTrack(description: string, now: number): Track {
  const guess = GUESS.exec(description)
  const amounts = [...(guess?.[1] ?? '').matchAll(new RegExp(AMOUNT, 'g'))]
  return {
    label: (guess ? description.replace(guess[0], '') : description).trim() || 'Command',
    guessMs: amounts.reduce((ms, [, n, unit]) => ms + Number(n) * UNIT[unit![0] as keyof typeof UNIT], 0) || null,
    startedAt: now,
    percent: null,
    from: null,
    hasMoved: false,
  }
}

function linePercent(line: string): number | null {
  // Step counters win: in `[3/12] pkg 45%` the percentage is only this step's.
  const step = /[[(]\s*(\d+)\s*(?:\/|of)\s*(\d+)\s*[\])]|\b(\d+) of (\d+)\b|^\s*(?:STEP )?(\d+)\/(\d+)[\s:]/.exec(line)
  if (step) {
    const [done, total] = [Number(step[1] ?? step[3] ?? step[5]), Number(step[2] ?? step[4] ?? step[6])]
    if (total > 1 && done <= total) return (100 * done) / total
  }
  const percent = /(?<![\d.,])(\d{1,3}(?:[.,]\d+)?) ?%/.exec(line)
  // curl's meter has no percent sign: `% total, size, % received, size, % sent`.
  const curl = /^\s*(\d{1,3})\s+[\d.]+[kMGTP]?\s+\d{1,3}\s+[\d.]+[kMGTP]?\s+\d{1,3}\s/.exec(line)
  const value = Number((percent ?? curl)?.[1]?.replace(',', '.') ?? NaN)
  return value <= 100 ? value : null
}

export function textPercent(tails: string[]): number | null {
  for (const tail of tails) {
    const lines = tail
      .replace(/\x1b\[[\d;?]*[A-Za-z]/g, '')
      // wget2 redraws with ESC 7/8 and 7z with backspaces, not \r or \n.
      .split(/[\r\n\x08]+|\x1b[78]/)
      .filter(line => line.trim())
    for (const line of lines.reverse()) {
      const percent = linePercent(line)
      if (percent !== null) return percent
    }
  }
  return null
}

export function duration(ms: number): string {
  const s = Math.max(0, Math.round(ms / 1000))
  if (s < 60) return `${s}s`
  if (s < 3600) return `${Math.floor(s / 60)}m${String(s % 60).padStart(2, '0')}s`
  return `${Math.floor(s / 3600)}h${String(Math.floor((s % 3600) / 60)).padStart(2, '0')}m`
}

export function advance(track: Track, run: Running, now: number): Row | null {
  const found = textPercent(run.tails)
  // A finished step's 100% (curl, then xz) stays in the output while the next step reads a file.
  const text = found === 100 && run.read ? null : found
  const percent = text ?? run.read?.percent ?? null
  if (percent !== null) {
    // A number that never changes (`df`, a coverage summary) is not progress.
    if (track.percent !== null && percent !== track.percent) track.hasMoved = true
    if (!track.from || percent < track.percent!) track.from = { at: now, percent }
    track.percent = percent
  }

  const { label, guessMs, from } = track
  if (percent !== null && track.hasMoved) {
    // shortcut: average speed since the climb began, use a moving window if ETAs lag speed changes
    const gained = percent - from!.percent
    const left = gained > 0 ? ((now - from!.at) * (100 - percent)) / gained : null
    return {
      id: run.id,
      label: text === null ? `${label} · ${run.read!.name}` : label,
      value: percent / 100,
      text: `${Math.floor(percent)}%${left === null ? '' : ` · ${duration(left)} left`}`,
    }
  }
  if (guessMs) {
    const elapsed = now - track.startedAt
    return {
      id: run.id,
      label,
      value: Math.min(0.95, elapsed / guessMs),
      text:
        elapsed < guessMs
          ? `~${duration(guessMs - elapsed)} left (Claude's guess)`
          : `${duration(elapsed)}, past Claude's guess of ${duration(guessMs)}`,
    }
  }
  return null
}

const letters = (s: string) => s.replace(/<\s*\/dev\/null/g, '').replace(/[^A-Za-z0-9]/g, '')

// The shell's argv is `… eval '<command, re-quoted>' && pwd -P >| …`, so compare without punctuation.
export const isSameCommand = (argv: string, command: string) =>
  letters(argv).includes(`eval${letters(command)}pwdP`)
