export type Row = { id: string; label: string; value: number; text: string }

declare module 'claude-code' {
  interface PluginState {
    'progress-bar': { rows: Row[] }
  }
}
