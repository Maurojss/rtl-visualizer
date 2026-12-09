import { analyze, simulate } from './api'
import type { SimulationReport } from '../types/ir'
import { useDeskStore } from '../store/useDeskStore'
import { fetchExample } from './api'

export async function runAnalysis(
  files: File[],
  projectName: string,
  topModule?: string | null,
): Promise<void> {
  const store = useDeskStore.getState()
  store.setLoading(true)
  store.setError(null)
  try {
    const texts = await Promise.all(
      files.map(async (f) => ({ name: f.name, text: await f.text() })),
    )
    const result = await analyze(files, {
      projectName,
      topModule: topModule || null,
      runSynthesis: true,
    })
    store.setResult(result, texts)
  } catch (err) {
    const message = err instanceof Error ? err.message : 'falha na análise'
    store.setError(message)
  }
}

export async function runExample(name: string): Promise<void> {
  const store = useDeskStore.getState()
  store.setLoading(true)
  store.setError(null)
  try {
    const sourceFiles = await fetchExample(name)
    const files = Object.entries(sourceFiles).map(
      ([fileName, text]) => new File([text], fileName, { type: 'text/plain' }),
    )
    const result = await analyze(files, { projectName: name, runSynthesis: true })
    store.setResult(
      result,
      Object.entries(sourceFiles).map(([fileName, text]) => ({ name: fileName, text })),
    )
  } catch (err) {
    store.setError(err instanceof Error ? err.message : 'falha ao carregar exemplo')
  }
}


export async function runSimulation(seed = 1, cycles = 24): Promise<void> {
  const store = useDeskStore.getState()
  const result = store.result
  if (!result) return
  store.setSimulating(true)
  try {
    const files = store.files.map(
      (doc) => new File([doc.text], doc.name, { type: 'text/plain' }),
    )
    const report = await simulate(files, {
      projectName: result.project.name,
      topModule: result.project.top_module,
      cycles,
      seed,
    })
    store.setSimulation(report)
  } catch (err) {
    // Keep the failure inside the simulation panel: a failed simulation must
    // not look like a failed analysis.
    const report: SimulationReport = {
      tool: 'iverilog',
      available: false,
      status: 'error',
      message: err instanceof Error ? err.message : 'falha na simulação',
      sandboxed: false,
      period_ns: 10,
      reset_cycles: 2,
      cycles,
      seed,
      stimulus: 'auto',
      simulated_ns: 0,
      sample_times_ns: [],
      signals: [],
      testbench: null,
      diagnostics: [],
    }
    store.setSimulation(report)
  }
}
