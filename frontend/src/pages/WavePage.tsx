import { useMemo } from 'react'
import type { SimulationReport } from '../types/ir'
import Waveform from '../components/Waveform'

/** Storage key shared with the Simulation tab that opens this page. */
export const WAVE_KEY = 'rtlv.wave.v1'

/** Copy the report so a new browser tab can render it. */
export function stashWave(report: SimulationReport): boolean {
  try {
    localStorage.setItem(WAVE_KEY, JSON.stringify(report))
    return true
  } catch {
    // Quota exceeded or storage disabled: the caller should not claim it opened.
    return false
  }
}

function readWave(): SimulationReport | null {
  try {
    const raw = localStorage.getItem(WAVE_KEY)
    if (!raw) return null
    return JSON.parse(raw) as SimulationReport
  } catch {
    return null
  }
}

/** Exported for the storage round-trip test. */
export const readStashedWave = readWave

/**
 * Dedicated, full-window waveform. It exists because the inspector dock is too
 * short to read a trace: same component, the whole viewport as canvas.
 */
export default function WavePage() {
  const report = useMemo(readWave, [])

  return (
    <div className="flex h-screen flex-col bg-[#070c18] text-slate-200">
      <header className="flex shrink-0 items-center gap-3 border-b border-slate-800 bg-slate-950/90 px-4 py-2">
        <span className="text-sm font-semibold tracking-wide text-slate-100">
          RTL Visualizer
        </span>
        <span className="font-mono text-[10px] uppercase tracking-[0.18em] text-cyan-300">
          forma de onda
        </span>
        {report && (
          <span className="font-mono text-[10px] text-slate-500">
            {report.module ?? 'top'} · {report.cycles} ciclos · seed {report.seed} ·{' '}
            {report.sample_times_ns.length} bordas
          </span>
        )}
        <button
          onClick={() => window.close()}
          className="ml-auto rounded border border-slate-700 px-2 py-1 font-mono text-[10px] text-slate-400 hover:border-rose-500/50 hover:text-rose-200"
        >
          fechar aba
        </button>
      </header>
      <main className="flex min-h-0 flex-1 flex-col p-3">
        {report ? (
          <Waveform report={report} large />
        ) : (
          <div className="rounded border border-slate-800 bg-slate-950/70 px-4 py-3 text-[11px] text-slate-400">
            Nenhuma onda carregada nesta aba. Volte à aba Simulação e use
            “abrir em nova aba” de novo.
          </div>
        )}
      </main>
    </div>
  )
}
