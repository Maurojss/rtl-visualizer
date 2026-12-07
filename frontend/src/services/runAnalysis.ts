import { analyze } from './api'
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
