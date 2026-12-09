import { useMemo } from 'react'
import { Handle, Position, type NodeProps, type Node } from '@xyflow/react'
import { currentModule, useDeskStore } from '../store/useDeskStore'
import { liveValues, type LiveValue } from './wave'
import {
  DEFAULT_KIND_STYLE,
  KIND_STYLE,
  OP_SYMBOL,
  pinOffset,
  type RtlNodeData,
} from './layout'

type RtlNode = Node<RtlNodeData>

export function RtlNodeView({ data, selected }: NodeProps<RtlNode>) {
  const { component, expanded, dimmed } = data
  const style = KIND_STYLE[component.kind] ?? DEFAULT_KIND_STYLE
  const inputs = component.ports.filter((p) => p.direction !== 'output')
  const outputs = component.ports.filter((p) => p.direction === 'output')

  const isRegister = component.kind === 'register'
  const ffType = String(component.props.ff_type ?? 'DFF')
  const value = component.props.value
  const submodule = component.props.module

  const simulation = useDeskStore((state) => state.simulation)
  const cursorNs = useDeskStore((state) => state.cursorNs)
  const values = useMemo(() => liveValues(simulation, cursorNs), [simulation, cursorNs])
  const live = values.get(component.name)
  const module = useDeskStore(currentModule)
  const isPort = component.kind === 'input' || component.kind === 'output'

  // Pins carry the value of the net they are connected to, so the cursor lights
  // up the whole schematic, not just the ports. A net the simulator did not
  // dump stays blank.
  const pinValues = useMemo(() => {
    const map = new Map<string, LiveValue>()
    if (!module || !values.size || isPort) return map
    for (const conn of module.connections) {
      const value = values.get(conn.net)
      if (!value) continue
      if (conn.src.component === component.id) map.set(conn.src.pin, value)
      if (conn.dst.component === component.id) map.set(conn.dst.pin, value)
    }
    return map
  }, [module, values, component.id, isPort])

  const pin = (name: string, width: number, side: 'in' | 'out') => {
    const value = pinValues.get(name)
    return (
      <div
        key={name}
        className={`flex items-baseline gap-1 ${side === 'out' ? 'justify-end' : ''}`}
      >
        <span className="truncate">
          <span className="text-slate-200">{name}</span>
          {width > 1 && <span className="text-slate-500">[{width - 1}:0]</span>}
        </span>
        {value && (
          <span
            className={value.unknown ? 'text-rose-300' : 'text-cyan-300/90'}
            title={`${name} em ${cursorNs} ns: ${value.bits}`}
          >
            {value.text}
          </span>
        )}
      </div>
    )
  }

  return (
    <div
      className={[
        'relative rounded-md border bg-slate-900/95 text-slate-200 shadow-lg shadow-black/40',
        style.accent,
        selected ? 'ring-2 ring-cyan-400/80' : '',
        dimmed ? 'opacity-35' : '',
      ].join(' ')}
      style={{ width: 184 }}
    >
      <div className="flex items-center justify-between border-b border-slate-700/70 px-2 py-1.5">
        <span className="truncate font-mono text-[11px] font-semibold text-slate-100">
          {component.name}
        </span>
        <span className={`ml-1 shrink-0 font-mono text-[9px] ${style.tag}`}>
          {style.label}
        </span>
      </div>

      <div className="relative px-2 py-1.5 font-mono text-[10px] leading-[18px] text-slate-400">
        <div className="flex justify-between gap-2">
          <div className="min-w-0 flex-1">
            {inputs.map((p) => pin(p.name, p.width, 'in'))}
          </div>
          <div className="min-w-0 flex-1 text-right">
            {outputs.map((p) => pin(p.name, p.width, 'out'))}
          </div>
        </div>

        <div className="mt-1 flex items-center justify-between gap-1 text-[9px] text-slate-500">
          <span
            className={
              live
                ? live.unknown
                  ? 'font-semibold text-rose-300'
                  : 'font-semibold text-cyan-200'
                : undefined
            }
            title={live ? `em ${cursorNs} ns: ${live.bits}` : undefined}
          >
            {component.width}b
            {live ? ` = ${live.text}` : ''}
          </span>
          {isRegister && <span className="text-cyan-300/90">{ffType}</span>}
          {component.kind === 'const' && (
            <span className="text-violet-300/90">{String(value ?? '')}</span>
          )}
          {component.kind === 'instance' && (
            <span className="text-pink-300/90">{String(submodule ?? '')}</span>
          )}
          {!isRegister && !value && !submodule && OP_SYMBOL[component.kind] && (
            <span className="text-sky-300/90">{OP_SYMBOL[component.kind]}</span>
          )}
        </div>

        {isRegister && expanded && component.width > 1 && (
          <div className="mt-2 grid grid-cols-4 gap-[3px] border-t border-slate-700/60 pt-2">
            {Array.from({ length: Math.min(component.width, 16) }).map((_, i) => (
              <div
                key={i}
                className="flex h-5 items-center justify-center rounded-[2px] border border-cyan-500/40 bg-cyan-500/10 text-[8px] text-cyan-200"
                title={`bit ${i}`}
              >
                D{i}
              </div>
            ))}
            {component.width > 16 && (
              <div className="col-span-4 text-center text-[8px] text-slate-500">
                +{component.width - 16} mais
              </div>
            )}
          </div>
        )}
      </div>

      {inputs.map((p) => (
        <Handle
          key={`t-${p.name}`}
          id={p.name}
          type="target"
          position={Position.Left}
          style={{ top: pinOffset(component, p.name), width: 7, height: 7 }}
          className="!bg-slate-500 !border-slate-300"
        />
      ))}
      {outputs.map((p) => (
        <Handle
          key={`s-${p.name}`}
          id={p.name}
          type="source"
          position={Position.Right}
          style={{ top: pinOffset(component, p.name), width: 7, height: 7 }}
          className="!bg-cyan-500 !border-cyan-200"
        />
      ))}
    </div>
  )
}
