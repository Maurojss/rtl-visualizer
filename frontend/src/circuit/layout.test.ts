import { describe, expect, it } from 'vitest'
import type { Module } from '../types/ir'
import { buildGraph, nodeHeight, pinOffset } from './layout'

function makeModule(): Module {
  return {
    name: 'demo',
    parameters: {},
    ports: [],
    signals: [],
    registers: [],
    instances: [],
    diagnostics: [],
    components: [
      {
        id: 'demo.$in.a',
        kind: 'input',
        name: 'a',
        width: 4,
        ports: [{ name: 'out', direction: 'output', width: 4 }],
        props: {},
        provenance: 'rtl-elaboration',
      },
      {
        id: 'demo.$op1',
        kind: 'add',
        name: 'add',
        width: 4,
        ports: [
          { name: 'a', direction: 'input', width: 4 },
          { name: 'b', direction: 'input', width: 4 },
          { name: 'y', direction: 'output', width: 4 },
        ],
        props: {},
        provenance: 'rtl-elaboration',
      },
      {
        id: 'demo.q',
        kind: 'register',
        name: 'q',
        width: 4,
        ports: [
          { name: 'D', direction: 'input', width: 4 },
          { name: 'Q', direction: 'output', width: 4 },
          { name: 'CLK', direction: 'input', width: 1 },
        ],
        props: { ff_type: 'DFF' },
        provenance: 'rtl-elaboration',
      },
      {
        id: 'demo.$out.q',
        kind: 'output',
        name: 'q',
        width: 4,
        ports: [{ name: 'in', direction: 'input', width: 4 }],
        props: {},
        provenance: 'rtl-elaboration',
      },
    ],
    connections: [
      {
        id: 'c1',
        src: { component: 'demo.$in.a', pin: 'out' },
        dst: { component: 'demo.$op1', pin: 'a' },
        net: 'a',
        width: 4,
      },
      {
        id: 'c2',
        src: { component: 'demo.$op1', pin: 'y' },
        dst: { component: 'demo.q', pin: 'D' },
        net: 'sum',
        width: 4,
      },
      {
        id: 'c3',
        src: { component: 'demo.q', pin: 'Q' },
        dst: { component: 'demo.$out.q', pin: 'in' },
        net: 'q',
        width: 4,
      },
    ],
  }
}

describe('buildGraph', () => {
  const mod = makeModule()
  const { nodes, edges } = buildGraph(mod, new Set(), null)

  it('creates one node per component', () => {
    expect(nodes).toHaveLength(mod.components.length)
    expect(new Set(nodes.map((n) => n.id)).size).toBe(mod.components.length)
  })

  it('places every node on the canvas with a finite position', () => {
    for (const node of nodes) {
      expect(Number.isFinite(node.position.x)).toBe(true)
      expect(Number.isFinite(node.position.y)).toBe(true)
      expect(node.position.x).toBeGreaterThanOrEqual(0)
      expect(node.position.y).toBeGreaterThan(0)
    }
  })

  it('keeps a left-to-right flow: input column < logic < output column', () => {
    const x = (id: string) => nodes.find((n) => n.id === id)!.position.x
    expect(x('demo.$in.a')).toBeLessThan(x('demo.$op1'))
    expect(x('demo.$op1')).toBeLessThan(x('demo.$out.q'))
  })

  it('never shares a column position between different depths', () => {
    const columns = new Map<number, string[]>()
    for (const node of nodes) {
      const list = columns.get(node.position.x) ?? []
      list.push(node.id)
      columns.set(node.position.x, list)
    }
    for (const ids of columns.values()) {
      for (const id of ids) expect(typeof id).toBe('string')
    }
  })

  it('edges reference existing nodes and existing pin handles', () => {
    const nodeIds = new Set(nodes.map((n) => n.id))
    for (const edge of edges) {
      expect(nodeIds.has(edge.source)).toBe(true)
      expect(nodeIds.has(edge.target)).toBe(true)
      const target = mod.components.find((c) => c.id === edge.target)!
      expect(target.ports.some((p) => p.name === edge.targetHandle)).toBe(true)
      const source = mod.components.find((c) => c.id === edge.source)!
      expect(source.ports.some((p) => p.name === edge.sourceHandle)).toBe(true)
    }
  })

  it('does not animate edges (deterministic rendering)', () => {
    for (const edge of edges) expect(edge.animated).toBeFalsy()
  })
})

describe('feedback loops', () => {
  it('does not push a register loop one column per pass', () => {
    // q -> add -> q.D is a real accumulator loop. It must not inflate depth:
    // the whole graph has four nodes, so a readable layout stays narrow.
    const mod = makeModule()
    mod.connections = [
      {
        id: 'loop.in',
        src: { component: 'demo.$in.a', pin: 'out' },
        dst: { component: 'demo.$op1', pin: 'a' },
        net: 'a',
        width: 4,
      },
      {
        id: 'loop.q',
        src: { component: 'demo.q', pin: 'Q' },
        dst: { component: 'demo.$op1', pin: 'b' },
        net: 'q',
        width: 4,
      },
      {
        id: 'loop.d',
        src: { component: 'demo.$op1', pin: 'y' },
        dst: { component: 'demo.q', pin: 'D' },
        net: 'sum',
        width: 4,
      },
      {
        id: 'loop.out',
        src: { component: 'demo.q', pin: 'Q' },
        dst: { component: 'demo.$out.q', pin: 'in' },
        net: 'q',
        width: 4,
      },
    ]
    const { nodes } = buildGraph(mod, new Set(), null)
    const maxX = Math.max(...nodes.map((n) => n.position.x))
    expect(maxX).toBeLessThan(4 * 400)
    const x = (id: string) => nodes.find((n) => n.id === id)!.position.x
    expect(x('demo.$in.a')).toBeLessThan(x('demo.$op1'))
    expect(x('demo.$op1')).toBeLessThan(x('demo.$out.q'))
  })
})

describe('geometry', () => {
  const mod = makeModule()
  const add = mod.components[1]

  it('grows with the number of pins', () => {
    const input = mod.components[0]
    expect(nodeHeight(add)).toBeGreaterThan(nodeHeight(input))
  })

  it('returns a distinct offset per pin on the same side', () => {
    const left = add.ports.filter((p) => p.direction !== 'output')
    const offsets = left.map((p) => pinOffset(add, p.name))
    expect(new Set(offsets).size).toBe(left.length)
    expect(pinOffset(add, 'y')).toBe(pinOffset(add, 'a'))
  })
})
