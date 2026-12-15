import { useEffect, useMemo, useRef } from 'react'
import {
  Background,
  BackgroundVariant,
  Controls,
  MiniMap,
  ReactFlow,
  ReactFlowProvider,
  useNodesState,
  useReactFlow,
  getNodesBounds,
  type Node,
  type NodeTypes,
} from '@xyflow/react'
import '@xyflow/react/dist/style.css'
import { toPng } from 'html-to-image'
import { currentModule, useDeskStore } from '../store/useDeskStore'
import { buildGraph, NODE_WIDTH, type RtlNodeData } from '../circuit/layout'
import { applyPositions, positionKey } from '../circuit/positions'
import { inspectorHeight } from '../circuit/panel'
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
  const cursorNs = useDeskStore((s) => s.cursorNs)
  const setCursorNs = useDeskStore((s) => s.setCursorNs)
  const setTab = useDeskStore((s) => s.setTab)
  const simulation = useDeskStore((s) => s.simulation)
  const live = simulation?.status === 'ok' && cursorNs !== null
  const tab = useDeskStore((s) => s.tab)
  const waveRows = useDeskStore((s) => s.waveRows)
  const nodePositions = useDeskStore((s) => s.nodePositions)
  const moveNode = useDeskStore((s) => s.moveNode)
  const resetPositions = useDeskStore((s) => s.resetPositions)
  const panelHeight = inspectorHeight(tab, simulation, waveRows)

  const { fitView } = useReactFlow()
  const wrapper = useRef<HTMLDivElement>(null)

  // The inspector dock resizes with the trace; refit so no node is clipped by
  // the new boundary.
  useEffect(() => {
    void fitView({ padding: 0.2, duration: 200 })
  }, [panelHeight, fitView])

  const graph = useMemo(
    () => (module ? buildGraph(module, expanded, selected?.id ?? null) : { nodes: [], edges: [] }),
    [module, expanded, selected],
  )

  // The automatic layout is only the starting point: positions saved by the
  // user are laid over it, per view and module. React Flow needs local node
  // state for dragging to stick (`onNodesChange`), otherwise a drag is lost as
  // soon as the store recomputes the graph.
  const key = module ? positionKey(view, module.name) : null
  const saved = key ? nodePositions[key] : undefined
  const [nodes, setNodes, onNodesChange] = useNodesState<Node<RtlNodeData>>(graph.nodes)

  useEffect(() => {
    setNodes(applyPositions(graph.nodes, saved))
  }, [graph, saved, setNodes])

  const reorganize = () => {
    if (!key) return
    resetPositions(key)
    setNodes(graph.nodes)
    requestAnimationFrame(() => void fitView({ padding: 0.2, duration: 300 }))
  }

  const exportPng = async () => {
    const viewportEl = wrapper.current?.querySelector<HTMLElement>('.react-flow__viewport')
    if (!viewportEl || nodes.length === 0) return
    // Capture the graph itself, not the on-screen viewport: the exported image
    // is sized by the node bounds, so nothing is clipped by the window and the
    // overlay buttons/badges stay out of the picture.
    const padding = 48
    const maxSide = 4096
    const bounds = getNodesBounds(nodes)
    const fullWidth = bounds.width + padding * 2
    const fullHeight = bounds.height + padding * 2
    const scale = Math.min(1, maxSide / Math.max(fullWidth, fullHeight))
    const width = Math.round(fullWidth * scale)
    const height = Math.round(fullHeight * scale)
    const dataUrl = await toPng(viewportEl, {
      backgroundColor: '#070c18',
      width,
      height,
      pixelRatio: 2,
      style: {
        width: `${width}px`,
        height: `${height}px`,
        transformOrigin: 'top left',
        transform: `translate(${(padding - bounds.x) * scale}px, ${(padding - bounds.y) * scale}px) scale(${scale})`,
      },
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
      {live && (
        <div className="absolute left-3 top-3 z-10 flex items-center gap-2 rounded border border-amber-500/40 bg-amber-500/10 px-2 py-1 font-mono text-[10px] text-amber-200">
          <span className="font-semibold">t = {cursorNs} ns</span>
          <span className="text-amber-200/60">valores da simulação</span>
          <button
            onClick={() => setTab('simulation')}
            className="rounded border border-amber-500/40 px-1.5 text-amber-200/90 hover:bg-amber-500/15"
          >
            onda
          </button>
          <button
            onClick={() => setCursorNs(null)}
            className="rounded border border-slate-700 px-1.5 text-slate-400 hover:border-amber-500/50 hover:text-amber-200"
          >
            limpar
          </button>
        </div>
      )}

      <div className="absolute right-3 top-3 z-10 flex gap-2">
        <button
          onClick={reorganize}
          title="Voltar ao layout automático"
          className="rounded border border-slate-700 bg-slate-900/90 px-2 py-1 font-mono text-[10px] text-slate-300 hover:border-cyan-500/50"
        >
          reorganizar
        </button>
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
        key={key ?? module.name}
        nodes={nodes}
        edges={graph.edges}
        onNodesChange={onNodesChange}
        nodeTypes={nodeTypes}
        fitView
        minZoom={0.15}
        maxZoom={2}
        proOptions={{ hideAttribution: true }}
        onNodeClick={(_, node) => select(node.data.component)}
        onNodeDragStop={(_, node) =>
          key && moveNode(key, node.id, { x: node.position.x, y: node.position.y })
        }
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
          {graph.nodes.length} nós · {graph.edges.length} arestas · arraste para mover · base{' '}
          {NODE_WIDTH}px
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
