import type { Edge, Node } from '@xyflow/react'
import type { Component, Module } from '../types/ir'

export const NODE_WIDTH = 184
const COL_GAP = 130
const ROW_GAP = 34
const HEADER = 38
const PIN_ROW = 18

export interface RtlNodeData extends Record<string, unknown> {
  component: Component
  expanded: boolean
  dimmed: boolean
}

export function nodeHeight(component: Component): number {
  const ins = component.ports.filter((p) => p.direction !== 'output').length
  const outs = component.ports.filter((p) => p.direction === 'output').length
  return HEADER + Math.max(ins, outs, 1) * PIN_ROW + 10
}

export function pinOffset(component: Component, pin: string): number {
  const side = component.ports.filter((p) => p.direction !== 'output')
  const ios = component.ports.filter((p) => p.direction === 'output')
  const list = component.ports.find((p) => p.name === pin)
  const arr = list?.direction === 'output' ? ios : side
  const index = Math.max(0, arr.findIndex((p) => p.name === pin))
  return HEADER + PIN_ROW / 2 + index * PIN_ROW
}

/**
 * Longest-path layering over the acyclic part of the graph.
 *
 * A register feeding combinational logic that feeds the register back is a
 * cycle. Relaxing edge by edge would push that loop one column per pass until
 * the cap, making the whole graph unreadably wide (the FSM did exactly that).
 * So back edges found by DFS are dropped for layering, and the rest is
 * topologically sorted; feedback remains visible as an edge, it just no longer
 * decides the column.
 */
function computeDepths(mod: Module): Map<string, number> {
  const ids = new Set(mod.components.map((c) => c.id))
  const edges = mod.connections.filter(
    (c) => ids.has(c.src.component) && ids.has(c.dst.component),
  )
  const color = new Map<string, 0 | 1 | 2>()
  for (const id of ids) color.set(id, 0)
  const forward: Array<[string, string]> = []

  const visit = (node: string) => {
    color.set(node, 1)
    for (const conn of edges) {
      if (conn.src.component !== node) continue
      const next = conn.dst.component
      if (color.get(next) === 1) continue // back edge: feedback, not depth
      if (color.get(next) === 0) visit(next)
      forward.push([node, next])
    }
    color.set(node, 2)
  }

  // Declaration order keeps the result deterministic.
  for (const component of mod.components) {
    if (color.get(component.id) === 0) visit(component.id)
  }

  const depth = new Map<string, number>()
  const indegree = new Map<string, number>()
  for (const id of ids) {
    depth.set(id, 0)
    indegree.set(id, 0)
  }
  for (const [, dst] of forward) indegree.set(dst, (indegree.get(dst) ?? 0) + 1)

  const queue = mod.components
    .filter((c) => (indegree.get(c.id) ?? 0) === 0)
    .map((c) => c.id)
  while (queue.length) {
    const src = queue.shift() as string
    for (const [from, to] of forward) {
      if (from !== src) continue
      depth.set(to, Math.max(depth.get(to) ?? 0, (depth.get(src) ?? 0) + 1))
      const next = (indegree.get(to) ?? 0) - 1
      indegree.set(to, next)
      if (next === 0) queue.push(to)
    }
  }
  return depth
}

export function buildGraph(
  mod: Module,
  expanded: Set<string>,
  selectedId: string | null,
): { nodes: Node<RtlNodeData>[]; edges: Edge[] } {
  const depths = computeDepths(mod)

  // sink nodes (outputs) always go on the far right column
  const nonOutput = mod.components.filter((c) => c.kind !== 'output')
  const maxDepth = Math.max(0, ...nonOutput.map((c) => depths.get(c.id) ?? 0))

  const columns = new Map<number, Component[]>()
  for (const comp of mod.components) {
    const d = comp.kind === 'output' ? maxDepth + 1 : depths.get(comp.id) ?? 0
    const list = columns.get(d) ?? []
    list.push(comp)
    columns.set(d, list)
  }

  const nodes: Node<RtlNodeData>[] = []
  const connectedToSelection = new Set<string>()
  if (selectedId) {
    for (const conn of mod.connections) {
      if (conn.src.component === selectedId) connectedToSelection.add(conn.dst.component)
      if (conn.dst.component === selectedId) connectedToSelection.add(conn.src.component)
    }
  }

  for (const [depth, comps] of [...columns.entries()].sort((a, b) => a[0] - b[0])) {
    const sorted = [...comps].sort((a, b) => {
      const rank = (c: Component) =>
        c.kind === 'input' ? 0 : c.kind === 'register' ? 1 : c.kind === 'output' ? 4 : 2
      return rank(a) - rank(b) || a.name.localeCompare(b.name)
    })
    let y = 40
    for (const comp of sorted) {
      const height = nodeHeight(comp)
      const dimmed =
        Boolean(selectedId) && comp.id !== selectedId && !connectedToSelection.has(comp.id)
      nodes.push({
        id: comp.id,
        type: 'rtl',
        position: { x: depth * (NODE_WIDTH + COL_GAP), y },
        data: {
          component: comp,
          expanded: expanded.has(comp.id),
          dimmed,
        },
        width: NODE_WIDTH,
        height: expanded.has(comp.id) ? height + (comp.width > 1 ? 46 : 0) : height,
        selected: comp.id === selectedId,
      })
      y += height + ROW_GAP
    }
  }

  const edges: Edge[] = mod.connections.map((conn) => ({
    id: conn.id,
    source: conn.src.component,
    sourceHandle: conn.src.pin,
    target: conn.dst.component,
    targetHandle: conn.dst.pin,
    label: conn.width > 1 ? `${conn.net}[${conn.width - 1}:0]` : conn.net,
    labelStyle: { fill: '#94a3b8', fontSize: 9, fontFamily: 'monospace' },
    labelBgStyle: { fill: '#0b1220', fillOpacity: 0.85 },
    style: {
      stroke:
        selectedId && (conn.src.component === selectedId || conn.dst.component === selectedId)
          ? '#22d3ee'
          : '#334155',
      strokeWidth: selectedId && conn.dst.component === selectedId ? 2 : 1.2,
    },
    markerEnd: { type: 'arrowclosed' as never, color: '#475569', width: 14, height: 14 },
    type: 'smoothstep',
  }))

  return { nodes, edges }
}

export const KIND_STYLE: Record<string, { accent: string; tag: string; label: string }> = {
  input: { accent: 'border-emerald-500/70', tag: 'text-emerald-300', label: 'PORT IN' },
  output: { accent: 'border-amber-500/70', tag: 'text-amber-300', label: 'PORT OUT' },
  register: { accent: 'border-cyan-400/70', tag: 'text-cyan-300', label: 'REG' },
  const: { accent: 'border-violet-400/60', tag: 'text-violet-300', label: 'CONST' },
  instance: { accent: 'border-pink-400/60', tag: 'text-pink-300', label: 'INSTANCE' },
  mux: { accent: 'border-sky-500/60', tag: 'text-sky-300', label: 'MUX' },
  concat: { accent: 'border-slate-500/70', tag: 'text-slate-300', label: 'CAT' },
  slice: { accent: 'border-slate-500/70', tag: 'text-slate-300', label: 'SLICE' },
}

export const DEFAULT_KIND_STYLE = {
  accent: 'border-slate-600',
  tag: 'text-slate-300',
  label: 'LOGIC',
}

export const OP_SYMBOL: Record<string, string> = {
  add: '+',
  sub: '−',
  mul: '×',
  div: '/',
  mod: '%',
  and: '&',
  or: '|',
  xor: '^',
  xnor: '~^',
  not: '~',
  lnot: '!',
  neg: '−',
  land: '&&',
  lor: '||',
  eq: '==',
  ne: '!=',
  lt: '<',
  le: '<=',
  gt: '>',
  ge: '>=',
  shl: '<<',
  shr: '>>',
  reduce_and: '&',
  reduce_or: '|',
  reduce_xor: '^',
}
