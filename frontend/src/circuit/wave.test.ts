import { describe, expect, it } from 'vitest'
import type { WaveSignal } from '../types/ir'
import {
  bitChanges,
  csvTable,
  expandRows,
  filterRows,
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

  it('derives per-bit traces from the bus changes MSB-first', () => {
    // 1010_1010 -> bit 7 = 1, bit 0 = 0
    const bits7 = bitChanges(bus(), 7)
    // 0000_0000 -> 1010_1010 -> 1z0x0001, with repeats collapsed
    expect(bits7.map((c) => c.bits)).toEqual(['0', '1'])
    const bits0 = bitChanges(bus(), 0)
    expect(bits0.map((c) => c.bits)).toEqual(['0', '1'])
    // 1z0x0001 -> bit 6 is z, bit 4 is x
    expect(bitChanges(bus(), 6).slice(-1)[0]?.bits).toBe('z')
    expect(bitChanges(bus(), 4).slice(-1)[0]?.bits).toBe('x')
  })

  it('collapses repeated bit values into one change', () => {
    const signal: WaveSignal = {
      ...bus(),
      changes: [
        { t: 0, bits: '0000', hex: '0' },
        { t: 10, bits: '0001', hex: '1' },
        { t: 20, bits: '0011', hex: '3' },
      ],
    }
    expect(bitChanges(signal, 0).map((c) => [c.t, c.bits])).toEqual([
      [0, '0'],
      [10, '1'],
    ])
  })

  it('expands a bus into one row per bit, MSB first, only when asked', () => {
    const signals = [bus()]
    expect(expandRows(signals, new Set()).map((r) => r.label)).toEqual(['y'])
    const open = expandRows(signals, new Set(['y']))
    expect(open.map((r) => r.label)).toEqual([
      'y',
      'y[7]',
      'y[6]',
      'y[5]',
      'y[4]',
      'y[3]',
      'y[2]',
      'y[1]',
      'y[0]',
    ])
    expect(open[1].bit).toBe(7)
    expect(open[1].width).toBe(1)
    // a 1-bit signal never expands
    const single: WaveSignal = { ...bus(), name: 'sel', width: 1 }
    expect(expandRows([single], new Set(['sel'])).map((r) => r.label)).toEqual(['sel'])
  })

  it('filters rows by signal name, bit label or role', () => {
    const clock: WaveSignal = {
      name: 'clk',
      width: 1,
      direction: 'input',
      role: 'clock',
      changes: [{ t: 0, bits: '0', hex: null }],
    }
    const rows = expandRows([clock, bus()], new Set(['y']))
    expect(filterRows(rows, '').length).toBe(rows.length)
    expect(filterRows(rows, 'CLK').map((r) => r.label)).toEqual(['clk'])
    expect(filterRows(rows, 'clock').map((r) => r.label)).toEqual(['clk'])
    expect(filterRows(rows, 'y[3]').map((r) => r.label)).toEqual(['y[3]'])
    expect(filterRows(rows, 'nada')).toEqual([])
  })

  it('writes the sampled table as CSV with reset flags', () => {
    const report = {
      reset_cycles: 1,
      sample_times_ns: [5, 35, 45],
      signals: [bus()],
    } as unknown as Parameters<typeof csvTable>[0]
    const lines = csvTable(report).trimEnd().split('\n')
    expect(lines[0]).toBe('t_ns,inicial,y[7:0]')
    expect(lines[1]).toBe('5,1,0x00')
    expect(lines[2]).toBe('35,0,0xaa')
    expect(lines[3]).toBe('45,0,1z0x0001')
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
