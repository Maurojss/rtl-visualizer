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
): number {
  if (tab !== 'simulation') return DEFAULT_PANEL_HEIGHT
  const rows = simulation?.status === 'ok' ? simulation.signals.length : 0
  return rows ? Math.min(480, 268 + rows * 26) : 236
}
