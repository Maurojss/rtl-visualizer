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
  formatValue,
  initialCursor,
  isUnknown,
  neighbourSample,
  snapToSample,
  tickStep,
  traceEnd,
  valueAt,
} from '../circuit/wave'

const AXIS_H = 22
const ROW_H = 26
const LABEL_W = 156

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
  signal,
  rowTop,
  pixelsPerNs,
  endT,
}: {
  signal: WaveSignal
  rowTop: number
  pixelsPerNs: number
  endT: number
}) {
  const high = rowTop + 6
  const low = rowTop + ROW_H - 8
  const mid = (high + low) / 2
  const bus = signal.width > 1
  const changes = signal.changes

  if (!changes.length) {
    return (
      <text
        x={4}
        y={mid + 3}
        fontSize={9}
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
          <g key={`${signal.name}.${change.t}.${index}`}>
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
                  bus
                    ? mid
                    : levelY(changes[index - 1].bits, high, low, mid)
                }
                x2={x0}
                y2={y}
                stroke={color}
                strokeWidth={1.2}
                strokeDasharray={unknown ? '3 3' : undefined}
                shapeRendering="crispEdges"
              />
            )}
            {bus && index > 0 && x1 > x0 && (
              <path
                d={`M ${x0 - 4} ${mid - 4} L ${x0 + 4} ${mid + 4} M ${x0 - 4} ${mid + 4} L ${x0 + 4} ${mid - 4}`}
                stroke={unknown ? UNKNOWN : '#94a3b8'}
                strokeWidth={1}
                fill="none"
              />
            )}
            {bus && x1 - x0 > 30 && (
              <text
                x={(x0 + x1) / 2}
                y={mid + 3}
                textAnchor="middle"
                fontSize={9}
                fill={unknown ? UNKNOWN : '#e2e8f0'}
                fontFamily="ui-monospace, monospace"
              >
                {formatValue(change, signal.width)}
              </text>
            )}
          </g>
        )
      })}
    </>
  )
}

export default function Waveform({ report }: { report: SimulationReport }) {
  const scroller = useRef<HTMLDivElement>(null)
  const plot = useRef<HTMLDivElement>(null)
  const [available, setAvailable] = useState(720)
  const [zoom, setZoom] = useState(1)
  const [cursorT, setCursorT] = useState<number | null>(initialCursor(report))
  const setCursorNs = useDeskStore((state) => state.setCursorNs)

  // The canvas reads the same cursor: one time, two views.
  useEffect(() => {
    setCursorNs(cursorT)
  }, [cursorT, setCursorNs])

  useEffect(() => {
    setZoom(1)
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
  const plotWidth = Math.max(260, (available - LABEL_W) * zoom)
  const pixelsPerNs = plotWidth / endT
  const step = tickStep(endT, pixelsPerNs)
  const ticks: number[] = []
  for (let t = 0; t <= endT + 0.001; t += step) ticks.push(Math.round(t))

  const cursorX = cursorT === null ? null : cursorT * pixelsPerNs
  const totalHeight = AXIS_H + report.signals.length * ROW_H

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

  const onKeyDown = (event: ReactKeyboardEvent) => {
    if (event.key !== 'ArrowLeft' && event.key !== 'ArrowRight') return
    event.preventDefault()
    const direction = event.key === 'ArrowRight' ? 1 : -1
    const current = cursorT ?? report.sample_times_ns[0] ?? 0
    const next = neighbourSample(current, report.sample_times_ns, direction)
    if (next !== null) setCursorT(next)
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
          clique na onda · ← → navegam nas bordas
        </span>
      </div>

      <div
        ref={scroller}
        tabIndex={0}
        onKeyDown={onKeyDown}
        className="min-h-0 flex-1 overflow-auto rounded border border-slate-800 bg-[#070c18] outline-none focus:border-cyan-500/40"
      >
        <div
          data-testid="waveform"
          className="flex"
          style={{ minWidth: LABEL_W + plotWidth }}
        >
          <div
            className="sticky left-0 z-10 shrink-0 bg-[#070c18]"
            style={{ width: LABEL_W }}
          >
            <div
              className="flex items-center border-b border-slate-800 px-2 font-mono text-[9px] uppercase tracking-wider text-slate-500"
              style={{ height: AXIS_H }}
            >
              sinal / valor
            </div>
            {report.signals.map((signal) => {
              const change = cursorT === null ? null : valueAt(signal, cursorT)
              const text = formatValue(change, signal.width)
              return (
                <div
                  key={signal.name}
                  className="flex items-center justify-between gap-2 border-b border-slate-800/60 px-2"
                  style={{ height: ROW_H }}
                  title={`${signal.role} · ${signal.width} bit(s)`}
                >
                  <span
                    className={`truncate font-mono text-[10px] ${ROLE_STYLE[signal.role]}`}
                  >
                    {signal.name}
                  </span>
                  <span
                    className={`shrink-0 font-mono text-[9px] ${
                      text.includes('x') || text.includes('z')
                        ? 'text-rose-300'
                        : 'text-slate-400'
                    }`}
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
                    y1={AXIS_H}
                    x2={tick * pixelsPerNs}
                    y2={totalHeight}
                    stroke={GRID}
                    strokeWidth={1}
                    shapeRendering="crispEdges"
                  />
                  <text
                    x={tick * pixelsPerNs + 3}
                    y={13}
                    fontSize={9}
                    fill="#64748b"
                    fontFamily="ui-monospace, monospace"
                  >
                    {tick}
                  </text>
                </g>
              ))}
              <line
                x1={0}
                y1={AXIS_H}
                x2={plotWidth}
                y2={AXIS_H}
                stroke="#1e293b"
                shapeRendering="crispEdges"
              />

              {report.sample_times_ns.map((t) => (
                <line
                  key={`sample.${t}`}
                  x1={t * pixelsPerNs}
                  y1={AXIS_H - 4}
                  x2={t * pixelsPerNs}
                  y2={AXIS_H}
                  stroke="#334155"
                  strokeWidth={1}
                  shapeRendering="crispEdges"
                />
              ))}

              {report.signals.map((signal, index) => {
                const rowTop = AXIS_H + index * ROW_H
                return (
                  <g key={signal.name}>
                    <line
                      x1={0}
                      y1={rowTop + ROW_H}
                      x2={plotWidth}
                      y2={rowTop + ROW_H}
                      stroke="#0f172a"
                      shapeRendering="crispEdges"
                    />
                    <Trace
                      signal={signal}
                      rowTop={rowTop}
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
                    y1={AXIS_H}
                    x2={cursorX}
                    y2={totalHeight}
                    stroke={CURSOR}
                    strokeWidth={1}
                    strokeDasharray="4 3"
                    shapeRendering="crispEdges"
                  />
                  <rect
                    x={Math.min(Math.max(cursorX - 26, 0), plotWidth - 58)}
                    y={2}
                    width={56}
                    height={14}
                    rx={2}
                    fill="#78350f"
                    stroke={CURSOR}
                    strokeWidth={0.8}
                  />
                  <text
                    x={Math.min(Math.max(cursorX - 26, 0), plotWidth - 58) + 28}
                    y={12.5}
                    textAnchor="middle"
                    fontSize={9}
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
