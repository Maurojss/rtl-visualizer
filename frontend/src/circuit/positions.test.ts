import { describe, expect, it } from 'vitest'
import {
  applyPositions,
  forgetPositions,
  positionKey,
  rememberPosition,
  type BoardPositions,
} from './positions'

interface FakeNode {
  id: string
  position: { x: number; y: number }
  data?: string
}

const original: FakeNode[] = [
  { id: 'a', position: { x: 0, y: 0 } },
  { id: 'b', position: { x: 200, y: 40 } },
]

describe('positionKey', () => {
  it('separates the RTL layout from the netlist layout of the same name', () => {
    expect(positionKey('rtl', 'top')).not.toBe(positionKey('synthesis', 'top'))
  })
})

describe('applyPositions', () => {
  it('keeps the automatic layout when nothing was saved', () => {
    expect(applyPositions(original, undefined)).toBe(original)
  })

  it('overlays saved nodes and leaves new nodes at their automatic place', () => {
    const nodes = applyPositions(original, { a: { x: 50, y: 70 } })
    expect(nodes[0].position).toEqual({ x: 50, y: 70 })
    expect(nodes[1].position).toEqual({ x: 200, y: 40 })
    expect(original[0].position).toEqual({ x: 0, y: 0 })
  })

  it('ignores saved ids that no longer exist', () => {
    const nodes = applyPositions(original, { gone: { x: 1, y: 2 } })
    expect(nodes.map((n) => n.position)).toEqual(original.map((n) => n.position))
  })
})

describe('rememberPosition', () => {
  it('merges into the module map without mutating the previous one', () => {
    const before = { a: { x: 1, y: 2 } }
    const after = rememberPosition(before, 'b', { x: 3, y: 4 })
    expect(after).toEqual({ a: { x: 1, y: 2 }, b: { x: 3, y: 4 } })
    expect(before).toEqual({ a: { x: 1, y: 2 } })
  })

  it('copies the point so a later mutation cannot leak in', () => {
    const point = { x: 3, y: 4 }
    const after = rememberPosition(undefined, 'a', point)
    point.x = 99
    expect(after.a).toEqual({ x: 3, y: 4 })
  })
})

describe('forgetPositions', () => {
  it('resets only the requested module and keeps the others', () => {
    const board: BoardPositions = {
      'rtl:top': { a: { x: 1, y: 2 } },
      'rtl:alu': { b: { x: 3, y: 4 } },
    }
    const next = forgetPositions(board, 'rtl:top')
    expect(next).toEqual({ 'rtl:alu': { b: { x: 3, y: 4 } } })
    expect(board['rtl:top']).toBeDefined()
  })

  it('returns the same board when there is nothing to reset', () => {
    const board: BoardPositions = {}
    expect(forgetPositions(board, 'rtl:top')).toBe(board)
  })
})
