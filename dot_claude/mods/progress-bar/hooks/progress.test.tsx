import type { On } from 'claude-code'
import { expect, mock, test } from 'claude-code/testing'

import { advance, duration, isSameCommand, newTrack, textPercent } from './progress'

const run = (tail: string, read: { name: string; percent: number } | null = null) => ({
  id: 'a.output',
  command: '',
  tails: [tail],
  read,
})

test('reads the percentage of common tools', async () => {
  expect(textPercent(['  1,238,099  45%  146.38kB/s    0:00:08\r  2,238,099  61%  1MB/s'])).toBe(61)
  expect(textPercent([' 45 1024M   45  460M    0     0  12.0M      0  0:01:25  0:00:38  0:00:47 12.0M'])).toBe(45)
  expect(textPercent([' 99 40.00M  99 39.98M   0      0  9.98M      0   00:04   00:04          9.98M'])).toBe(99)
  expect(textPercent(['     18.940.040B  45,3%   10,6MB/s    0:00:03'])).toBe(45.3)
  expect(textPercent(['[3/12] foo.rpm 100% | 1 MiB/s'])).toBe(25)
  expect(textPercent(['\x1b[32m[ 12%]\x1b[0m Building C object a.o\n'])).toBe(12)
  expect(textPercent([' 3/10 Test  #3: t3 ......   Passed    0.40 sec'])).toBe(30)
  expect(textPercent(['STEP 2/8: COPY . .'])).toBe(25)
  expect(textPercent(['\x1b7a.iso 28%\x1b8\x1b7a.iso 61%\x1b8'])).toBe(61)
  expect(textPercent(['  0%\b\b\b\b 42% 3 + a.bin'])).toBe(42)
  expect(textPercent(['[ 30%] Building b.o\n' + 'b.c:1: warning: unused\n'.repeat(12)])).toBe(30)
  expect(textPercent(['compiling 2026/12/24, 1100% faster\n'])).toBe(null)
})

test('time left follows the speed, and a drop restarts it', async () => {
  const track = newTrack('Copy films', 0)
  expect(advance(track, run('10%'), 0)).toBe(null)
  expect(advance(track, run('30%'), 20_000)?.text).toBe('30% · 1m10s left')
  expect(advance(track, run('0%'), 30_000)?.text).toBe('0%')
  expect(advance(track, run('50%'), 40_000)?.text).toBe('50% · 10s left')
})

test('a number that never moves is not progress', async () => {
  const track = newTrack('Check disk', 0)
  advance(track, run('/dev/sda 85% /'), 0)
  expect(advance(track, run('/dev/sda 85% /'), 9000)).toBe(null)
})

test('falls back to the file position, then to the guess', async () => {
  const track = newTrack('Copy film (~2m)', 0)
  expect(track.label).toBe('Copy film')
  expect(advance(track, run(''), 30_000)?.text).toBe("~1m30s left (Claude's guess)")
  expect(advance(track, run(''), 150_000)?.text).toBe("2m30s, past Claude's guess of 2m00s")
  advance(track, run('', { name: 'a.mkv', percent: 10 }), 160_000)
  expect(advance(track, run('', { name: 'a.mkv', percent: 20 }), 170_000)?.label).toBe('Copy film · a.mkv')
  const guesses = { '(~10 minutes)': 600, '(~1m30s)': 90, '(~1h 5m)': 3900, '(~2-3m)': 180, '(~0.5h)': 1800, '(~30 seconds)': 30 }
  for (const [text, seconds] of Object.entries(guesses)) {
    expect(newTrack(`Build ${text}`, 0)).toMatchObject({ label: 'Build', guessMs: seconds * 1000 })
  }
  expect(newTrack('Test ~20 modules, ~10ms each (~2m)', 0).guessMs).toBe(120_000)
  for (const text of ['Fetch ~10 MB file', 'Ping ~3 hosts', 'Run ~5 steps']) expect(newTrack(text, 0).guessMs).toBe(null)
  expect(duration(3_900_000)).toBe('1h05m')
})

test('a finished step at 100% gives way to the next step reading a file', async () => {
  const track = newTrack('Fetch and pack', 0)
  advance(track, run('100%', { name: 'a.bin', percent: 10 }), 0)
  expect(advance(track, run('100%', { name: 'a.bin', percent: 20 }), 1000)?.text).toBe('20% · 8s left')
})

test('matches a command through shell quoting, and only that command', async () => {
  const argv = (quoted: string) => `/bin/bash -c source /x/ls.sh && eval '${quoted}' && pwd -P >| /tmp/claude-1-cwd`
  expect(isSameCommand(argv(`echo '"'"'hi there'"'"' > x`), "echo 'hi there' > x")).toBe(true)
  expect(isSameCommand(argv('rsync a b < /dev/null | cat'), 'rsync a b | cat')).toBe(true)
  expect(isSameCommand(argv('rsync a b'), 'ls')).toBe(false)
  expect(isSameCommand(argv('make install'), 'make')).toBe(false)
})

const BAND = {
  plugin: 'progress-bar',
  component: 'AbovePrompt',
  surface: 'terminal',
  props: { hasSurvey: false, isCollapsed: false, isWorking: true, maxRows: 10, bodyColumns: 200, scroll: { offset: 0, bodyRows: 10 }, view: {} },
} as const

// Stands for the engine: answers each probe with `probe()` and collects what the band drew.
function engine(on: On, probe: () => unknown[]) {
  const seen = { drawn: '', probes: 0 }
  on('session.id', () => ({ value: 's' }))
  on('process.run', () => {
    seen.probes += 1
    return {
      value: { exitCode: 0, stdout: JSON.stringify(probe()), stderr: '', isStdoutTruncated: false, isStderrTruncated: false },
    }
  })
  on('ui.render', { component: 'AbovePromptList' }, ($, e) => {
    seen.drawn = JSON.stringify(e.props.rows)
    const { Text } = $.ui.resolve(e)
    return <Text>band</Text>
  })
  return seen
}

const MAKE = "eval 'make' && pwd -P >| /tmp/claude-1-cwd"

test('draws a bar of limited width while Bash runs and clears it after', async ($, on) => {
  const clock = mock.clock(on)
  let percent = 10
  let isRunning = true
  const seen = engine(on, () => (isRunning ? [{ ...run(`${(percent += 10)}%`), command: MAKE }] : []))
  let finish = () => {}
  on('tool.run', () => new Promise(resolve => { finish = () => resolve({ result: {} } as never) }))
  const call = $.tool.call({ tool: 'Bash', command: 'make', description: 'Build it' })
  await clock.settle()
  await clock.advance(1000)
  await clock.advance(1000)

  const ui = await $.ui.mount(BAND as never)
  expect(seen.drawn).toContain('"label":"Build it","value":0.3,"valueText":"30% · 7s left"')
  expect(seen.drawn).toContain('"width":80')

  isRunning = false
  finish()
  await call
  await clock.advance(1000)
  expect(seen.drawn).not.toContain('Progress')
  await ui.unmount()
})

test('a background command keeps its label and guess, and survives a failed probe', async ($, on) => {
  const clock = mock.clock(on)
  let isFailing = false
  const seen = engine(on, () => {
    if (isFailing) throw new Error('probe failed')
    return [{ ...run(''), id: 'bg1.output', command: '' }]
  })
  on('tool.run', () => ({ result: { stdout: '', stderr: '', interrupted: false, backgroundTaskId: 'bg1' } }) as never)
  await $.tool.call({ tool: 'Bash', command: 'make', description: 'Build it (~1m)', run_in_background: true })
  await clock.advance(1000)
  const ui = await $.ui.mount(BAND as never)
  await clock.advance(1000)
  expect(seen.drawn).toContain('"label":"Build it"')

  isFailing = true
  await clock.advance(1000)
  expect(seen.drawn).not.toContain('Progress')
  isFailing = false
  await clock.advance(1000)
  expect(seen.drawn).toContain('"label":"Build it"')
  await ui.unmount()
})

test('a silent dev server is probed every 10 s, not every second', async ($, on) => {
  const clock = mock.clock(on)
  const seen = engine(on, () => [{ ...run('listening'), id: 'srv.output', command: '' }])
  on('tool.run', () => ({ result: { stdout: '', stderr: '', interrupted: false, backgroundTaskId: 'srv' } }) as never)
  await $.tool.call({ tool: 'Bash', command: 'npm run dev', description: 'Serve', run_in_background: true })
  await clock.advance(40_000)
  const before = seen.probes
  await clock.advance(100_000)
  expect(seen.probes - before).toBeLessThan(12)
})
