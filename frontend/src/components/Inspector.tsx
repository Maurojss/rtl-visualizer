import { useEffect, useRef, useState } from 'react'
import type { CrossCheckItem, Diagnostic, WaveSignal } from '../types/ir'
import { csvTable, formatValue, valueAt } from '../circuit/wave'
import { inspectorHeight } from '../circuit/panel'
import Waveform from './Waveform'
import { stashWave } from '../pages/WavePage'
import { runSimulation } from '../services/runAnalysis'
import { currentModule, useDeskStore, type InspectorTab } from '../store/useDeskStore'

const TABS: { id: InspectorTab; label: string }[] = [
  { id: 'properties', label: 'Propriedades' },
  { id: 'registers', label: 'Registradores' },
  { id: 'signals', label: 'Sinais' },
  { id: 'source', label: 'Código' },
  { id: 'diagnostics', label: 'Diagnósticos' },
  { id: 'stats', label: 'Relatório' },
  { id: 'crosscheck', label: 'RTL × netlist' },
  { id: 'simulation', label: 'Simulação' },
]

function severityClass(severity: string): string {
  if (severity === 'error') return 'border-rose-500/50 bg-rose-500/10 text-rose-200'
  if (severity === 'warning') return 'border-amber-500/40 bg-amber-500/10 text-amber-200'
  return 'border-sky-500/40 bg-sky-500/10 text-sky-200'
}

function Kv({ label, value }: { label: string; value: React.ReactNode }) {
  return (
    <div className="flex items-baseline justify-between gap-3 border-b border-slate-800/70 py-1">
      <span className="text-[10px] uppercase tracking-wider text-slate-500">{label}</span>
      <span className="text-right font-mono text-[11px] text-slate-200">{value}</span>
    </div>
  )
}

function Properties() {
  const module = useDeskStore(currentModule)
  const selected = useDeskStore((s) => s.selected)
  const toggleExpanded = useDeskStore((s) => s.toggleExpanded)
  const expanded = useDeskStore((s) => s.expandedRegisters)

  if (!module) return null
  if (!selected) {
    return (
      <div className="p-4 text-xs text-slate-400">
        <p className="mb-3">
          Clique em um componente do circuito para inspecionar suas propriedades.
        </p>
        <Kv label="módulo" value={module.name} />
        <Kv label="componentes" value={module.components.length} />
        <Kv label="conexões" value={module.connections.length} />
        <Kv label="registradores" value={module.registers.length} />
        <Kv label="portas" value={module.ports.length} />
        {Object.entries(module.parameters).length > 0 && (
          <Kv
            label="parâmetros"
            value={Object.entries(module.parameters)
              .map(([k, v]) => `${k}=${v}`)
              .join(', ')}
          />
        )}
      </div>
    )
  }

  const register = module.registers.find((r) => r.id === selected.id)

  return (
    <div className="p-4">
      <div className="mb-3 flex items-center justify-between">
        <h3 className="font-mono text-sm text-cyan-200">{selected.name}</h3>
        <span className="rounded border border-slate-700 px-1.5 py-0.5 font-mono text-[9px] uppercase text-slate-400">
          {selected.kind}
        </span>
      </div>

      <Kv label="id" value={selected.id} />
      <Kv label="largura" value={`${selected.width} bit${selected.width > 1 ? 's' : ''}`} />
      <Kv label="origem" value={selected.provenance} />
      {selected.source && (
        <Kv label="código" value={`${selected.source.file}:${selected.source.line ?? '?'}`} />
      )}

      {register && (
        <>
          <Kv label="tipo FF" value={register.ff_type} />
          <Kv label="clock" value={register.clock ? `${register.clock} (${register.clock_edge})` : '—'} />
          <Kv
            label="reset"
            value={
              register.reset
                ? `${register.reset.signal} · ${register.reset.type} · ${register.reset.polarity}${
                    register.reset.value ? ` → ${register.reset.value}` : ''
                  }`
                : 'não possui'
            }
          />
          <Kv label="enable" value={register.enable?.signal ?? 'não possui'} />
          <Kv label="condição" value={register.update_condition ?? '—'} />
          {register.width > 1 && (
            <button
              onClick={() => toggleExpanded(selected.id)}
              className="mt-3 w-full rounded border border-cyan-600/50 bg-cyan-500/10 px-2 py-1 font-mono text-[10px] text-cyan-200 hover:bg-cyan-500/20"
            >
              {expanded.has(selected.id)
                ? 'recolher banco de flip-flops'
                : `expandir em ${register.width} flip-flops`}
            </button>
          )}
        </>
      )}

      <h4 className="mt-4 font-mono text-[10px] uppercase tracking-wider text-slate-500">
        pinos
      </h4>
      <table className="mt-1 w-full font-mono text-[10px]">
        <tbody>
          {selected.ports.map((p) => (
            <tr key={p.name} className="border-b border-slate-800/70">
              <td className="py-1 text-slate-300">{p.name}</td>
              <td className="py-1 text-right text-slate-500">{p.direction}</td>
              <td className="py-1 text-right text-slate-400">{p.width}b</td>
            </tr>
          ))}
        </tbody>
      </table>

      {Object.keys(selected.props).length > 0 && (
        <>
          <h4 className="mt-4 font-mono text-[10px] uppercase tracking-wider text-slate-500">
            metadados
          </h4>
          <pre className="mt-1 max-h-40 overflow-auto rounded border border-slate-800 bg-slate-950 p-2 font-mono text-[10px] text-slate-400">
            {JSON.stringify(selected.props, null, 2)}
          </pre>
        </>
      )}
    </div>
  )
}

function Registers() {
  const module = useDeskStore(currentModule)
  const select = useDeskStore((s) => s.select)
  const setTab = useDeskStore((s) => s.setTab)
  if (!module) return null

  if (!module.registers.length) {
    return (
      <div className="p-4 text-xs text-slate-400">
        Nenhum registrador inferido neste módulo (apenas lógica combinacional).
      </div>
    )
  }

  return (
    <div className="overflow-auto p-3">
      <table className="w-full border-collapse font-mono text-[11px]">
        <thead>
          <tr className="text-left text-[9px] uppercase tracking-wider text-slate-500">
            <th className="border-b border-slate-800 px-2 py-1">Registrador</th>
            <th className="border-b border-slate-800 px-2 py-1 text-right">Bits</th>
            <th className="border-b border-slate-800 px-2 py-1">Clock</th>
            <th className="border-b border-slate-800 px-2 py-1">Reset</th>
            <th className="border-b border-slate-800 px-2 py-1">Enable</th>
            <th className="border-b border-slate-800 px-2 py-1">Tipo</th>
          </tr>
        </thead>
        <tbody>
          {module.registers.map((r) => (
            <tr
              key={r.id}
              onClick={() => {
                const comp = module.components.find((c) => c.id === r.id)
                if (comp) {
                  select(comp)
                  setTab('properties')
                }
              }}
              className="cursor-pointer hover:bg-slate-900"
            >
              <td className="border-b border-slate-800/60 px-2 py-1 text-cyan-200">{r.name}</td>
              <td className="border-b border-slate-800/60 px-2 py-1 text-right text-slate-300">
                {r.width}
              </td>
              <td className="border-b border-slate-800/60 px-2 py-1 text-slate-400">
                {r.clock ? `${r.clock} ${r.clock_edge === 'negedge' ? '↓' : '↑'}` : '—'}
              </td>
              <td className="border-b border-slate-800/60 px-2 py-1 text-slate-400">
                {r.reset ? `${r.reset.signal} (${r.reset.type === 'asynchronous' ? 'async' : 'sync'} ${
                  r.reset.polarity === 'negative' ? '↓' : '↑'
                })` : '—'}
              </td>
              <td className="border-b border-slate-800/60 px-2 py-1 text-slate-400">
                {r.enable?.signal ?? '—'}
              </td>
              <td className="border-b border-slate-800/60 px-2 py-1 text-slate-300">{r.ff_type}</td>
            </tr>
          ))}
        </tbody>
      </table>
      <p className="mt-2 text-[10px] text-slate-500">
        Classificação derivada da elaboração estrutural do RTL (não de mapeamento
        tecnológico).
      </p>
    </div>
  )
}

function Signals() {
  const module = useDeskStore(currentModule)
  if (!module) return null
  return (
    <div className="overflow-auto p-3">
      <table className="w-full border-collapse font-mono text-[11px]">
        <thead>
          <tr className="text-left text-[9px] uppercase tracking-wider text-slate-500">
            <th className="border-b border-slate-800 px-2 py-1">Sinal</th>
            <th className="border-b border-slate-800 px-2 py-1">Tipo</th>
            <th className="border-b border-slate-800 px-2 py-1 text-right">Bits</th>
            <th className="border-b border-slate-800 px-2 py-1">Arquivo</th>
          </tr>
        </thead>
        <tbody>
          {module.signals.map((s) => (
            <tr key={s.id}>
              <td className="border-b border-slate-800/60 px-2 py-1 text-slate-200">{s.name}</td>
              <td className="border-b border-slate-800/60 px-2 py-1 text-slate-500">{s.kind}</td>
              <td className="border-b border-slate-800/60 px-2 py-1 text-right text-slate-300">
                {s.width}
              </td>
              <td className="border-b border-slate-800/60 px-2 py-1 text-slate-500">
                {s.source ? `${s.source.file}:${s.source.line ?? '?'}` : '—'}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

function Source() {
  const files = useDeskStore((s) => s.files)
  const activeFile = useDeskStore((s) => s.activeFile)
  const setActiveFile = useDeskStore((s) => s.setActiveFile)
  const selected = useDeskStore((s) => s.selected)
  const focus = useDeskStore((s) => s.focusLine)
  const file = files.find((f) => f.name === activeFile) ?? files[0]

  const focusHere = focus && file && focus.file === file.name ? focus.line : null
  const targetRef = useRef<HTMLDivElement>(null)

  useEffect(() => {
    if (focusHere !== null) targetRef.current?.scrollIntoView({ block: 'center' })
  }, [focusHere, file?.name])

  if (!file) return <div className="p-4 text-xs text-slate-500">Sem código carregado.</div>

  const highlight =
    selected?.source && selected.source.file === file.name ? selected.source.line : focusHere

  return (
    <div className="flex h-full flex-col">
      <div className="flex gap-1 border-b border-slate-800 px-2 py-1">
        {files.map((f) => (
          <button
            key={f.name}
            onClick={() => setActiveFile(f.name)}
            className={`rounded px-2 py-0.5 font-mono text-[10px] ${
              f.name === file.name ? 'bg-slate-800 text-cyan-200' : 'text-slate-500'
            }`}
          >
            {f.name}
          </button>
        ))}
      </div>
      <div className="flex-1 overflow-auto">
        <pre className="font-mono text-[11px] leading-5">
          {file.text.split('\n').map((line, i) => (
            <div
              key={i}
              ref={i + 1 === focusHere ? targetRef : undefined}
              className={`flex ${highlight === i + 1 ? 'bg-cyan-500/10' : ''} ${
                i + 1 === focusHere ? 'ring-1 ring-inset ring-cyan-500/30' : ''
              }`}
            >
              <span className="w-12 shrink-0 select-none pr-3 text-right text-slate-600">
                {i + 1}
              </span>
              <code className="whitespace-pre text-slate-300">{line || ' '}</code>
            </div>
          ))}
        </pre>
      </div>
    </div>
  )
}

function Diagnostics() {
  const result = useDeskStore((s) => s.result)
  const setActiveFile = useDeskStore((s) => s.setActiveFile)
  const setFocusLine = useDeskStore((s) => s.setFocusLine)
  const setTab = useDeskStore((s) => s.setTab)
  if (!result) return null
  const all: Diagnostic[] = [
    ...result.diagnostics,
    ...result.modules.flatMap((m) => m.diagnostics),
  ]
  if (!all.length) {
    return <div className="p-4 text-xs text-emerald-300">Nenhum diagnóstico. Design limpo.</div>
  }

  const jump = (d: Diagnostic) => {
    if (!d.file || !d.line) return
    setActiveFile(d.file)
    setFocusLine({ file: d.file, line: d.line })
    setTab('source')
  }

  return (
    <div className="flex h-full flex-col">
      <p className="shrink-0 border-b border-slate-800 px-3 py-1.5 font-mono text-[10px] text-slate-500">
        {all.length} diagnóstico(s) · clique num item com arquivo:linha para abrir o
        código naquele ponto
      </p>
      <ul className="space-y-1 overflow-auto p-3">
        {all.map((d, i) => {
          const canJump = Boolean(d.file && d.line)
          const body = (
            <>
              <div className="flex items-center gap-2">
                <span className="uppercase">{d.severity}</span>
                <span className="opacity-70">{d.code}</span>
                {d.file && (
                  <span className="ml-auto opacity-70">
                    {d.file}:{d.line ?? '?'}
                    {canJump ? ' ↗' : ''}
                  </span>
                )}
              </div>
              <div className="mt-0.5 whitespace-pre-wrap opacity-90">{d.message}</div>
            </>
          )
          return (
            <li key={`${d.code}-${i}`}>
              {canJump ? (
                <button
                  onClick={() => jump(d)}
                  title={`abrir ${d.file}:${d.line}`}
                  className={`w-full rounded border px-2 py-1 text-left font-mono text-[10px] hover:brightness-125 ${severityClass(d.severity)}`}
                >
                  {body}
                </button>
              ) : (
                <div
                  className={`rounded border px-2 py-1 font-mono text-[10px] ${severityClass(d.severity)}`}
                >
                  {body}
                </div>
              )}
            </li>
          )
        })}
      </ul>
    </div>
  )
}

const CROSSCHECK_STYLE: Record<string, string> = {
  ok: 'border-emerald-500/40 bg-emerald-500/10 text-emerald-300',
  mismatch: 'border-rose-500/50 bg-rose-500/10 text-rose-200',
  partial: 'border-amber-500/40 bg-amber-500/10 text-amber-200',
  unavailable: 'border-slate-700 bg-slate-900/60 text-slate-400',
}

const ITEM_SYMBOL: Record<CrossCheckItem['status'], string> = {
  ok: '✓',
  mismatch: '≠',
  info: 'i',
  skipped: '–',
}

const ITEM_COLOR: Record<CrossCheckItem['status'], string> = {
  ok: 'text-emerald-400',
  mismatch: 'text-rose-400',
  info: 'text-sky-400',
  skipped: 'text-slate-500',
}

function CrossCheck() {
  const result = useDeskStore((s) => s.result)
  const check = result?.crosscheck
  if (!check) {
    return (
      <div className="p-4 text-xs text-slate-400">
        Comparação não executada. Ela existe quando a análise roda com síntese
        disponível.
      </div>
    )
  }

  const groups = new Map<string, CrossCheckItem[]>()
  for (const item of check.items) {
    const list = groups.get(item.module) ?? []
    list.push(item)
    groups.set(item.module, list)
  }

  return (
    <div className="overflow-auto p-3">
      <div className="mb-3 flex flex-wrap items-center gap-2">
        <span
          className={`rounded border px-2 py-0.5 font-mono text-[10px] uppercase tracking-wider ${
            CROSSCHECK_STYLE[check.status] ?? CROSSCHECK_STYLE.unavailable
          }`}
        >
          comparação: {check.status}
        </span>
        <span className="text-[11px] text-slate-300">{check.summary}</span>
      </div>

      {check.status === 'unavailable' ? (
        <div className="rounded border border-slate-800 bg-slate-950/70 px-3 py-2 text-[11px] text-slate-400">
          Sem netlist para comparar. O restante do relatório continua válido.
        </div>
      ) : (
        <div className="space-y-4">
          {[...groups.entries()].map(([module, items]) => (
            <section key={module}>
              <h3 className="mb-1 font-mono text-[10px] uppercase tracking-wider text-slate-400">
                módulo {module}
              </h3>
              <div className="grid grid-cols-[1fr_92px_92px_20px] gap-2 border-b border-slate-700 pb-1 font-mono text-[9px] uppercase tracking-wider text-slate-500">
                <span>invariante</span>
                <span className="text-right">RTL</span>
                <span className="text-right">netlist</span>
                <span />
              </div>
              {items.map((item) => (
                <div
                  key={`${module}.${item.check}`}
                  className="border-b border-slate-800/60 py-1.5"
                >
                  <div className="grid grid-cols-[1fr_92px_92px_20px] items-baseline gap-2">
                    <span className="text-[11px] text-slate-300">{item.label}</span>
                    <span className="text-right font-mono text-[11px] text-cyan-200">
                      {item.rtl ?? '—'}
                    </span>
                    <span className="text-right font-mono text-[11px] text-amber-200">
                      {item.netlist ?? '—'}
                    </span>
                    <span
                      className={`text-center font-mono text-xs ${ITEM_COLOR[item.status]}`}
                      title={item.status}
                    >
                      {ITEM_SYMBOL[item.status]}
                    </span>
                  </div>
                  {item.detail && (
                    <div className="mt-0.5 whitespace-pre-wrap text-[10px] leading-snug text-slate-500">
                      {item.detail}
                    </div>
                  )}
                </div>
              ))}
            </section>
          ))}
        </div>
      )}

      {check.diagnostics.length > 0 && (
        <div className="mt-4">
          <h3 className="mb-1 font-mono text-[10px] uppercase tracking-wider text-rose-300">
            divergências
          </h3>
          <ul className="space-y-1">
            {check.diagnostics.map((d, index) => (
              <li
                key={`${d.code}.${index}`}
                className="rounded border border-rose-500/40 bg-rose-500/5 px-2 py-1 text-[10px] text-rose-100"
              >
                <span className="font-mono opacity-70">{d.code}</span>{' '}
                {d.message}
              </li>
            ))}
          </ul>
        </div>
      )}

      <p className="mt-4 text-[10px] leading-relaxed text-slate-500">
        Checagens estritas: presença do módulo, portas (nome/direção/largura),
        bits de flip-flop e latch, larguras de registrador e instâncias. Muxes
        aparecem apenas como informação: o Yosys pode absorver um mux de enable
        ou fundir muxes equivalentes sem que isso seja um erro.
      </p>
    </div>
  )
}

const ROLE_STYLE: Record<WaveSignal['role'], string> = {
  clock: 'text-cyan-300',
  reset: 'text-rose-300',
  enable: 'text-amber-300',
  input: 'text-slate-300',
  output: 'text-emerald-300',
  internal: 'text-violet-300',
}

function simulandoLabel(simulating: boolean, idle: string): string {
  return simulating ? 'simulando…' : idle
}

const MIN_CYCLES = 2
const MAX_CYCLES = 128

function Simulation() {
  const simulation = useDeskStore((s) => s.simulation)
  const simulating = useDeskStore((s) => s.simulating)
  const result = useDeskStore((s) => s.result)
  const health = useDeskStore((s) => s.health)
  const setError = useDeskStore((s) => s.setError)
  const cursorNs = useDeskStore((s) => s.cursorNs)
  const setCursorNs = useDeskStore((s) => s.setCursorNs)
  const [mode, setMode] = useState<'wave' | 'table'>('wave')
  const [copyState, setCopyState] = useState<'idle' | 'ok' | 'fail'>('idle')
  const [cycles, setCycles] = useState(simulation?.cycles || 24)
  const [seed, setSeed] = useState(simulation?.seed ?? 1)

  // A finished run is the truth: the inputs reflect what was actually simulated.
  useEffect(() => {
    if (!simulation) return
    if (simulation.cycles) setCycles(simulation.cycles)
    setSeed(simulation.seed)
  }, [simulation])

  if (!result) return null

  const start = (nextSeed = seed, nextCycles = cycles) => {
    void runSimulation(
      Math.max(0, Math.min(2 ** 31 - 1, Math.trunc(nextSeed) || 0)),
      Math.max(MIN_CYCLES, Math.min(MAX_CYCLES, Math.trunc(nextCycles) || 24)),
    )
  }

  const copyTestbench = async () => {
    if (!simulation?.testbench) return
    try {
      await navigator.clipboard.writeText(simulation.testbench)
      setCopyState('ok')
    } catch {
      // Insecure origin or denied permission: say so instead of pretending.
      setCopyState('fail')
    }
    window.setTimeout(() => setCopyState('idle'), 1600)
  }

  const downloadCsv = () => {
    const csv = csvTable(simulation as NonNullable<typeof simulation>)
    const blob = new Blob([csv], { type: 'text/csv;charset=utf-8' })
    const url = URL.createObjectURL(blob)
    const link = document.createElement('a')
    link.href = url
    link.download = `${simulation?.module ?? 'sim'}-seed${simulation?.seed ?? 0}-${simulation?.cycles ?? 0}c.csv`
    link.click()
    URL.revokeObjectURL(url)
  }

  const openWaveTab = () => {
    if (!simulation) return
    if (!stashWave(simulation)) {
      setError(
        'Não foi possível guardar a onda para a nova aba (armazenamento cheio ou desativado).',
      )
      return
    }
    // An anchor click is user-initiated navigation, so pop-up blockers leave it
    // alone, unlike window.open with a feature string.
    const url = new URL(window.location.href)
    url.search = '?wave=1'
    const link = document.createElement('a')
    link.href = url.toString()
    link.target = '_blank'
    link.rel = 'noopener'
    link.click()
  }

  if (!simulation) {
    const simTool = health?.tools.simulation
    return (
      <div className="p-4">
        <p className="max-w-3xl text-[11px] leading-relaxed text-slate-400">
          A simulação usa o <span className="text-slate-200">Icarus Verilog</span> (num
          container isolado quando a imagem está disponível) para gerar uma forma de
          onda real. O estímulo é automático: clock de 10 ns, dois ciclos de reset e
          entradas pseudoaleatórias com semente fixa. Ele{' '}
          <span className="text-slate-200">não conhece o protocolo</span> do seu
          circuito — um handshake ou uma memória inicializada precisariam de um
          testbench escrito à mão.
        </p>
        {simTool && !simTool.available && (
          <p className="mt-2 max-w-3xl rounded border border-amber-500/30 bg-amber-500/10 px-3 py-2 text-[11px] leading-relaxed text-amber-200">
            O backend está sem simulador.{' '}
            {simTool.local_binary
              ? `Icarus existe em ${simTool.local_binary}, mas executá-lo fora de container é bloqueado pela política — suba com RTLV_ALLOW_UNSANDBOXED_SIMULATION=1 em host confiável ou com a imagem ${simTool.image ?? 'rtlv-sim'}.`
              : `Icarus não está instalado e a imagem ${simTool.image ?? 'rtlv-sim'} não está disponível.`}{' '}
            Sem isso a simulação fica <span className="text-amber-100">unavailable</span> e
            não há onda.
          </p>
        )}
        <div className="mt-3 flex flex-wrap items-center gap-2 font-mono text-[10px] text-slate-500">
          <label className="flex items-center gap-1">
            ciclos
            <input
              type="number"
              min={MIN_CYCLES}
              max={MAX_CYCLES}
              value={cycles}
              onChange={(event) => setCycles(Number(event.target.value))}
              className="w-14 rounded border border-slate-700 bg-slate-950 px-1 py-0.5 text-slate-200 outline-none focus:border-cyan-500/50"
            />
          </label>
          <label className="flex items-center gap-1">
            semente
            <input
              type="number"
              min={0}
              value={seed}
              onChange={(event) => setSeed(Number(event.target.value))}
              className="w-20 rounded border border-slate-700 bg-slate-950 px-1 py-0.5 text-slate-200 outline-none focus:border-cyan-500/50"
            />
          </label>
          <button
            onClick={() => start()}
            disabled={simulating}
            className="rounded border border-emerald-500/50 bg-emerald-500/10 px-3 py-1 text-emerald-200 disabled:cursor-wait disabled:opacity-50"
          >
            {simulandoLabel(simulating, 'simular agora')}
          </button>
        </div>
      </div>
    )
  }

  const statusStyle =
    simulation.status === 'ok'
      ? 'border-emerald-500/40 bg-emerald-500/10 text-emerald-300'
      : simulation.status === 'unavailable'
        ? 'border-slate-700 bg-slate-900/60 text-slate-400'
        : 'border-rose-500/50 bg-rose-500/10 text-rose-200'

  return (
    <div className="flex h-full min-h-0 flex-col p-3">
      <div className="mb-2 flex flex-wrap items-center gap-2">
        <span
          className={`rounded border px-2 py-0.5 font-mono text-[10px] uppercase tracking-wider ${statusStyle}`}
        >
          simulação: {simulation.status}
        </span>
        {simulation.status === 'ok' && (
          <>
            <span className="font-mono text-[10px] text-slate-400">
              {simulation.tool}
              {simulation.version ? ` · ${simulation.version}` : ''}
              {simulation.sandboxed ? ' · sandbox' : ''}
            </span>
            <span className="font-mono text-[10px] text-slate-500">
              {simulation.sample_times_ns.length} bordas · {simulation.simulated_ns} ns
              entre bordas · seed {simulation.seed}
            </span>
          </>
        )}
        <div className="ml-auto flex items-center gap-2">
          {simulation.status === 'ok' && (
            <>
              <div className="flex items-center gap-0.5 rounded border border-slate-800 p-0.5 font-mono text-[10px]">
                <button
                  onClick={() => setMode('wave')}
                  aria-pressed={mode === 'wave'}
                  className={`rounded px-2 py-0.5 ${
                    mode === 'wave'
                      ? 'bg-cyan-500/15 text-cyan-200'
                      : 'text-slate-500 hover:text-slate-300'
                  }`}
                >
                  onda
                </button>
                <button
                  onClick={() => setMode('table')}
                  aria-pressed={mode === 'table'}
                  className={`rounded px-2 py-0.5 ${
                    mode === 'table'
                      ? 'bg-cyan-500/15 text-cyan-200'
                      : 'text-slate-500 hover:text-slate-300'
                  }`}
                >
                  tabela
                </button>
              </div>
              <button
                onClick={downloadCsv}
                title="baixar a tabela por borda em CSV"
                className="rounded border border-slate-700 px-2 py-0.5 font-mono text-[10px] text-slate-400 hover:border-cyan-500/50 hover:text-cyan-200"
              >
                CSV
              </button>
              <button
                onClick={openWaveTab}
                title="Abre esta onda numa aba inteira do navegador, só para ela"
                className="rounded border border-cyan-500/50 bg-cyan-500/10 px-2 py-0.5 font-mono text-[10px] text-cyan-200 hover:bg-cyan-500/15"
              >
                abrir em nova aba
              </button>
            </>
          )}
          <button
            onClick={() => start(seed + 1)}
            disabled={simulating}
            className="rounded border border-slate-700 px-2 py-0.5 font-mono text-[10px] text-slate-400 hover:border-emerald-500/50 hover:text-emerald-200 disabled:cursor-wait disabled:opacity-50"
          >
            {simulandoLabel(simulating, 'outra seed')}
          </button>
        </div>
      </div>

      <div className="mb-2 flex flex-wrap items-center gap-2 font-mono text-[10px] text-slate-500">
        <label className="flex items-center gap-1">
          ciclos
          <input
            type="number"
            min={MIN_CYCLES}
            max={MAX_CYCLES}
            value={cycles}
            onChange={(event) => setCycles(Number(event.target.value))}
            className="w-14 rounded border border-slate-700 bg-slate-950 px-1 py-0.5 text-slate-200 outline-none focus:border-cyan-500/50"
          />
        </label>
        <label className="flex items-center gap-1">
          semente
          <input
            type="number"
            min={0}
            value={seed}
            onChange={(event) => setSeed(Number(event.target.value))}
            className="w-20 rounded border border-slate-700 bg-slate-950 px-1 py-0.5 text-slate-200 outline-none focus:border-cyan-500/50"
          />
        </label>
        <button
          onClick={() => start()}
          disabled={simulating}
          className="rounded border border-emerald-500/50 bg-emerald-500/10 px-2 py-0.5 text-emerald-200 hover:bg-emerald-500/15 disabled:cursor-wait disabled:opacity-50"
        >
          {simulandoLabel(simulating, 'simular')}
        </button>
        <span className="text-slate-600">
          {MIN_CYCLES}–{MAX_CYCLES} ciclos de dados · mesmo par (semente, ciclos) dá a mesma onda
        </span>
      </div>

      {simulation.message && (
        <p className="mb-2 text-[11px] leading-relaxed text-slate-400">
          {simulation.message}
        </p>
      )}

      {simulation.status !== 'ok' && (
        <div className="rounded border border-slate-800 bg-slate-950/70 px-3 py-2 text-[11px] text-slate-400">
          {simulation.status === 'unavailable'
            ? 'Sem simulador disponível. As visões RTL e netlist continuam válidas e não dependem disto.'
            : 'A simulação não produziu onda. A mensagem acima é do compilador/simulador, não uma estimativa.'}
        </div>
      )}

      {simulation.status === 'ok' && simulation.signals.length === 0 && (
        <div className="rounded border border-slate-800 bg-slate-950/70 px-3 py-2 text-[11px] text-slate-400">
          A simulação rodou, mas o módulo top não tem portas nem sinais internos no
          dump — não há o que desenhar na onda. Escolha um módulo com portas/registradores
          como top.
        </div>
      )}

      {simulation.status === 'ok' && simulation.signals.length > 0 &&
        (mode === 'wave' ? (
          <div className="flex min-h-0 flex-1 flex-col">
            <Waveform report={simulation} />
          </div>
        ) : (
          <div className="min-h-0 flex-1 overflow-auto rounded border border-slate-800">
          <table className="w-full table-fixed border-collapse font-mono text-[10px]">
            <thead className="sticky top-0 z-10 bg-slate-950">
              <tr>
                <th className="sticky left-0 z-20 w-24 border-b border-slate-700 bg-slate-950 px-2 py-1 text-left font-normal text-slate-500">
                  t (ns)
                </th>
                {simulation.signals.map((signal) => (
                  <th
                    key={signal.name}
                    className={`border-b border-slate-700 px-2 py-1 text-right font-normal ${ROLE_STYLE[signal.role]}`}
                    title={`${signal.role} · ${signal.width} bit(s)`}
                  >
                    {signal.name}
                    <span className="ml-1 text-slate-600">[{signal.width}]</span>
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {simulation.sample_times_ns.map((t, index) => {
                const inReset = index < simulation.reset_cycles
                const active = cursorNs === t
                return (
                  <tr
                    key={t}
                    className={
                      active
                        ? 'bg-amber-500/10 ring-1 ring-inset ring-amber-500/40'
                        : inReset
                          ? 'bg-rose-500/5'
                          : 'odd:bg-slate-900/30'
                    }
                  >
                    <td className="sticky left-0 z-10 w-24 whitespace-nowrap border-b border-slate-800/60 bg-inherit px-2 py-0.5 text-slate-500">
                      <button
                        onClick={() => setCursorNs(t)}
                        title="usar este instante como cursor (o canvas mostra os valores)"
                        className="rounded px-0.5 text-left hover:bg-amber-500/10 hover:text-amber-200"
                      >
                        {t}
                      </button>
                      {inReset && (
                        <span className="ml-1 text-rose-400">
                          {simulation.reset ? 'reset' : 'inicial'}
                        </span>
                      )}
                    </td>
                    {simulation.signals.map((signal) => {
                      const change = valueAt(signal, t)
                      const text = formatValue(change, signal.width)
                      return (
                        <td
                          key={`${t}.${signal.name}`}
                          title={change ? change.bits : 'sem dado'}
                          className={`border-b border-slate-800/60 px-2 py-0.5 text-right ${
                            text.includes('x') || text.includes('z')
                              ? 'text-rose-300'
                              : 'text-slate-200'
                          }`}
                        >
                          {text}
                        </td>
                      )
                    })}
                  </tr>
                )
              })}
            </tbody>
          </table>
          </div>
        ))}

      {simulation.testbench && (
        <details className="mt-3 rounded border border-slate-800 bg-slate-950/60">
          <summary className="flex cursor-pointer items-center gap-2 px-3 py-1.5 text-[10px] uppercase tracking-wider text-slate-400">
            <span className="flex-1">testbench gerado (estímulo automático)</span>
            <button
              onClick={(event) => {
                // Keep the summary from toggling when the button is clicked.
                event.preventDefault()
                void copyTestbench()
              }}
              title="copiar o testbench para a área de transferência"
              className="rounded border border-slate-700 px-1.5 py-0.5 font-mono text-[9px] normal-case tracking-normal text-slate-400 hover:border-cyan-500/50 hover:text-cyan-200"
            >
              {copyState === 'ok' ? 'copiado' : copyState === 'fail' ? 'falhou' : 'copiar'}
            </button>
          </summary>
          <pre className="max-h-64 overflow-auto px-3 py-2 text-[10px] leading-snug text-slate-300">
            {simulation.testbench}
          </pre>
        </details>
      )}

      <p className="mt-3 text-[10px] leading-relaxed text-slate-500">
        A onda vem de uma simulação real do código com estímulo automático — não é uma
        previsão do elaborador. Ela mostra o que aconteceu com <em>aquele</em> estímulo;
        não prova que o circuito está correto.
      </p>
    </div>
  )
}

function Stats() {
  const result = useDeskStore((s) => s.result)
  const module = useDeskStore(currentModule)
  if (!result) return null
  const rtl = result.rtl_stats
  const syn = result.synthesis

  const cards = [
    { label: 'Flip-flops', value: rtl.flip_flops },
    { label: 'Latches', value: rtl.latches },
    { label: 'Portas lógicas', value: rtl.gates },
    { label: 'Multiplexadores', value: rtl.multiplexers },
    { label: 'Módulos', value: rtl.modules },
    { label: 'Sinais', value: rtl.signals },
    { label: 'Conexões', value: rtl.internal_nets },
  ]

  return (
    <div className="overflow-auto p-3">
      <h3 className="mb-2 font-mono text-[10px] uppercase tracking-wider text-slate-500">
        Estatísticas RTL (elaboração estrutural) — {module?.name}
      </h3>
      <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
        {cards.map((c) => (
          <div key={c.label} className="rounded border border-slate-800 bg-slate-950/70 px-2 py-1.5">
            <div className="font-mono text-lg text-slate-100">{c.value}</div>
            <div className="text-[9px] uppercase tracking-wider text-slate-500">{c.label}</div>
          </div>
        ))}
      </div>

      <h3 className="mb-2 mt-4 font-mono text-[10px] uppercase tracking-wider text-slate-500">
        Síntese lógica
      </h3>
      {!syn ? (
        <div className="rounded border border-slate-800 bg-slate-950/70 px-3 py-2 text-[11px] text-slate-400">
          Síntese não solicitada.
        </div>
      ) : syn.status === 'ok' ? (
        <div className="space-y-1 rounded border border-cyan-700/40 bg-cyan-500/5 px-3 py-2 font-mono text-[11px] text-cyan-100">
          <div>
            {syn.tool} {syn.version ?? ''}
            {syn.sandboxed ? ' · isolado (podman)' : ' · processo local'}
          </div>
          <div>
            FFs: {syn.stats.flip_flops} · latches: {syn.stats.latches} · portas:{' '}
            {syn.stats.gates} · mux: {syn.stats.multiplexers}
          </div>
          {syn.netlist?.length ? (
            <div className="text-amber-200/90">
              netlist: {syn.netlist.reduce((n, m) => n + m.components.length, 0)} células em{' '}
              {syn.netlist.length} módulo(s) — alterne para “netlist” no topo para ver.
            </div>
          ) : null}
          {syn.netlist_diagnostics?.map((d) => (
            <div key={d.code + d.message} className="text-amber-300/90">
              {d.code}: {d.message}
            </div>
          ))}
          <div className="opacity-70">{syn.message}</div>
        </div>
      ) : (
        <div className="rounded border border-amber-600/40 bg-amber-500/5 px-3 py-2 text-[11px] text-amber-100">
          <div className="mb-1 font-mono text-[10px] uppercase tracking-wider text-amber-300">
            {syn.tool} · {syn.status}
          </div>
          {syn.message}
        </div>
      )}

      <h3 className="mb-2 mt-4 font-mono text-[10px] uppercase tracking-wider text-slate-500">
        Frontend independente
      </h3>
      {!result.independent_check?.available ? (
        <div className="rounded border border-slate-800 bg-slate-950/70 px-3 py-2 text-[11px] text-slate-400">
          slang (pyslang) não instalado — nenhuma verificação independente foi
          feita. O IR continua sendo o do elaborador interno.
        </div>
      ) : (
        <div
          className={`rounded border px-3 py-2 text-[11px] ${
            result.independent_check.status === 'ok'
              ? 'border-cyan-700/40 bg-cyan-500/5 text-cyan-100'
              : 'border-rose-600/40 bg-rose-500/5 text-rose-100'
          }`}
        >
          <div className="font-mono text-[10px]">
            {result.independent_check.tool} {result.independent_check.version ?? ''} ·{' '}
            {result.independent_check.status}
          </div>
          <div className="mt-0.5 opacity-80">{result.independent_check.message}</div>
          {result.independent_check.diagnostics.length > 0 && (
            <ul className="mt-2 space-y-0.5 font-mono text-[10px]">
              {result.independent_check.diagnostics.slice(0, 6).map((d, i) => (
                <li key={`${d.code}-${i}`}>
                  {d.file}:{d.line ?? '?'} — {d.message}
                </li>
              ))}
            </ul>
          )}
        </div>
      )}

      <p className="mt-3 text-[10px] leading-relaxed text-slate-500">
        Contagens RTL descrevem a estrutura elaborada a partir do código. Elas não são
        área, não são LUTs e não são números pós-mapeamento tecnológico.
      </p>
    </div>
  )
}

export default function Inspector() {
  const tab = useDeskStore((s) => s.tab)
  const setTab = useDeskStore((s) => s.setTab)
  const simulation = useDeskStore((s) => s.simulation)
  const waveRows = useDeskStore((s) => s.waveRows)
  const panelHeight = inspectorHeight(tab, simulation, waveRows)

  return (
    <div
      className="flex shrink-0 flex-col border-t border-slate-800 bg-slate-950/70"
      style={{ height: panelHeight }}
    >
      <div className="flex gap-1 border-b border-slate-800 px-2">
        {TABS.map((t) => (
          <button
            key={t.id}
            onClick={() => setTab(t.id)}
            className={`border-b-2 px-3 py-1.5 text-[11px] transition ${
              tab === t.id
                ? 'border-cyan-400 text-cyan-200'
                : 'border-transparent text-slate-500 hover:text-slate-300'
            }`}
          >
            {t.label}
          </button>
        ))}
      </div>
      <div className="min-h-0 flex-1 overflow-auto">
        {tab === 'properties' && <Properties />}
        {tab === 'registers' && <Registers />}
        {tab === 'signals' && <Signals />}
        {tab === 'source' && <Source />}
        {tab === 'diagnostics' && <Diagnostics />}
        {tab === 'stats' && <Stats />}
        {tab === 'crosscheck' && <CrossCheck />}
        {tab === 'simulation' && <Simulation />}
      </div>
    </div>
  )
}
