import { atom, read, update } from 'claude-code'
import type { EngineInterface, Register, Timer } from 'claude-code'

import type { Row } from '../types'
import { advance, isSameCommand, newTrack } from './progress'
import type { Running, Track } from './progress'

const rows = atom({ plugin: 'progress-bar', key: 'rows' } as const, [])

// `tr`, as a log of \r redraws is a single line to `tail`.
const PROMPT = `When you expect a command to run longer than about 10 seconds, end \`description\` with your estimate of how long, like \`(~90s)\` or \`(~5m)\`: the user watches a progress bar that relies on it when the command prints no percentage. For such commands prefer options that print progress (e.g. \`rsync --info=progress2\`, \`curl\` without \`-s\`), and instead of piping through \`tail\`, which hides progress until the end, send the output to a log file (\`> x.log 2>&1\`) and finish with \`tr '\\r' '\\n' < x.log | tail -n 5\`.`
const MAX_WIDTH = 80

const calls = new Map<string, { command: string; description: string }>()
const tracks = new Map<string, Track>()
// Background calls return before the first tick, so their description waits here by task.
const launched = new Map<string, string>()
let timer: Timer | null = null
let isProbing = false
// Ticks since there was last something to show; a dev server needs no probe every second.
let idle = 0

async function tick($: EngineInterface) {
  if (isProbing || (idle && idle++ % 10)) return
  isProbing = true
  try {
    const probe = `${$.plugin.root}/hooks/probe.py`
    const { exitCode, stdout, stderr } = await $.process.run(['python3', probe, await $.session.id()])
    if (exitCode !== 0) throw new Error(stderr)
    const running: Running[] = JSON.parse(stdout)
    const now = await $.clock.now()
    const drawn: Row[] = []
    for (const run of running) {
      let track = tracks.get(run.id)
      if (!track) {
        const call = [...calls].find(([, c]) => isSameCommand(run.command, c.command))
        if (call) calls.delete(call[0])
        track = newTrack(launched.get(run.id) ?? call?.[1].description ?? 'Background command', now)
        launched.delete(run.id)
        tracks.set(run.id, track)
      }
      const row = advance(track, run, now)
      if (row) drawn.push(row)
    }
    for (const id of tracks.keys()) if (!running.some(run => run.id === id)) tracks.delete(id)
    await update($, rows, () => drawn)
    const isFresh = [...tracks.values()].some(track => now - track.startedAt < 30_000)
    idle = drawn.length || calls.size || isFresh ? 0 : idle || 1
    if (!running.length && !calls.size) stop()
  } catch (error) {
    // Retry only while something runs: without /proc (macOS) every probe fails.
    if (!tracks.size && !calls.size) stop()
    await update($, rows, () => [])
    $.ui.log(`progress-bar: ${error}`, { to: 'debug' })
  } finally {
    isProbing = false
  }
}

function start($: EngineInterface) {
  idle = 0
  timer ??= $.clock.every(1000, () => void tick($))
}

function stop() {
  timer?.cancel()
  timer = null
}

export const register: Register = on => {
  // A reload drops the timer while background commands may still run.
  on('session.start', ($, e, next) => {
    start($)
    return next(e)
  })

  on('tool.describe', { tool: 'Bash' }, async ($, e, next) => {
    const described = await next(e)
    return { ...described, description: `${described.description}\n\n${PROMPT}` }
  })

  // Unlike `tool.call`, this fires only once the call is allowed to run.
  on('tool.run', { tool: 'Bash' }, async ($, e, next) => {
    const description = e.description ?? 'Command'
    calls.set(e.tool_use_id, { command: e.command, description })
    start($)
    try {
      const ran = await next(e)
      const id = 'result' in ran && !ran.isError ? ran.result?.backgroundTaskId : undefined
      if (id && !tracks.has(`${id}.output`)) launched.set(`${id}.output`, description)
      return ran
    } finally {
      calls.delete(e.tool_use_id)
    }
  })

  on('ui.render', { component: 'AbovePrompt' }, async ($, e, next) => {
    const shown = await read($, rows)
    if (e.props.hasSurvey || !shown.length) return next(e)
    const { Box, Progress } = $.ui.resolve(e)
    return (
      <Box flexDirection="column" width={Math.min(e.props.bodyColumns, MAX_WIDTH)}>
        {shown.map(row => (
          <Progress key={row.id} label={row.label} value={row.value} valueText={row.text} />
        ))}
      </Box>
    )
  })
}
