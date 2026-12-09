import type { SimulationReport } from '../types/ir'

export const DEFAULT_PANEL_HEIGHT = 256

/**
 * Height of the inspector dock in pixels.
 *
 * The waveform needs one row per signal; growing the panel by the row height
 * keeps the trace flush with the dock instead of leaving a dead gap, and caps
 * at 480 px so a wide trace scrolls inside instead of eating the canvas.
 */
export function inspectorHeight(
  tab: string,
  simulation: SimulationReport | null,
  rows?: number,
): number {
  if (tab !== 'simulation') return DEFAULT_PANEL_HEIGHT
  const signals = simulation?.status === 'ok' ? simulation.signals.length : 0
  // Expanded buses add rows; the caller publishes how many are on screen.
  const count = rows && rows > signals ? rows : signals
  return count ? Math.min(560, 268 + count * 26) : 236
}
