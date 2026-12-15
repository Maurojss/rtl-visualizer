/**
 * Manual node positions for the circuit canvas.
 *
 * The automatic layout stays the default; once the user drags a node we
 * remember where it was dropped, per view (`rtl` / `synthesis`) and module.
 * Only positions of nodes that still exist in the fresh layout are applied, so
 * a reanalysis never resurrects a removed component or hides a new one.
 */

export interface Point {
  x: number
  y: number
}

/** node id -> position */
export type ModulePositions = Record<string, Point>
/** `"<view>:<module>"` -> node positions */
export type BoardPositions = Record<string, ModulePositions>

const POSITIONS_KEY = 'rtlv.positions.v1'

export function positionKey(view: string, moduleName: string): string {
  return `${view}:${moduleName}`
}

function isPoint(value: unknown): value is Point {
  if (!value || typeof value !== 'object') return false
  const point = value as Partial<Point>
  return Number.isFinite(point.x) && Number.isFinite(point.y)
}

function parseBoard(raw: unknown): BoardPositions {
  if (!raw || typeof raw !== 'object' || Array.isArray(raw)) return {}
  const board: BoardPositions = {}
  for (const [key, value] of Object.entries(raw as Record<string, unknown>)) {
    if (!value || typeof value !== 'object' || Array.isArray(value)) continue
    const positions: ModulePositions = {}
    for (const [id, point] of Object.entries(value as Record<string, unknown>)) {
      if (isPoint(point)) positions[id] = { x: point.x, y: point.y }
    }
    if (Object.keys(positions).length) board[key] = positions
  }
  return board
}

export function loadPositions(): BoardPositions {
  if (typeof localStorage === 'undefined') return {}
  try {
    const raw = localStorage.getItem(POSITIONS_KEY)
    return raw ? parseBoard(JSON.parse(raw) as unknown) : {}
  } catch {
    return {}
  }
}

export function savePositions(board: BoardPositions): void {
  if (typeof localStorage === 'undefined') return
  try {
    localStorage.setItem(POSITIONS_KEY, JSON.stringify(board))
  } catch {
    // Storage disabled or full: keep the layout for this session.
  }
}

export function applyPositions<T extends { id: string; position: Point }>(
  nodes: T[],
  saved: ModulePositions | undefined,
): T[] {
  if (!saved) return nodes
  return nodes.map((node) =>
    saved[node.id] ? { ...node, position: { ...saved[node.id] } } : node,
  )
}

export function rememberPosition(
  saved: ModulePositions | undefined,
  id: string,
  point: Point,
): ModulePositions {
  return { ...(saved ?? {}), [id]: { x: point.x, y: point.y } }
}

export function forgetPositions(
  board: BoardPositions,
  key: string,
): BoardPositions {
  if (!(key in board)) return board
  const next = { ...board }
  delete next[key]
  return next
}
