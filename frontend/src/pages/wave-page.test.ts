import { afterEach, describe, expect, it, vi } from 'vitest'
import { readStashedWave, stashWave, WAVE_KEY } from './WavePage'
import type { SimulationReport } from '../types/ir'

const report: SimulationReport = {
  tool: 'icarus',
  version: '13.0',
  available: true,
  status: 'ok',
  sandboxed: false,
  module: 'counter',
  period_ns: 10,
  reset_cycles: 2,
  cycles: 8,
  seed: 1,
  stimulus: 'automatic',
  simulated_ns: 120,
  sample_times_ns: [0, 10, 20],
  signals: [],
  diagnostics: [],
}

function fakeStorage(quotaBytes = Infinity) {
  const map = new Map<string, string>()
  return {
    getItem: (key: string) => map.get(key) ?? null,
    setItem: (key: string, value: string) => {
      if (value.length > quotaBytes) throw new Error('QuotaExceededError')
      map.set(key, value)
    },
  }
}

afterEach(() => {
  vi.unstubAllGlobals()
})

describe('wave handoff between tabs', () => {
  it('hands the report to the dedicated page and reads it back', () => {
    vi.stubGlobal('localStorage', fakeStorage())
    expect(stashWave(report)).toBe(true)
    expect(readStashedWave()?.module).toBe('counter')
    expect(readStashedWave()?.sample_times_ns).toEqual([0, 10, 20])
  })

  it('reports failure instead of claiming a tab was opened when storage is full', () => {
    vi.stubGlobal('localStorage', fakeStorage(10))
    expect(stashWave(report)).toBe(false)
    expect(readStashedWave()).toBeNull()
  })

  it('returns null for corrupt payloads', () => {
    const storage = fakeStorage()
    storage.setItem(WAVE_KEY, '{not json')
    vi.stubGlobal('localStorage', storage)
    expect(readStashedWave()).toBeNull()
  })
})
