import { useMemo, useRef } from 'react'
import {
  Background,
  BackgroundVariant,
  Controls,
  MiniMap,
  ReactFlow,
  ReactFlowProvider,
  useReactFlow,
  type NodeTypes,
} from '@xyflow/react'
import '@xyflow/react/dist/style.css'
import { toPng } from 'html-to-image'
import { currentModule, useDeskStore } from '../store/useDeskStore'
import { buildGraph, NODE_WIDTH } from '../circuit/layout'
import { RtlNodeView } from '../circuit/RtlNode'

const nodeTypes = { rtl: RtlNodeView } as NodeTypes

const MINIMAP_COLORS: Record<string, string> = {
  input: '#34d399',
  output: '#fbbf24',
  register: '#22d3ee',
  const: '#a78bfa',
  instance: '#f472b6',
}

function Canvas() {
  const module = useDeskStore(currentModule)
  const view = useDeskStore((s) => s.view)
  const netlistCount = useDeskStore((s) => s.result?.synthesis?.netlist?.length ?? 0)
  const selected = useDeskStore((s) => s.selected)
  const expanded = useDeskStore((s) => s.expandedRegisters)
  const select = useDeskStore((s) => s.select)
  const { fitView } = useReactFlow()
  const wrapper = useRef<HTMLDivElement>(null)

  const graph = useMemo(
    () => (module ? buildGraph(module, expanded, selected?.id ?? null) : { nodes: [], edges: [] }),
    [module, expanded, selected],
  )

  const exportPng = async () => {
    if (!wrapper.current) return
    const dataUrl = await toPng(wrapper.current, {
      backgroundColor: '#070c18',
      pixelRatio: 2,
    })
    const link = document.createElement('a')
    link.download = `${module?.name ?? 'circuito'}.png`
    link.href = dataUrl
    link.click()
  }

  if (!module) {
    return (
      <div className="flex flex-1 items-center justify-center px-6 text-center text-sm text-slate-500">
        {view === 'synthesis'
          ? netlistCount === 0
            ? 'Nenhuma netlist de síntese disponível. Rode a análise com Yosys em sandbox.'
            : 'Este módulo não aparece na netlist.'
          : 'Nenhum módulo elaborado.'}
      </div>
    )
  }

  return (
    <div className="relative w-full flex-1" ref={wrapper}>
      <div className="absolute right-3 top-3 z-10 flex gap-2">
        <button
          onClick={() => void fitView({ padding: 0.2, duration: 300 })}
          className="rounded border border-slate-700 bg-slate-900/90 px-2 py-1 font-mono text-[10px] text-slate-300 hover:border-cyan-500/50"
        >
          ajustar
        </button>
        <button
          onClick={() => void exportPng()}
          className="rounded border border-slate-700 bg-slate-900/90 px-2 py-1 font-mono text-[10px] text-slate-300 hover:border-cyan-500/50"
        >
          PNG
        </button>
      </div>

      <ReactFlow
        key={module.name}
        nodes={graph.nodes}
        edges={graph.edges}
        nodeTypes={nodeTypes}
        fitView
        minZoom={0.15}
        maxZoom={2}
        proOptions={{ hideAttribution: true }}
        onNodeClick={(_, node) => select(node.data.component)}
        onPaneClick={() => select(null)}
        nodesDraggable
        nodesConnectable={false}
        elementsSelectable
      >
        <Background variant={BackgroundVariant.Dots} gap={22} size={1} color="#16213a" />
        <MiniMap
          pannable
          zoomable
          maskColor="#02060fcc"
          nodeStrokeWidth={1}
          nodeColor={(n) =>
            MINIMAP_COLORS[(n.data as { component?: { kind: string } }).component?.kind ?? ''] ??
            '#475569'
          }
          style={{ background: '#0b1220', width: 150, height: 100 }}
        />
        <Controls
          showInteractive={false}
          style={{ background: '#0b1220', border: '1px solid #1e293b' }}
        />
      </ReactFlow>

      <div className="pointer-events-none absolute bottom-3 left-3 flex gap-2 rounded border border-slate-800 bg-slate-950/80 px-2 py-1 font-mono text-[9px] text-slate-500">
        <span className={view === 'synthesis' ? 'text-amber-300/90' : 'text-cyan-300/90'}>
          {view === 'synthesis' ? 'netlist Yosys' : 'RTL elaborado'}
        </span>
        <span>
          {graph.nodes.length} nós · {graph.edges.length} arestas · base {NODE_WIDTH}px
        </span>
      </div>
    </div>
  )
}

export default function CircuitPanel() {
  return (
    <ReactFlowProvider>
      <div className="flex h-full w-full min-w-0 flex-col">
        <Canvas />
      </div>
    </ReactFlowProvider>
  )
}
