import { describe, expect, it } from 'vitest'
import type { WaveSignal } from '../types/ir'
import {
  formatValue,
  initialCursor,
  neighbourSample,
  snapToSample,
  tickStep,
  traceEnd,
  valueAt,
} from './wave'

function bus(): WaveSignal {
  return {
    name: 'y',
    width: 8,
    direction: 'output',
    role: 'output',
    changes: [
      { t: 0, bits: '00000000', hex: '00' },
      { t: 30, bits: '10101010', hex: 'aa' },
      { t: 40, bits: '1z0x0001', hex: null },
    ],
  }
}

describe('wave helpers', () => {
  it('returns the last change at or before a time', () => {
    const signal = bus()
    expect(valueAt(signal, 0)?.hex).toBe('00')
    expect(valueAt(signal, 29)?.hex).toBe('00')
    expect(valueAt(signal, 30)?.hex).toBe('aa')
    expect(valueAt(signal, 99)?.bits).toBe('1z0x0001')
  })

  it('returns null before the first change', () => {
    const signal = { ...bus(), changes: [{ t: 10, bits: '1', hex: null }] }
    expect(valueAt(signal, 5)).toBeNull()
  })

  it('prints hex for buses and raw bits for unknowns', () => {
    const signal = bus()
    expect(formatValue(valueAt(signal, 30), 8)).toBe('0xaa')
    expect(formatValue(valueAt(signal, 40), 8)).toBe('1z0x0001')
    expect(formatValue(null, 8)).toBe('—')
  })

  it('keeps single-bit values as 0/1', () => {
    expect(formatValue({ t: 0, bits: '1', hex: null }, 1)).toBe('1')
  })

  it('finds the end of the trace from samples and changes', () => {
    const signal = bus()
    expect(traceEnd([5, 15, 25], [signal])).toBe(40)
    expect(traceEnd([5, 100], [signal])).toBe(100)
    expect(traceEnd([], [])).toBe(1)
  })

  it('opens the cursor on the first data edge, past the reset', () => {
    const report = {
      reset_cycles: 2,
      sample_times_ns: [5, 15, 25, 35, 45],
    } as unknown as Parameters<typeof initialCursor>[0]
    expect(initialCursor(report)).toBe(35)
  })

  it('never parks the cursor past the last sample', () => {
    const report = {
      reset_cycles: 2,
      sample_times_ns: [5, 15],
    } as unknown as Parameters<typeof initialCursor>[0]
    expect(initialCursor(report)).toBe(15)
    expect(initialCursor({ sample_times_ns: [] } as never)).toBeNull()
  })

  it('picks a tick step that keeps labels apart', () => {
    expect(tickStep(270, 4, 64)).toBe(20)
    expect(tickStep(1000, 1, 64)).toBe(100)
    expect(tickStep(10, 100, 64)).toBe(1)
  })

  it('snaps to a sample only when it is close enough', () => {
    expect(snapToSample(34, [5, 15, 25, 35], 2)).toBe(35)
    expect(snapToSample(34, [5, 15, 25, 35], 0.5)).toBe(34)
  })

  it('walks to the neighbouring sample edge', () => {
    expect(neighbourSample(25, [5, 15, 25, 35], 1)).toBe(35)
    expect(neighbourSample(25, [5, 15, 25, 35], -1)).toBe(15)
    expect(neighbourSample(35, [5, 15, 25, 35], 1)).toBe(35)
    expect(neighbourSample(5, [5, 15], -1)).toBe(5)
    expect(neighbourSample(5, [], 1)).toBeNull()
  })
})
