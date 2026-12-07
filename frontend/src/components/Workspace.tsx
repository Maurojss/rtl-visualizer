import { useDeskStore, currentModule } from '../store/useDeskStore'
import Sidebar from './Sidebar'
import CircuitPanel from './CircuitPanel'
import Inspector from './Inspector'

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
  const setModule = useDeskStore((s) => s.setModule)
  const clear = useDeskStore((s) => s.clear)

  if (!result) return null

  const errors = result.diagnostics.filter((d) => d.severity === 'error').length
  const warnings = result.diagnostics.filter((d) => d.severity === 'warning').length
  const syn = result.synthesis
  const check = result.independent_check

  return (
    <div className="flex h-screen flex-col overflow-hidden bg-[#070c18]">
      <header className="flex shrink-0 items-center gap-4 border-b border-slate-800 bg-slate-950/90 px-3 py-2">
        <button
          onClick={clear}
          className="rounded border border-slate-700 px-2 py-1 font-mono text-[10px] text-slate-400 hover:border-cyan-500/50 hover:text-cyan-200"
        >
          ← projetos
        </button>

        <div className="flex items-baseline gap-2">
          <span className="text-xs font-semibold tracking-wide text-slate-100">
            RTL Visualizer
          </span>
          <span className="font-mono text-[11px] text-slate-500">/</span>
          <span className="font-mono text-[11px] text-cyan-300">{result.project.name}</span>
        </div>

        <div className="ml-2 flex items-center gap-1">
          {result.modules.map((m) => (
            <button
              key={m.name}
              onClick={() => setModule(m.name)}
              className={`rounded px-2 py-0.5 font-mono text-[10px] ${
                m.name === moduleName
                  ? 'bg-cyan-500/15 text-cyan-200'
                  : 'text-slate-500 hover:text-slate-300'
              }`}
            >
              {m.name}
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
          <button
            onClick={() => exportJson(result, result.project.name)}
            className="rounded border border-slate-700 px-2 py-1 text-slate-300 hover:border-cyan-500/50"
          >
            exportar JSON
          </button>
        </div>
      </header>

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
        <span>
          FF RTL: {result.rtl_stats.flip_flops} · latches: {result.rtl_stats.latches}
        </span>
        <span className="ml-auto">
          {result.project.files.length} arquivo(s) · top {result.project.top_module ?? '—'}
        </span>
      </footer>
    </div>
  )
}
