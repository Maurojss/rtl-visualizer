import { useState } from 'react'
import { useDeskStore, currentModule } from '../store/useDeskStore'

export default function Sidebar() {
  const result = useDeskStore((s) => s.result)
  const module = useDeskStore(currentModule)
  const files = useDeskStore((s) => s.files)
  const activeFile = useDeskStore((s) => s.activeFile)
  const setActiveFile = useDeskStore((s) => s.setActiveFile)
  const setModule = useDeskStore((s) => s.setModule)
  const select = useDeskStore((s) => s.select)
  const setTab = useDeskStore((s) => s.setTab)
  const [query, setQuery] = useState('')

  if (!result || !module) return null

  const needle = query.trim().toLowerCase()
  const shownFiles = needle
    ? files.filter((f) => f.name.toLowerCase().includes(needle))
    : files
  const shownModules = needle
    ? result.modules.filter((m) => m.name.toLowerCase().includes(needle))
    : result.modules

  return (
    <aside className="flex w-60 shrink-0 flex-col border-r border-slate-800 bg-slate-950/60">
      <div className="border-b border-slate-800 px-3 py-2">
        <div className="flex items-center gap-1">
          <input
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            placeholder="buscar arquivo ou módulo…"
            aria-label="buscar arquivo ou módulo"
            className="min-w-0 flex-1 rounded border border-slate-800 bg-slate-900/60 px-2 py-1 font-mono text-[10px] text-slate-200 placeholder:text-slate-600 focus:border-cyan-500/50 focus:outline-none"
          />
          {query && (
            <button
              onClick={() => setQuery('')}
              title="limpar busca"
              className="rounded border border-slate-800 px-1.5 py-1 font-mono text-[10px] text-slate-500 hover:text-cyan-200"
            >
              ×
            </button>
          )}
        </div>
      </div>
      <div className="border-b border-slate-800 px-3 py-2">
        <h2 className="font-mono text-[10px] uppercase tracking-[0.18em] text-slate-500">
          Arquivos
        </h2>
        <ul className="mt-2 space-y-0.5">
          {shownFiles.map((f) => (
            <li key={f.name}>
              <button
                onClick={() => {
                  setActiveFile(f.name)
                  setTab('source')
                }}
                className={`w-full truncate rounded px-2 py-1 text-left font-mono text-[11px] ${
                  activeFile === f.name
                    ? 'bg-slate-800 text-cyan-200'
                    : 'text-slate-400 hover:bg-slate-900'
                }`}
              >
                {f.name}
              </button>
            </li>
          ))}
          {!shownFiles.length && (
            <li className="px-2 py-1 font-mono text-[10px] text-slate-600">
              nenhum arquivo
            </li>
          )}
        </ul>
      </div>

      <div className="border-b border-slate-800 px-3 py-2">
        <h2 className="font-mono text-[10px] uppercase tracking-[0.18em] text-slate-500">
          Módulos
        </h2>
        <ul className="mt-2 space-y-0.5">
          {shownModules.map((m) => (
            <li key={m.name}>
              <button
                onClick={() => setModule(m.name)}
                className={`flex w-full items-center justify-between rounded px-2 py-1 text-left font-mono text-[11px] ${
                  module.name === m.name
                    ? 'bg-slate-800 text-cyan-200'
                    : 'text-slate-400 hover:bg-slate-900'
                }`}
              >
                <span className="truncate">{m.name}</span>
                <span className="text-[9px] text-slate-500">{m.registers.length}R</span>
              </button>
            </li>
          ))}
          {!shownModules.length && (
            <li className="px-2 py-1 font-mono text-[10px] text-slate-600">
              nenhum módulo
            </li>
          )}
        </ul>
      </div>

      <div className="flex-1 overflow-y-auto px-3 py-2">
        <h2 className="font-mono text-[10px] uppercase tracking-[0.18em] text-slate-500">
          Registradores
        </h2>
        <ul className="mt-2 space-y-0.5">
          {module.registers.map((r) => {
            const comp = module.components.find((c) => c.id === r.id)
            return (
              <li key={r.id}>
                <button
                  onClick={() => {
                    if (comp) {
                      select(comp)
                      setTab('properties')
                    }
                  }}
                  className="flex w-full items-center justify-between rounded px-2 py-1 text-left font-mono text-[11px] text-slate-400 hover:bg-slate-900"
                >
                  <span className="truncate">{r.name}</span>
                  <span className="text-[9px] text-cyan-300/80">
                    {r.width}b {r.ff_type}
                  </span>
                </button>
              </li>
            )
          })}
          {module.registers.length === 0 && (
            <li className="px-2 py-1 text-[10px] text-slate-600">
              nenhum registrador neste módulo
            </li>
          )}
        </ul>
      </div>

      <div className="border-t border-slate-800 px-3 py-2 font-mono text-[9px] leading-relaxed text-slate-600">
        <div>IR v{result.ir_version}</div>
        <div>
          {module.components.length} componentes · {module.connections.length} conexões
        </div>
      </div>
    </aside>
  )
}
