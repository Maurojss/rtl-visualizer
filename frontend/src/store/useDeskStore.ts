import { create } from 'zustand'
import type {
  AnalysisResult,
  Component,
  ExampleInfo,
  HealthInfo,
  Module,
  SimulationReport,
} from '../types/ir'
import {
  forgetPositions,
  loadPositions,
  rememberPosition,
  savePositions,
  type BoardPositions,
  type Point,
} from '../circuit/positions'

export type CircuitView = 'rtl' | 'synthesis'

export type InspectorTab =
  | 'properties'
  | 'registers'
  | 'signals'
  | 'source'
  | 'diagnostics'
  | 'stats'
  | 'crosscheck'
  | 'simulation'

export interface SourceDoc {
  name: string
  text: string
}

/**
 * The project library is the set of sources the user has collected for this
 * project. It is deliberately kept on the client: the API stays stateless and
 * every analysis sends the whole library, so a module and its dependencies are
 * always elaborated together.
 */
const LIBRARY_KEY = 'rtlv.library.v1'
const PROJECT_KEY = 'rtlv.project.v1'

interface ProjectDraft {
  name: string
  topModule: string
}

function loadDraft(): ProjectDraft {
  const fallback: ProjectDraft = { name: 'meu_projeto', topModule: '' }
  if (typeof localStorage === 'undefined') return fallback
  try {
    const raw = localStorage.getItem(PROJECT_KEY)
    const parsed = raw ? (JSON.parse(raw) as Partial<ProjectDraft>) : null
    if (!parsed || typeof parsed !== 'object') return fallback
    return {
      name: typeof parsed.name === 'string' ? parsed.name : fallback.name,
      topModule:
        typeof parsed.topModule === 'string' ? parsed.topModule : fallback.topModule,
    }
  } catch {
    return fallback
  }
}

function saveDraft(draft: ProjectDraft): void {
  if (typeof localStorage === 'undefined') return
  try {
    localStorage.setItem(PROJECT_KEY, JSON.stringify(draft))
  } catch {
    // Storage disabled or full: keep the draft for this session.
  }
}

export function mergeLibrary(
  current: SourceDoc[],
  incoming: SourceDoc[],
): SourceDoc[] {
  const byName = new Map(current.map((doc) => [doc.name, doc]))
  for (const doc of incoming) byName.set(doc.name, doc)
  return Array.from(byName.values())
}

function loadLibrary(): SourceDoc[] {
  if (typeof localStorage === 'undefined') return []
  try {
    const raw = localStorage.getItem(LIBRARY_KEY)
    const parsed = raw ? (JSON.parse(raw) as unknown) : null
    if (!Array.isArray(parsed)) return []
    return parsed.filter(
      (doc): doc is SourceDoc =>
        !!doc &&
        typeof doc === 'object' &&
        typeof (doc as SourceDoc).name === 'string' &&
        typeof (doc as SourceDoc).text === 'string',
    )
  } catch {
    return []
  }
}

function saveLibrary(library: SourceDoc[]): void {
  if (typeof localStorage === 'undefined') return
  try {
    localStorage.setItem(LIBRARY_KEY, JSON.stringify(library))
  } catch {
    // Quota exceeded or storage disabled: keep the library for this session.
  }
}

interface DeskState {
  result: AnalysisResult | null
  simulation: SimulationReport | null
  simulating: boolean
  /** Time of the waveform cursor, in ns. Drives the live values on the canvas. */
  cursorNs: number | null
  /** Visual rows in the waveform (signals + expanded bits); sizes the dock. */
  waveRows: number
  examples: ExampleInfo[]
  health: HealthInfo | null
  /** Sources saved in the project library; sent together on every analysis. */
  library: SourceDoc[]
  /** Sources that were part of the analysis currently on screen. */
  files: SourceDoc[]
  /** Project name/top typed on the dashboard, kept across navigation. */
  projectName: string
  topModule: string
  moduleName: string | null
  view: CircuitView
  selected: Component | null
  expandedRegisters: Set<string>
  /** Manual node positions, `"<view>:<module>"` -> node id -> point. */
  nodePositions: BoardPositions
  tab: InspectorTab
  activeFile: string | null
  /** Line a diagnostic asked the source view to reveal. */
  focusLine: { file: string; line: number } | null
  loading: boolean
  error: string | null

  setResult: (result: AnalysisResult, files: SourceDoc[]) => void
  setSimulation: (report: SimulationReport | null) => void
  setSimulating: (simulating: boolean) => void
  setCursorNs: (cursorNs: number | null) => void
  setWaveRows: (waveRows: number) => void
  clear: () => void
  addToLibrary: (docs: SourceDoc[]) => void
  removeFromLibrary: (name: string) => void
  clearLibrary: () => void
  setProjectName: (name: string) => void
  setTopModule: (name: string) => void
  setExamples: (examples: ExampleInfo[]) => void
  setHealth: (health: HealthInfo) => void
  setModule: (name: string) => void
  setView: (view: CircuitView) => void
  select: (component: Component | null) => void
  toggleExpanded: (id: string) => void
  moveNode: (key: string, id: string, point: Point) => void
  resetPositions: (key: string) => void
  setTab: (tab: InspectorTab) => void
  setActiveFile: (name: string) => void
  setFocusLine: (focus: { file: string; line: number } | null) => void
  setLoading: (loading: boolean) => void
  setError: (error: string | null) => void
}

const initialDraft = loadDraft()

export const useDeskStore = create<DeskState>((set, get) => ({
  result: null,
  simulation: null,
  simulating: false,
  cursorNs: null,
  waveRows: 0,
  examples: [],
  health: null,
  library: loadLibrary(),
  files: [],
  projectName: initialDraft.name,
  topModule: initialDraft.topModule,
  moduleName: null,
  view: 'rtl',
  selected: null,
  expandedRegisters: new Set<string>(),
  nodePositions: loadPositions(),
  tab: 'properties',
  activeFile: null,
  focusLine: null,
  loading: false,
  error: null,

  setResult: (result, files) =>
    set({
      result,
      files,
      moduleName: result.project.top_module ?? result.modules[0]?.name ?? null,
      view: 'rtl',
      activeFile: files[0]?.name ?? null,
      focusLine: null,
      selected: null,
      expandedRegisters: new Set<string>(),
      tab: result.modules.length ? 'properties' : 'diagnostics',
      simulation: null,
      simulating: false,
      cursorNs: null,
      waveRows: 0,
      error: null,
      loading: false,
    }),

  setSimulation: (simulation) =>
    set({ simulation, simulating: false, cursorNs: null, waveRows: 0 }),
  setSimulating: (simulating) => set({ simulating }),
  setCursorNs: (cursorNs) => set({ cursorNs }),
  setWaveRows: (waveRows) => set({ waveRows }),

  clear: () =>
    set({
      result: null,
      simulation: null,
      simulating: false,
      cursorNs: null,
      waveRows: 0,
      files: [],
      selected: null,
      moduleName: null,
      focusLine: null,
      error: null,
    }),

  setExamples: (examples) => set({ examples }),
  setHealth: (health) => set({ health }),
  addToLibrary: (docs) => {
    const library = mergeLibrary(get().library, docs)
    saveLibrary(library)
    set({ library })
  },
  removeFromLibrary: (name) => {
    const library = get().library.filter((doc) => doc.name !== name)
    saveLibrary(library)
    set({ library })
  },
  clearLibrary: () => {
    saveLibrary([])
    set({ library: [] })
  },
  setProjectName: (name) => {
    saveDraft({ name, topModule: get().topModule })
    set({ projectName: name })
  },
  setTopModule: (topModule) => {
    saveDraft({ name: get().projectName, topModule })
    set({ topModule })
  },
  setModule: (name) => set({ moduleName: name, selected: null }),
  setView: (view) =>
    set((state) => {
      const list = view === 'synthesis' ? state.result?.synthesis?.netlist ?? [] : state.result?.modules ?? []
      const keep = list.some((m) => m.name === state.moduleName) ? state.moduleName : list[0]?.name ?? null
      return { view, moduleName: keep, selected: null }
    }),
  select: (component) => set({ selected: component, tab: component ? 'properties' : 'properties' }),
  toggleExpanded: (id) =>
    set((state) => {
      const next = new Set(state.expandedRegisters)
      if (next.has(id)) next.delete(id)
      else next.add(id)
      return { expandedRegisters: next }
    }),
  moveNode: (key, id, point) =>
    set((state) => {
      const nodePositions = {
        ...state.nodePositions,
        [key]: rememberPosition(state.nodePositions[key], id, point),
      }
      savePositions(nodePositions)
      return { nodePositions }
    }),
  resetPositions: (key) =>
    set((state) => {
      const nodePositions = forgetPositions(state.nodePositions, key)
      savePositions(nodePositions)
      return { nodePositions }
    }),
  setTab: (tab) => set({ tab }),
  setActiveFile: (name) =>
    set((state) => ({
      activeFile: name,
      focusLine: state.focusLine?.file === name ? state.focusLine : null,
    })),
  setFocusLine: (focusLine) => set({ focusLine }),
  setLoading: (loading) => set({ loading }),
  setError: (error) => set({ error, loading: false }),
}))

export function modulesForView(state: DeskState): Module[] {
  if (!state.result) return []
  if (state.view === 'synthesis') return state.result.synthesis?.netlist ?? []
  return state.result.modules
}

export function currentModule(state: DeskState): Module | null {
  const list = modulesForView(state)
  return (
    list.find((m) => m.name === state.moduleName) ??
    list[0] ??
    null
  )
}
