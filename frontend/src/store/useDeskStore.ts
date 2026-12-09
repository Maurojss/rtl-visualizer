import { create } from 'zustand'
import type {
  AnalysisResult,
  Component,
  ExampleInfo,
  HealthInfo,
  Module,
  SimulationReport,
} from '../types/ir'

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

interface SourceDoc {
  name: string
  text: string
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
  files: SourceDoc[]
  moduleName: string | null
  view: CircuitView
  selected: Component | null
  expandedRegisters: Set<string>
  tab: InspectorTab
  activeFile: string | null
  loading: boolean
  error: string | null

  setResult: (result: AnalysisResult, files: SourceDoc[]) => void
  setSimulation: (report: SimulationReport | null) => void
  setSimulating: (simulating: boolean) => void
  setCursorNs: (cursorNs: number | null) => void
  setWaveRows: (waveRows: number) => void
  clear: () => void
  setExamples: (examples: ExampleInfo[]) => void
  setHealth: (health: HealthInfo) => void
  setModule: (name: string) => void
  setView: (view: CircuitView) => void
  select: (component: Component | null) => void
  toggleExpanded: (id: string) => void
  setTab: (tab: InspectorTab) => void
  setActiveFile: (name: string) => void
  setLoading: (loading: boolean) => void
  setError: (error: string | null) => void
}

export const useDeskStore = create<DeskState>((set) => ({
  result: null,
  simulation: null,
  simulating: false,
  cursorNs: null,
  waveRows: 0,
  examples: [],
  health: null,
  files: [],
  moduleName: null,
  view: 'rtl',
  selected: null,
  expandedRegisters: new Set<string>(),
  tab: 'properties',
  activeFile: null,
  loading: false,
  error: null,

  setResult: (result, files) =>
    set({
      result,
      files,
      moduleName: result.project.top_module ?? result.modules[0]?.name ?? null,
      view: 'rtl',
      activeFile: files[0]?.name ?? null,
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
      error: null,
    }),

  setExamples: (examples) => set({ examples }),
  setHealth: (health) => set({ health }),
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
  setTab: (tab) => set({ tab }),
  setActiveFile: (name) => set({ activeFile: name }),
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
