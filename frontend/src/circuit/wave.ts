import type { SimulationReport, WaveChange, WaveSignal } from '../types/ir'

/** Value of a signal at `t`: the last change at or before that time. */
export function valueAt(signal: WaveSignal, t: number): WaveChange | null {
  let found: WaveChange | null = null
  for (const change of signal.changes) {
    if (change.t > t) break
    found = change
  }
  return found
}

/** Human rendering: bits for 1-bit, hex for buses when no x/z is present. */
export function formatValue(change: WaveChange | null, width: number): string {
  if (!change) return '—'
  if (width === 1) return change.bits
  if (change.hex) return `0x${change.hex}`
  return change.bits
}

export function isUnknown(bits: string): boolean {
  return bits.includes('x') || bits.includes('z')
}

/** Last timestamp that carries information, from changes or samples. */
export function traceEnd(samples: number[], signals: WaveSignal[]): number {
  let end = samples.length ? samples[samples.length - 1] : 0
  for (const signal of signals) {
    const last = signal.changes[signal.changes.length - 1]
    if (last && last.t > end) end = last.t
  }
  return Math.max(end, 1)
}

/** A tick step that keeps labels at least `minPx` pixels apart. */
export function tickStep(endT: number, pixelsPerNs: number, minPx = 64): number {
  const candidates = [1, 2, 5, 10, 20, 25, 50, 100, 200, 250, 500, 1000, 2000, 5000]
  for (const step of candidates) {
    if (step * pixelsPerNs >= minPx) return step
  }
  const magnitude = Math.pow(10, Math.ceil(Math.log10(endT / 5)))
  return magnitude
}

/** Snap a free time to the nearest sample edge when it is close enough. */
export function snapToSample(t: number, samples: number[], tolerance: number): number {
  let best = t
  let bestDistance = tolerance
  for (const sample of samples) {
    const distance = Math.abs(sample - t)
    if (distance < bestDistance) {
      bestDistance = distance
      best = sample
    }
  }
  return best
}

/** Next sample strictly after (direction 1) or before (direction -1) `t`. */
export function neighbourSample(
  t: number,
  samples: number[],
  direction: 1 | -1,
): number | null {
  if (!samples.length) return null
  if (direction === 1) {
    return samples.find((sample) => sample > t + 0.0001) ?? samples[samples.length - 1]
  }
  for (let index = samples.length - 1; index >= 0; index -= 1) {
    if (samples[index] < t - 0.0001) return samples[index]
  }
  return samples[0]
}

/**
 * Where the cursor opens: the first data edge, past the reset cycles.
 *
 * Opening on the reset edge shows a schematic full of zeros, which looks like
 * a broken simulation; opening one edge later shows the stimulus already
 * applied. Never past the last sample.
 */
export function initialCursor(report: SimulationReport): number | null {
  const samples = report.sample_times_ns
  if (!samples.length) return null
  const index = Math.min(report.reset_cycles + 1, samples.length - 1)
  return samples[index]
}

export interface LiveValue {
  text: string
  bits: string
  unknown: boolean
}

/**
 * Value of every dumped signal at the cursor, keyed by signal name.
 *
 * Only signals that exist in the trace are included: a net the simulator did
 * not dump stays unlabelled instead of being guessed from the schematic.
 */
export function liveValues(
  report: SimulationReport | null,
  t: number | null,
): Map<string, LiveValue> {
  const values = new Map<string, LiveValue>()
  if (!report || report.status !== 'ok' || t === null) return values
  for (const signal of report.signals) {
    const change = valueAt(signal, t)
    if (!change) continue
    values.set(signal.name, {
      text: formatValue(change, signal.width),
      bits: change.bits,
      unknown: isUnknown(change.bits),
    })
  }
  return values
}

/** One visual row of the waveform: a signal, or one bit of an expanded bus. */
export interface WaveRow {
  key: string
  signal: WaveSignal
  /** null on the bus row itself, otherwise the bit index (0 = LSB). */
  bit: number | null
  label: string
  width: number
  changes: WaveChange[]
}

/**
 * Per-bit trace derived from a bus: the bus changes carry the whole vector, so
 * a bit is the character at `width - 1 - bit` of each change.
 */
export function bitChanges(signal: WaveSignal, bit: number): WaveChange[] {
  const out: WaveChange[] = []
  for (const change of signal.changes) {
    const index = change.bits.length - 1 - bit
    const value =
      index >= 0 && index < change.bits.length ? change.bits[index] : 'x'
    const last = out[out.length - 1]
    if (last && last.bits === value) continue
    out.push({ t: change.t, bits: value, hex: null })
  }
  return out
}

/**
 * Rows to draw. A bus expands MSB-first, matching how the pin is named
 * (`y[7:0]`), and only when its name is in `expanded`.
 */
export function expandRows(
  signals: WaveSignal[],
  expanded: Set<string>,
): WaveRow[] {
  const rows: WaveRow[] = []
  for (const signal of signals) {
    rows.push({
      key: signal.name,
      signal,
      bit: null,
      label: signal.name,
      width: signal.width,
      changes: signal.changes,
    })
    if (signal.width > 1 && expanded.has(signal.name)) {
      for (let bit = signal.width - 1; bit >= 0; bit -= 1) {
        rows.push({
          key: `${signal.name}[${bit}]`,
          signal,
          bit,
          label: `${signal.name}[${bit}]`,
          width: 1,
          changes: bitChanges(signal, bit),
        })
      }
    }
  }
  return rows
}

/**
 * Rows matching a free-text filter. A bit row matches through its parent
 * signal name and through its own `name[bit]` label; role is searchable too
 * because "todos os clocks" is a question the name does not always answer.
 */
export function filterRows(rows: WaveRow[], query: string): WaveRow[] {
  const needle = query.trim().toLowerCase()
  if (!needle) return rows
  return rows.filter(
    (row) =>
      row.label.toLowerCase().includes(needle) ||
      row.signal.name.toLowerCase().includes(needle) ||
      row.signal.role.toLowerCase().includes(needle),
  )
}

/**
 * The sampled table as CSV: one row per clock edge, one column per signal.
 *
 * Values are exactly what the interface shows (`0x22`, `1`, `0`, `x`), plus a
 * `reset` column so the reset cycles stay identifiable outside the UI.
 */
export function csvTable(report: SimulationReport): string {
  const header = [
    't_ns',
    'inicial',
    ...report.signals.map((signal) =>
      signal.width > 1 ? `${signal.name}[${signal.width - 1}:0]` : signal.name,
    ),
  ]
  const lines = [header.join(',')]
  report.sample_times_ns.forEach((time, index) => {
    const cells = report.signals.map((signal) => {
      const change = valueAt(signal, time)
      return change ? formatValue(change, signal.width) : ''
    })
    lines.push(
      [String(time), index < report.reset_cycles ? '1' : '0', ...cells].join(','),
    )
  })
  return `${lines.join('\n')}\n`
}
