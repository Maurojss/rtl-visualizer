import { useCallback, useRef, useState } from 'react'
import { useDeskStore } from '../store/useDeskStore'
import { runAnalysis, runExample } from '../services/runAnalysis'

function Logo() {
  return (
    <div className="flex items-center gap-3">
      <div className="flex h-9 w-9 items-center justify-center rounded-md border border-cyan-500/50 bg-cyan-500/10">
        <svg viewBox="0 0 24 24" className="h-5 w-5 text-cyan-300" fill="none" stroke="currentColor" strokeWidth="1.6">
          <rect x="3" y="4" width="7" height="7" rx="1" />
          <rect x="14" y="13" width="7" height="7" rx="1" />
          <path d="M10 7.5h4v9" />
        </svg>
      </div>
      <div>
        <div className="text-sm font-semibold tracking-wide text-slate-100">RTL Visualizer</div>
        <div className="font-mono text-[10px] uppercase tracking-[0.2em] text-slate-500">
          RTL → hardware estrutural
        </div>
      </div>
    </div>
  )
}

export default function Dashboard() {
  const { examples, health, loading, error } = useDeskStore()
  const [files, setFiles] = useState<File[]>([])
  const [projectName, setProjectName] = useState('meu_projeto')
  const [topModule, setTopModule] = useState('')
  const [dragging, setDragging] = useState(false)
  const inputRef = useRef<HTMLInputElement>(null)

  const onDrop = useCallback((event: React.DragEvent) => {
    event.preventDefault()
    setDragging(false)
    const dropped = Array.from(event.dataTransfer.files).filter((f) =>
      /\.(v|sv|vh|svh)$/i.test(f.name),
    )
    setFiles((prev) => [...prev, ...dropped])
  }, [])

  const analyse = () => {
    if (!files.length) return
    void runAnalysis(files, projectName || 'untitled', topModule || null)
  }

  return (
    <div className="min-h-full bg-[#070c18]">
      <header className="border-b border-slate-800/80 bg-slate-950/80 px-6 py-4">
        <div className="mx-auto flex max-w-6xl items-center justify-between">
          <Logo />
          <div className="flex items-center gap-3 font-mono text-[10px]">
            <span
              className={`rounded-full border px-2 py-0.5 ${
                health
                  ? 'border-emerald-500/40 text-emerald-300'
                  : 'border-slate-600 text-slate-400'
              }`}
            >
              {health ? 'API online' : 'API offline'}
            </span>
            {health && (
              <span
                className={`rounded-full border px-2 py-0.5 ${
                  health.tools.yosys.available
                    ? 'border-cyan-500/40 text-cyan-300'
                    : 'border-amber-500/30 text-amber-300/80'
                }`}
                title="A síntese só é reportada quando um sintetizador real está instalado"
              >
                yosys: {health.tools.yosys.available ? 'disponível' : 'ausente'}
              </span>
            )}
            {health && (
              <span
                className={`rounded-full border px-2 py-0.5 ${
                  health.tools.slang?.available
                    ? 'border-cyan-500/40 text-cyan-300'
                    : 'border-slate-600 text-slate-400'
                }`}
                title="Segundo parser independente: valida a sintaxe, não alimenta o IR"
              >
                slang: {health.tools.slang?.available ? 'disponível' : 'ausente'}
              </span>
            )}
          </div>
        </div>
      </header>

      <main className="mx-auto max-w-6xl px-6 py-10">
        <section className="mb-10">
          <h1 className="text-2xl font-semibold text-slate-100">
            Envie seu RTL. Veja o hardware que ele descreve.
          </h1>
          <p className="mt-2 max-w-2xl text-sm text-slate-400">
            Verilog e SystemVerilog são analisados sintaticamente e elaborados em
            registradores, operadores combinacionais e rede de conexões. Quando não há
            sintetizador instalado, o relatório diz isso — nenhum número é inventado.
          </p>
        </section>

        <div className="grid gap-6 lg:grid-cols-[1.15fr_0.85fr]">
          <section
            onDragOver={(e) => {
              e.preventDefault()
              setDragging(true)
            }}
            onDragLeave={() => setDragging(false)}
            onDrop={onDrop}
            className={`rounded-lg border-2 border-dashed p-6 transition ${
              dragging
                ? 'border-cyan-400/70 bg-cyan-500/5'
                : 'border-slate-700 bg-slate-900/40'
            }`}
          >
            <div className="mb-4 flex items-center justify-between">
              <h2 className="text-sm font-semibold uppercase tracking-wider text-slate-300">
                Novo projeto
              </h2>
              <span className="font-mono text-[10px] text-slate-500">.v .sv .vh .svh</span>
            </div>

            <button
              type="button"
              onClick={() => inputRef.current?.click()}
              className="w-full rounded-md border border-slate-700 bg-slate-950/60 px-4 py-8 text-center hover:border-cyan-500/50"
            >
              <div className="text-sm text-slate-300">Arraste arquivos RTL ou clique para selecionar</div>
              <div className="mt-1 font-mono text-[10px] text-slate-500">
                módulos relacionados podem ser enviados juntos
              </div>
            </button>
            <input
              ref={inputRef}
              type="file"
              multiple
              accept=".v,.sv,.vh,.svh"
              className="hidden"
              onChange={(e) =>
                setFiles((prev) => [...prev, ...Array.from(e.target.files ?? [])])
              }
            />

            {files.length > 0 && (
              <ul className="mt-4 space-y-1 font-mono text-[11px]">
                {files.map((f, i) => (
                  <li
                    key={`${f.name}-${i}`}
                    className="flex items-center justify-between rounded border border-slate-800 bg-slate-950/60 px-2 py-1"
                  >
                    <span className="truncate text-slate-300">{f.name}</span>
                    <button
                      className="text-slate-500 hover:text-rose-300"
                      onClick={() => setFiles((prev) => prev.filter((_, j) => j !== i))}
                    >
                      remover
                    </button>
                  </li>
                ))}
              </ul>
            )}

            <div className="mt-5 grid gap-3 sm:grid-cols-2">
              <label className="text-[11px] text-slate-400">
                Nome do projeto
                <input
                  value={projectName}
                  onChange={(e) => setProjectName(e.target.value)}
                  className="mt-1 w-full rounded border border-slate-700 bg-slate-950 px-2 py-1.5 font-mono text-xs text-slate-200 outline-none focus:border-cyan-500/60"
                />
              </label>
              <label className="text-[11px] text-slate-400">
                Módulo top (opcional)
                <input
                  value={topModule}
                  onChange={(e) => setTopModule(e.target.value)}
                  placeholder="detectado automaticamente"
                  className="mt-1 w-full rounded border border-slate-700 bg-slate-950 px-2 py-1.5 font-mono text-xs text-slate-200 outline-none focus:border-cyan-500/60"
                />
              </label>
            </div>

            <button
              disabled={!files.length || loading}
              onClick={analyse}
              className="mt-5 w-full rounded-md bg-cyan-600 px-4 py-2 text-sm font-semibold text-slate-950 transition hover:bg-cyan-500 disabled:cursor-not-allowed disabled:bg-slate-700 disabled:text-slate-400"
            >
              {loading ? 'Analisando…' : 'Analisar RTL'}
            </button>

            {error && (
              <div className="mt-4 rounded border border-rose-500/40 bg-rose-500/10 px-3 py-2 text-xs text-rose-200">
                {error}
              </div>
            )}
          </section>

          <section>
            <h2 className="mb-3 text-sm font-semibold uppercase tracking-wider text-slate-300">
              Exemplos de referência
            </h2>
            <div className="grid gap-2">
              {examples.map((ex) => (
                <button
                  key={ex.name}
                  onClick={() => void runExample(ex.name)}
                  className="group rounded-md border border-slate-800 bg-slate-900/50 px-3 py-2 text-left hover:border-cyan-500/40"
                >
                  <div className="flex items-center justify-between">
                    <span className="font-mono text-xs text-cyan-300">{ex.name}</span>
                    <span className="font-mono text-[9px] text-slate-500">
                      {ex.files.length} arq.
                    </span>
                  </div>
                  <p className="mt-0.5 line-clamp-2 text-[11px] text-slate-400">
                    {ex.description ?? '—'}
                  </p>
                </button>
              ))}
            </div>
            {health && (
              <p className="mt-4 font-mono text-[10px] leading-relaxed text-slate-500">
                limites: {Math.round(health.limits.max_file_bytes / 1024)} KiB/arquivo ·{' '}
                {health.limits.max_files} arquivos · {health.limits.max_modules} módulos
              </p>
            )}
          </section>
        </div>
      </main>
    </div>
  )
}
