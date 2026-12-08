import type { AnalysisResult, ExampleInfo, HealthInfo, SimulationReport } from '../types/ir'

const BASE = import.meta.env.VITE_API_BASE ?? ''

export class ApiError extends Error {
  code: string
  status: number
  constructor(message: string, status: number, code = 'HTTP') {
    super(message)
    this.status = status
    this.code = code
  }
}

function toError(status: number, body: unknown): ApiError {
  if (body && typeof body === 'object' && 'detail' in body) {
    const detail = (body as { detail: unknown }).detail
    if (typeof detail === 'string') return new ApiError(detail, status)
    if (detail && typeof detail === 'object') {
      const d = detail as { code?: string; message?: string }
      return new ApiError(d.message ?? 'request failed', status, d.code ?? 'HTTP')
    }
  }
  return new ApiError(`request failed with status ${status}`, status)
}

async function readJson(res: Response): Promise<unknown> {
  const text = await res.text()
  try {
    return text ? JSON.parse(text) : null
  } catch {
    return { detail: text.slice(0, 500) }
  }
}

export async function fetchHealth(): Promise<HealthInfo> {
  const res = await fetch(`${BASE}/api/health`)
  if (!res.ok) throw toError(res.status, await readJson(res))
  return (await res.json()) as HealthInfo
}

export async function fetchExamples(): Promise<ExampleInfo[]> {
  const res = await fetch(`${BASE}/api/examples`)
  if (!res.ok) throw toError(res.status, await readJson(res))
  const body = (await res.json()) as { examples: ExampleInfo[] }
  return body.examples
}

export async function fetchExample(name: string): Promise<Record<string, string>> {
  const res = await fetch(`${BASE}/api/examples/${encodeURIComponent(name)}`)
  if (!res.ok) throw toError(res.status, await readJson(res))
  const body = (await res.json()) as { files: Record<string, string> }
  return body.files
}

export interface AnalyzeOptions {
  projectName?: string
  topModule?: string | null
  runSynthesis?: boolean
}

export async function analyze(
  files: File[],
  options: AnalyzeOptions = {},
): Promise<AnalysisResult> {
  const form = new FormData()
  for (const file of files) form.append('files', file, file.name)
  form.append('project_name', options.projectName ?? 'untitled')
  if (options.topModule) form.append('top_module', options.topModule)
  form.append('run_synthesis', String(options.runSynthesis ?? true))

  const res = await fetch(`${BASE}/api/analyze`, { method: 'POST', body: form })
  if (!res.ok) throw toError(res.status, await readJson(res))
  return (await res.json()) as AnalysisResult
}

export interface SimulateOptions {
  projectName?: string
  topModule?: string | null
  cycles?: number
  seed?: number
}

export async function simulate(
  files: File[],
  options: SimulateOptions = {},
): Promise<SimulationReport> {
  const form = new FormData()
  for (const file of files) form.append('files', file, file.name)
  form.append('project_name', options.projectName ?? 'untitled')
  if (options.topModule) form.append('top_module', options.topModule)
  form.append('cycles', String(options.cycles ?? 24))
  form.append('seed', String(options.seed ?? 1))

  const res = await fetch(`${BASE}/api/simulate`, { method: 'POST', body: form })
  if (!res.ok) throw toError(res.status, await readJson(res))
  return (await res.json()) as SimulationReport
}
