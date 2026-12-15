import { useRef, useState } from 'react'
import {
  useDeskStore,
  currentModule,
  modulesForView,
  mergeLibrary,
} from '../store/useDeskStore'
import { runAnalysis, runSimulation } from '../services/runAnalysis'
import Sidebar from './Sidebar'
import CircuitPanel from './CircuitPanel'
import Inspector from './Inspector'

function shortName(name: string): string {
  if (name.startsWith('$paramod')) {
    const base = name.split('\\')[1]
    return base ? `${base}*` : name
  }
  return name
}

function exportJson(result: unknown, name: string) {
  const blob = new Blob([JSON.stringify(result, null, 2)], { type: 'application/json' })
  const url = URL.createObjectURL(blob)
  const link = document.createElement('a')
  link.href = url
  link.download = `${name}.ir.json`
  link.click()
  URL.revokeObjectURL(url)
}

export default function Workspace() {
  const result = useDeskStore((s) => s.result)
  const module = useDeskStore(currentModule)
  const moduleName = useDeskStore((s) => s.moduleName)
  const view = useDeskStore((s) => s.view)
  const modules = useDeskStore(modulesForView)
  const setModule = useDeskStore((s) => s.setModule)
  const setView = useDeskStore((s) => s.setView)
  const setTab = useDeskStore((s) => s.setTab)
  const clear = useDeskStore((s) => s.clear)
  const library = useDeskStore((s) => s.library)
  const addToLibrary = useDeskStore((s) => s.addToLibrary)
  const loading = useDeskStore((s) => s.loading)
  const error = useDeskStore((s) => s.error)
  const setError = useDeskStore((s) => s.setError)
  const fileRef = useRef<HTMLInputElement>(null)
  const [adding, setAdding] = useState(false)

  const addSources = async (picked: File[]) => {
    if (!picked.length) return
    const current = useDeskStore.getState().result
    if (!current) return
    setError(null)
    setAdding(true)
    try {
      const docs = await Promise.all(
        picked.map(async (f) => ({ name: f.name, text: await f.text() })),
      )
      const merged = mergeLibrary(library, docs)
      addToLibrary(docs)
      const files = merged.map(
        (doc) => new File([doc.text], doc.name, { type: 'text/plain' }),
      )
      await runAnalysis(files, current.project.name, current.project.top_module)
    } catch {
      setError('Não foi possível ler um dos arquivos selecionados.')
    } finally {
      setAdding(false)
    }
  }

  if (!result) return null

  const errors = result.diagnostics.filter((d) => d.severity === 'error').length
  const warnings = result.diagnostics.filter((d) => d.severity === 'warning').length
  const syn = result.synthesis
  const check = result.independent_check
  const crosscheck = result.crosscheck
  const simulation = useDeskStore((s) => s.simulation)

  return (
    <div className="flex h-screen flex-col overflow-hidden bg-[#070c18]">
      <header className="flex shrink-0 items-center gap-4 border-b border-slate-800 bg-slate-950/90 px-3 py-2">
        <button
          onClick={clear}
          className="rounded border border-slate-700 px-2 py-1 font-mono text-[10px] text-slate-400 hover:border-cyan-500/50 hover:text-cyan-200"
        >
          ← projetos
        </button>

        <input
          ref={fileRef}
          type="file"
          multiple
          accept=".v,.sv,.vh,.svh"
          className="hidden"
          onChange={(e) => {
            const picked = Array.from(e.target.files ?? [])
            e.target.value = ''
            void addSources(picked)
          }}
        />
        <button
          onClick={() => fileRef.current?.click()}
          disabled={adding || loading}
          title="Adiciona arquivos à biblioteca e reanalisa o projeto inteiro"
          className="rounded border border-slate-700 px-2 py-1 font-mono text-[10px] text-slate-400 hover:border-cyan-500/50 hover:text-cyan-200 disabled:cursor-not-allowed disabled:opacity-40"
        >
          {adding || loading ? 'analisando…' : '+ arquivos'}
        </button>

        <div className="flex items-baseline gap-2">
          <span className="text-xs font-semibold tracking-wide text-slate-100">
            RTL Visualizer
          </span>
          <span className="font-mono text-[11px] text-slate-500">/</span>
          <span className="font-mono text-[11px] text-cyan-300">{result.project.name}</span>
        </div>

        <div className="ml-2 flex items-center gap-1 rounded border border-slate-800 p-0.5">
          <button
            onClick={() => setView('rtl')}
            className={`rounded px-2 py-0.5 font-mono text-[10px] ${
              view === 'rtl' ? 'bg-cyan-500/15 text-cyan-200' : 'text-slate-500 hover:text-slate-300'
            }`}
          >
            RTL
          </button>
          <button
            onClick={() => setView('synthesis')}
            disabled={!result.synthesis?.netlist?.length}
            title={result.synthesis?.netlist?.length ? 'netlist produzida pelo Yosys' : 'sem netlist'}
            className={`rounded px-2 py-0.5 font-mono text-[10px] disabled:cursor-not-allowed disabled:opacity-40 ${
              view === 'synthesis' ? 'bg-amber-500/15 text-amber-200' : 'text-slate-500 hover:text-slate-300'
            }`}
          >
            netlist
          </button>
        </div>

        <div className="flex items-center gap-1">
          {modules.map((m) => (
            <button
              key={m.name}
              onClick={() => setModule(m.name)}
              title={m.name}
              className={`rounded px-2 py-0.5 font-mono text-[10px] ${
                m.name === moduleName
                  ? 'bg-cyan-500/15 text-cyan-200'
                  : 'text-slate-500 hover:text-slate-300'
              }`}
            >
              {shortName(m.name)}
            </button>
          ))}
        </div>

        <div className="ml-auto flex items-center gap-2 font-mono text-[10px]">
          <span className="rounded border border-slate-700 px-2 py-0.5 text-slate-400">
            IR {result.ir_version}
          </span>
          {errors > 0 && (
            <span className="rounded border border-rose-500/50 bg-rose-500/10 px-2 py-0.5 text-rose-200">
              {errors} erro{errors > 1 ? 's' : ''}
            </span>
          )}
          {warnings > 0 && (
            <span className="rounded border border-amber-500/40 bg-amber-500/10 px-2 py-0.5 text-amber-200">
              {warnings} aviso{warnings > 1 ? 's' : ''}
            </span>
          )}
          <span
            className={`rounded border px-2 py-0.5 ${
              syn?.status === 'ok'
                ? 'border-emerald-500/40 text-emerald-300'
                : 'border-slate-700 text-slate-400'
            }`}
            title={syn?.message ?? undefined}
          >
            síntese: {syn?.status ?? 'n/d'}
            {syn?.status === 'ok' && syn.sandboxed ? ' · sandbox' : ''}
          </span>
          {check?.available && (
            <span
              className={`rounded border px-2 py-0.5 ${
                check.status === 'ok'
                  ? 'border-cyan-500/40 text-cyan-300'
                  : 'border-rose-500/50 bg-rose-500/10 text-rose-200'
              }`}
              title={check.message ?? undefined}
            >
              {check.tool}: {check.status}
            </span>
          )}
          {crosscheck && (
            <button
              onClick={() => setTab('crosscheck')}
              title={crosscheck.summary}
              className={`rounded border px-2 py-0.5 ${
                crosscheck.status === 'ok'
                  ? 'border-emerald-500/40 text-emerald-300'
                  : crosscheck.status === 'mismatch'
                    ? 'border-rose-500/50 bg-rose-500/10 text-rose-200'
                    : crosscheck.status === 'partial'
                      ? 'border-amber-500/40 bg-amber-500/10 text-amber-200'
                      : 'border-slate-700 text-slate-400'
              }`}
            >
              RTL×net: {crosscheck.status}
            </button>
          )}
          {!simulation && (
            <button
              onClick={() => {
                setTab('simulation')
                void runSimulation(1, 24)
              }}
              disabled={loading}
              title="Gera a forma de onda com estímulo automático (o backend precisa de simulador)"
              className="rounded border border-emerald-500/40 px-2 py-0.5 font-mono text-[10px] text-emerald-300 hover:bg-emerald-500/10 disabled:cursor-not-allowed disabled:opacity-40"
            >
              simular
            </button>
          )}
          {simulation && (
            <button
              onClick={() => setTab('simulation')}
              title={simulation.message ?? undefined}
              className={`rounded border px-2 py-0.5 ${
                simulation.status === 'ok'
                  ? 'border-emerald-500/40 bg-emerald-500/10 text-emerald-300'
                  : simulation.status === 'error'
                    ? 'border-rose-500/50 bg-rose-500/10 text-rose-200'
                    : 'border-slate-700 text-slate-400'
              }`}
            >
              sim: {simulation.status}
              {simulation.status === 'ok'
                ? ` · ${simulation.sample_times_ns.length} bordas`
                : ''}
            </button>
          )}
          <button
            onClick={() => exportJson(result, result.project.name)}
            className="rounded border border-slate-700 px-2 py-1 text-slate-300 hover:border-cyan-500/50"
          >
            exportar JSON
          </button>
        </div>
      </header>

      {error && (
        <div className="flex shrink-0 items-center gap-2 border-b border-rose-500/40 bg-rose-500/10 px-3 py-1 font-mono text-[10px] text-rose-200">
          <span className="truncate">{error}</span>
          <button
            onClick={() => setError(null)}
            className="ml-auto text-rose-300/80 hover:text-rose-100"
          >
            fechar
          </button>
        </div>
      )}

      <div className="flex min-h-0 flex-1">
        <Sidebar />
        <main className="flex min-w-0 flex-1 flex-col">
          <div className="flex min-h-0 flex-1">
            <CircuitPanel />
          </div>
          <Inspector />
        </main>
      </div>

      <footer className="flex shrink-0 items-center gap-4 border-t border-slate-800 bg-slate-950/90 px-3 py-1 font-mono text-[9px] text-slate-500">
        <span>
          {module?.name} · {module?.components.length ?? 0} componentes ·{' '}
          {module?.connections.length ?? 0} conexões
        </span>
        {view === 'rtl' ? (
          <span>
            FF RTL: {result.rtl_stats.flip_flops} · latches: {result.rtl_stats.latches}
          </span>
        ) : (
          <span className="text-amber-300/80">
            netlist Yosys: {syn?.stats.flip_flops ?? 0} FF ·{' '}
            {syn?.netlist?.reduce((n, m) => n + m.components.length, 0) ?? 0} nós ·{' '}
            {syn?.stats.multiplexers ?? 0} mux
            {syn?.sandboxed ? ' · isolada' : ''}
          </span>
        )}
        <span className="ml-auto">
          {result.project.files.length} arquivo(s) · top {result.project.top_module ?? '—'}
        </span>
      </footer>
    </div>
  )
}
