import { describe, expect, it } from 'vitest'
import type { SimulationReport, WaveSignal } from '../types/ir'
import { DEFAULT_PANEL_HEIGHT, inspectorHeight } from './panel'

function report(signals: number): SimulationReport {
  const one = (name: string): WaveSignal => ({
    name,
    width: 1,
    direction: 'input',
    role: 'input',
    changes: [{ t: 0, bits: '0', hex: null }],
  })
  return {
    tool: 'iverilog',
    available: true,
    status: 'ok',
    message: null,
    version: null,
    sandboxed: true,
    module: 'demo',
    clock: null,
    reset: null,
    enable: null,
    period_ns: 10,
    reset_cycles: 2,
    cycles: 8,
    seed: 1,
    stimulus: 'auto',
    simulated_ns: 100,
    sample_times_ns: [5, 15],
    signals: Array.from({ length: signals }, (_, index) => one(`s${index}`)),
    testbench: null,
    diagnostics: [],
  }
}

describe('inspector panel height', () => {
  it('uses the fixed height for every tab but the simulation', () => {
    expect(inspectorHeight('properties', report(4))).toBe(DEFAULT_PANEL_HEIGHT)
    expect(inspectorHeight('simulation', null)).toBe(236)
  })

  it('grows with the number of signals', () => {
    expect(inspectorHeight('simulation', report(4))).toBe(268 + 4 * 26)
    expect(inspectorHeight('simulation', report(8))).toBe(268 + 8 * 26)
  })

  it('caps and lets the trace scroll past the cap', () => {
    expect(inspectorHeight('simulation', report(40))).toBe(560)
    expect(inspectorHeight('simulation', report(40), 64)).toBe(560)
  })

  it('grows when buses are expanded past the signal count', () => {
    expect(inspectorHeight('simulation', report(4), 8)).toBe(268 + 8 * 26)
    // Rows can never shrink the panel below the signal count.
    expect(inspectorHeight('simulation', report(8), 3)).toBe(268 + 8 * 26)
  })

  it('does not grow for a failed simulation', () => {
    expect(inspectorHeight('simulation', { ...report(4), status: 'error' })).toBe(236)
  })
})
