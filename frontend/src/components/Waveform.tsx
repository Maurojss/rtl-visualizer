import {
  useEffect,
  useMemo,
  useRef,
  useState,
  type KeyboardEvent as ReactKeyboardEvent,
} from 'react'
import type { SimulationReport, WaveSignal } from '../types/ir'
import { useDeskStore } from '../store/useDeskStore'
import {
  expandRows,
  filterRows,
  formatValue,
  initialCursor,
  isUnknown,
  neighbourSample,
  snapToSample,
  tickStep,
  traceEnd,
  valueAt,
  type WaveRow,
} from '../circuit/wave'

const HIGH = '#22d3ee'
const LOW = '#475569'
const BUS = '#cbd5e1'
const UNKNOWN = '#fb7185'
const GRID = '#1e293b'
const CURSOR = '#f59e0b'

const ROLE_STYLE: Record<WaveSignal['role'], string> = {
  clock: 'text-cyan-300',
  reset: 'text-rose-300',
  enable: 'text-amber-300',
  input: 'text-slate-300',
  output: 'text-emerald-300',
  internal: 'text-violet-300',
}

function levelY(bits: string, high: number, low: number, mid: number): number {
  if (bits === '1') return high
  if (bits === '0') return low
  return mid
}

function signalColor(bits: string, bus: boolean): string {
  if (isUnknown(bits)) return UNKNOWN
  return bus ? BUS : bits === '1' ? HIGH : LOW
}

function Trace({
  row,
  rowTop,
  rowH,
  fontSize,
  pixelsPerNs,
  endT,
}: {
  row: WaveRow
  rowTop: number
  rowH: number
  fontSize: number
  pixelsPerNs: number
  endT: number
}) {
  const high = rowTop + Math.round(rowH * 0.23)
  const low = rowTop + Math.round(rowH * 0.85)
  const mid = (high + low) / 2
  const bus = row.bit === null && row.width > 1
  const changes = row.changes

  if (!changes.length) {
    return (
      <text
        x={4}
        y={mid + 3}
        fontSize={fontSize}
        fill={UNKNOWN}
        fontFamily="ui-monospace, monospace"
      >
        sem dados
      </text>
    )
  }

  return (
    <>
      {changes.map((change, index) => {
        const x0 = change.t * pixelsPerNs
        const next = changes[index + 1]
        const x1 = (next ? next.t : endT) * pixelsPerNs
        const unknown = isUnknown(change.bits)
        const color = signalColor(change.bits, bus)
        const y = bus ? mid : levelY(change.bits, high, low, mid)

        return (
          <g key={`${row.key}.${change.t}.${index}`}>
            {x1 > x0 && (
              <line
                x1={x0}
                y1={y}
                x2={x1}
                y2={y}
                stroke={color}
                strokeWidth={1.4}
                strokeDasharray={unknown ? '3 3' : undefined}
                shapeRendering="crispEdges"
              />
            )}
            {index > 0 && (
              <line
                x1={x0}
                y1={
                  bus ? mid : levelY(changes[index - 1].bits, high, low, mid)
                }
                x2={x0}
                y2={y}
                stroke={color}
                strokeWidth={1.2}
                strokeDasharray={unknown ? '3 3' : undefined}
                shapeRendering="crispEdges"
              />
            )}
            {/* The crossing mark means "the bus changed here"; at high zoom-out
                the segments are a few pixels wide and the marks turn the trace
                into noise, so they only appear when there is room. */}
            {bus && index > 0 && x1 - x0 >= 9 && (
              <path
                d={`M ${x0 - 4} ${mid - 4} L ${x0 + 4} ${mid + 4} M ${x0 - 4} ${mid + 4} L ${x0 + 4} ${mid - 4}`}
                stroke={unknown ? UNKNOWN : '#94a3b8'}
                strokeWidth={1}
                fill="none"
              />
            )}
            {bus && x1 - x0 > fontSize * 3.5 && (
              <text
                x={(x0 + x1) / 2}
                y={mid + 3}
                textAnchor="middle"
                fontSize={fontSize}
                fill={unknown ? UNKNOWN : '#e2e8f0'}
                fontFamily="ui-monospace, monospace"
              >
                {formatValue(change, row.width)}
              </text>
            )}
          </g>
        )
      })}
    </>
  )
}

export default function Waveform({
  report,
  large = false,
}: {
  report: SimulationReport
  large?: boolean
}) {
  const axisH = large ? 28 : 22
  const rowH = large ? 34 : 26
  const labelW = large ? 220 : 172
  const fontSize = large ? 11 : 9
  const labelText = large ? 12 : 10
  const scroller = useRef<HTMLDivElement>(null)
  const plot = useRef<HTMLDivElement>(null)
  const [available, setAvailable] = useState(720)
  const [zoom, setZoom] = useState(1)
  const [filter, setFilter] = useState('')
  const [expanded, setExpanded] = useState<Set<string>>(new Set())
  const storedCursor = useDeskStore((state) => state.cursorNs)
  const setCursorNs = useDeskStore((state) => state.setCursorNs)
  // A time picked in the table view must survive the switch back to the wave.
  const [cursorT, setCursorT] = useState<number | null>(
    storedCursor ?? initialCursor(report),
  )
  const setWaveRows = useDeskStore((state) => state.setWaveRows)

  // The canvas reads the same cursor: one time, two views.
  useEffect(() => {
    setCursorNs(cursorT)
  }, [cursorT, setCursorNs])

  // Reset on a *new* report only. Running on mount would throw away a time the
  // user picked in the table view before switching back to the wave.
  const lastReport = useRef(report)
  useEffect(() => {
    if (lastReport.current === report) return
    lastReport.current = report
    setZoom(1)
    setExpanded(new Set())
    setCursorT(initialCursor(report))
  }, [report])

  useEffect(() => {
    const element = scroller.current
    if (!element || typeof ResizeObserver === 'undefined') return
    const observer = new ResizeObserver((entries) => {
      const width = entries[0]?.contentRect.width
      if (width && width > 0) setAvailable(width)
    })
    observer.observe(element)
    return () => observer.disconnect()
  }, [])

  const endT = useMemo(
    () => traceEnd(report.sample_times_ns, report.signals),
    [report],
  )
  const rows = useMemo(
    () => expandRows(report.signals, expanded),
    [report, expanded],
  )
  const visibleRows = useMemo(() => filterRows(rows, filter), [rows, filter])
  const plotWidth = Math.max(260, (available - labelW) * zoom)
  const pixelsPerNs = plotWidth / endT
  const step = tickStep(endT, pixelsPerNs)
  const ticks: number[] = []
  for (let t = 0; t <= endT + 0.001; t += step) ticks.push(Math.round(t))

  // The first `reset_cycles` samples happen while reset is asserted. Shading
  // them keeps the all-zero start from being read as circuit behaviour.
  const resetLast = report.sample_times_ns[report.reset_cycles - 1]
  const resetWidth =
    report.reset_cycles > 0 && resetLast !== undefined
      ? (resetLast - (report.sample_times_ns[0] ?? 0)) * pixelsPerNs
      : 0

  const cursorX = cursorT === null ? null : cursorT * pixelsPerNs
  const totalHeight = axisH + visibleRows.length * rowH

  // The dock sizes itself from this; expanding a bus therefore grows the panel
  // instead of hiding the new rows below the fold.
  useEffect(() => {
    setWaveRows(visibleRows.length)
  }, [visibleRows.length, setWaveRows])

  const setFromEvent = (clientX: number) => {
    const element = plot.current
    if (!element) return
    const rect = element.getBoundingClientRect()
    const raw = (clientX - rect.left) / pixelsPerNs
    const clamped = Math.max(0, Math.min(endT, raw))
    const snapped = snapToSample(clamped, report.sample_times_ns, 5 / pixelsPerNs)
    // The VCD times are whole nanoseconds; keep a half-nanosecond grid for the
    // free cursor so the readout never shows float noise.
    setCursorT(Math.round(snapped * 2) / 2)
  }

  const toggle = (name: string) => {
    setExpanded((current) => {
      const next = new Set(current)
      if (next.has(name)) next.delete(name)
      else next.add(name)
      return next
    })
  }

  // Keep the cursor on screen when it is moved by the keyboard: at high zoom a
  // single step can push it outside the scroller.
  const reveal = (t: number) => {
    const element = scroller.current
    if (!element) return
    const x = labelW + t * pixelsPerNs
    const margin = 48
    const left = element.scrollLeft
    const right = left + element.clientWidth
    if (x < left + margin) {
      element.scrollLeft = Math.max(0, x - element.clientWidth / 2)
    } else if (x > right - margin) {
      element.scrollLeft = x - element.clientWidth / 2
    }
  }

  const onKeyDown = (event: ReactKeyboardEvent) => {
    if (event.key === 'Home' || event.key === 'End') {
      event.preventDefault()
      const samples = report.sample_times_ns
      const target = event.key === 'Home' ? samples[0] : samples[samples.length - 1]
      if (target !== undefined) {
        setCursorT(target)
        reveal(target)
      }
      return
    }
    if (event.key !== 'ArrowLeft' && event.key !== 'ArrowRight') return
    event.preventDefault()
    const direction = event.key === 'ArrowRight' ? 1 : -1
    const current = cursorT ?? report.sample_times_ns[0] ?? 0
    const next = neighbourSample(current, report.sample_times_ns, direction)
    if (next !== null) {
      setCursorT(next)
      reveal(next)
    }
  }

  const cursorLabel =
    cursorT === null
      ? '—'
      : `${Number.isInteger(cursorT) ? cursorT : cursorT.toFixed(1)} ns`

  return (
    <div className="flex min-h-0 flex-1 flex-col">
      <div className="mb-1.5 flex flex-wrap items-center gap-2 font-mono text-[10px]">
        <span className="text-slate-500">zoom</span>
        <button
          onClick={() => setZoom((value) => Math.max(1, Number((value / 1.4).toFixed(2))))}
          className="rounded border border-slate-700 px-1.5 text-slate-300 hover:border-cyan-500/50"
          title="menos zoom"
        >
          −
        </button>
        <input
          type="range"
          min={1}
          max={24}
          step={0.5}
          value={zoom}
          onChange={(event) => setZoom(Number(event.target.value))}
          className="h-1 w-28 accent-cyan-400"
          aria-label="zoom da onda"
        />
        <button
          onClick={() => setZoom((value) => Math.min(24, Number((value * 1.4).toFixed(2))))}
          className="rounded border border-slate-700 px-1.5 text-slate-300 hover:border-cyan-500/50"
          title="mais zoom"
        >
          +
        </button>
        <span className="w-10 text-slate-400">{zoom.toFixed(1)}×</span>
        <button
          onClick={() => setZoom(1)}
          className="rounded border border-slate-700 px-1.5 text-slate-400 hover:border-cyan-500/50 hover:text-cyan-200"
        >
          ajustar
        </button>

        <span className="ml-2 text-slate-500">sinal</span>
        <input
          value={filter}
          onChange={(event) => setFilter(event.target.value)}
          placeholder="filtrar clock, rd…"
          aria-label="filtrar sinais da onda"
          className="w-36 rounded border border-slate-700 bg-slate-900/60 px-1.5 text-slate-200 placeholder:text-slate-600 focus:border-cyan-500/50 focus:outline-none"
        />
        {filter && (
          <button
            onClick={() => setFilter('')}
            title="limpar filtro"
            className="rounded border border-slate-700 px-1.5 text-slate-400 hover:text-cyan-200"
          >
            ×
          </button>
        )}
        <span className="text-slate-500">
          {visibleRows.length}/{rows.length}
        </span>

        <span className="ml-2 text-slate-500">cursor</span>
        <span
          data-testid="wave-cursor"
          className="rounded border border-amber-500/40 bg-amber-500/10 px-1.5 text-amber-200"
        >
          {cursorLabel}
        </span>
        <button
          onClick={() => setCursorT(null)}
          className="rounded border border-slate-700 px-1.5 text-slate-400 hover:border-amber-500/50 hover:text-amber-200"
        >
          limpar
        </button>
        <span className="ml-auto hidden text-slate-600 sm:inline">
          clique na onda · ← → bordas · home/end · clique no nome expande o barramento
        </span>
      </div>

      <div
        ref={scroller}
        tabIndex={0}
        aria-label="forma de onda da simulação: clique ou use as setas para mover o cursor"
        onKeyDown={onKeyDown}
        className="min-h-0 flex-1 overflow-auto rounded border border-slate-800 bg-[#070c18] outline-none focus:border-cyan-500/40"
      >
        <div
          data-testid="waveform"
          className="flex"
          style={{ minWidth: labelW + plotWidth }}
        >
          {visibleRows.length === 0 && (
            <div className="px-4 py-3 font-mono text-[11px] text-slate-500">
              nenhum sinal corresponde a “{filter}”.
            </div>
          )}
          <div
            className="sticky left-0 z-10 shrink-0 bg-[#070c18]"
            style={{ width: labelW }}
          >
            <div
              className="flex items-center border-b border-slate-800 px-2 font-mono uppercase tracking-wider text-slate-500"
              style={{ height: axisH, fontSize }}
            >
              sinal / valor
            </div>
            {visibleRows.map((row) => {
              const change = cursorT === null ? null : valueAt(row.signal, cursorT)
              const text =
                row.bit === null
                  ? formatValue(change, row.width)
                  : change
                    ? change.bits[row.signal.width - 1 - row.bit] ?? 'x'
                    : '—'
              const expandable = row.bit === null && row.width > 1
              const isOpen = expandable && expanded.has(row.signal.name)
              return (
                <div
                  key={row.key}
                  className="flex items-center gap-1 border-b border-slate-800/60 px-2"
                  style={{ height: rowH }}
                  title={
                    row.bit === null
                      ? `${row.signal.role} · ${row.width} bit(s)`
                      : `bit ${row.bit} de ${row.signal.name}`
                  }
                >
                  {expandable ? (
                    <button
                      onClick={() => toggle(row.signal.name)}
                      aria-expanded={isOpen}
                      aria-label={`${isOpen ? 'recolher' : 'expandir'} ${row.label}`}
                      className="w-3 shrink-0 text-slate-500 hover:text-cyan-200"
                      style={{ fontSize }}
                    >
                      {isOpen ? '▾' : '▸'}
                    </button>
                  ) : (
                    <span className="w-3 shrink-0" />
                  )}
                  <span
                    className={`truncate font-mono ${
                      row.bit === null
                        ? ROLE_STYLE[row.signal.role]
                        : 'pl-2 text-slate-500'
                    }`}
                    style={{ fontSize: labelText }}
                  >
                    {row.label}
                  </span>
                  <span
                    className={`ml-auto shrink-0 font-mono ${
                      text.includes('x') || text.includes('z')
                        ? 'text-rose-300'
                        : 'text-slate-400'
                    }`}
                    style={{ fontSize }}
                  >
                    {text}
                  </span>
                </div>
              )
            })}
          </div>

          <div
            ref={plot}
            data-testid="wave-plot"
            className="relative"
            style={{ width: plotWidth, height: totalHeight }}
            onPointerDown={(event) => {
              event.currentTarget.setPointerCapture?.(event.pointerId)
              setFromEvent(event.clientX)
            }}
            onPointerMove={(event) => {
              if (event.buttons === 1) setFromEvent(event.clientX)
            }}
          >
            <svg width={plotWidth} height={totalHeight}>
              <rect width={plotWidth} height={totalHeight} fill="#070c18" />
              {ticks.map((tick) => (
                <g key={`tick.${tick}`}>
                  <line
                    x1={tick * pixelsPerNs}
                    y1={axisH}
                    x2={tick * pixelsPerNs}
                    y2={totalHeight}
                    stroke={GRID}
                    strokeWidth={1}
                    shapeRendering="crispEdges"
                  />
                  <text
                    x={tick * pixelsPerNs + 3}
                    y={large ? 16 : 13}
                    fontSize={fontSize}
                    fill="#64748b"
                    fontFamily="ui-monospace, monospace"
                  >
                    {tick}
                  </text>
                </g>
              ))}
              <line
                x1={0}
                y1={axisH}
                x2={plotWidth}
                y2={axisH}
                stroke="#1e293b"
                shapeRendering="crispEdges"
              />

              {report.sample_times_ns.map((t) => (
                <line
                  key={`sample.${t}`}
                  x1={t * pixelsPerNs}
                  y1={axisH - 4}
                  x2={t * pixelsPerNs}
                  y2={axisH}
                  stroke="#334155"
                  strokeWidth={1}
                  shapeRendering="crispEdges"
                />
              ))}

              {resetWidth > 0 && (
                <g>
                  <rect
                    x={0}
                    y={axisH}
                    width={resetWidth}
                    height={totalHeight - axisH}
                    fill="rgba(244, 63, 94, 0.06)"
                  />
                  {resetWidth > 44 && (
                    <text
                      x={resetWidth - 4}
                      y={axisH + 9}
                      textAnchor="end"
                      fontSize={large ? 10 : 8}
                      fill="#7f3346"
                      fontFamily="ui-monospace, monospace"
                    >
                      {report.reset ? 'reset' : 'inicial'}
                    </text>
                  )}
                </g>
              )}

              {visibleRows.map((row, index) => {
                const rowTop = axisH + index * rowH
                return (
                  <g key={row.key}>
                    <line
                      x1={0}
                      y1={rowTop + rowH}
                      x2={plotWidth}
                      y2={rowTop + rowH}
                      stroke="#0f172a"
                      shapeRendering="crispEdges"
                    />
                    <Trace
                      row={row}
                      rowTop={rowTop}
                      rowH={rowH}
                      fontSize={fontSize}
                      pixelsPerNs={pixelsPerNs}
                      endT={endT}
                    />
                  </g>
                )
              })}

              {cursorX !== null && (
                <>
                  <line
                    x1={cursorX}
                    y1={axisH}
                    x2={cursorX}
                    y2={totalHeight}
                    stroke={CURSOR}
                    strokeWidth={1}
                    strokeDasharray="4 3"
                    shapeRendering="crispEdges"
                  />
                  <rect
                    x={Math.min(Math.max(cursorX - 26, 0), plotWidth - 58)}
                    y={large ? 4 : 2}
                    width={large ? 66 : 56}
                    height={large ? 18 : 14}
                    rx={2}
                    fill="#78350f"
                    stroke={CURSOR}
                    strokeWidth={0.8}
                  />
                  <text
                    x={
                      Math.min(Math.max(cursorX - 26, 0), plotWidth - 58) +
                      (large ? 33 : 28)
                    }
                    y={large ? 17 : 12.5}
                    textAnchor="middle"
                    fontSize={fontSize}
                    fill="#fde68a"
                    fontFamily="ui-monospace, monospace"
                  >
                    {Number.isInteger(cursorT) ? cursorT : cursorT?.toFixed(1)} ns
                  </text>
                </>
              )}
            </svg>
          </div>
        </div>
      </div>
    </div>
  )
}
