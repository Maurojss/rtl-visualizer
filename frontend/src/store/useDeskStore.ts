import { create } from 'zustand'
import type { AnalysisResult, Component, ExampleInfo, HealthInfo, Module } from '../types/ir'

export type InspectorTab =
  | 'properties'
  | 'registers'
  | 'signals'
  | 'source'
  | 'diagnostics'
  | 'stats'

interface SourceDoc {
  name: string
  text: string
}

interface DeskState {
  result: AnalysisResult | null
  examples: ExampleInfo[]
  health: HealthInfo | null
  files: SourceDoc[]
  moduleName: string | null
  selected: Component | null
  expandedRegisters: Set<string>
  tab: InspectorTab
  activeFile: string | null
  loading: boolean
  error: string | null

  setResult: (result: AnalysisResult, files: SourceDoc[]) => void
  clear: () => void
  setExamples: (examples: ExampleInfo[]) => void
  setHealth: (health: HealthInfo) => void
  setModule: (name: string) => void
  select: (component: Component | null) => void
  toggleExpanded: (id: string) => void
  setTab: (tab: InspectorTab) => void
  setActiveFile: (name: string) => void
  setLoading: (loading: boolean) => void
  setError: (error: string | null) => void
}

export const useDeskStore = create<DeskState>((set) => ({
  result: null,
  examples: [],
  health: null,
  files: [],
  moduleName: null,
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
      activeFile: files[0]?.name ?? null,
      selected: null,
      expandedRegisters: new Set<string>(),
      tab: result.modules.length ? 'properties' : 'diagnostics',
      error: null,
      loading: false,
    }),

  clear: () =>
    set({ result: null, files: [], selected: null, moduleName: null, error: null }),

  setExamples: (examples) => set({ examples }),
  setHealth: (health) => set({ health }),
  setModule: (name) => set({ moduleName: name, selected: null }),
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

export function currentModule(state: DeskState): Module | null {
  if (!state.result) return null
  return (
    state.result.modules.find((m) => m.name === state.moduleName) ??
    state.result.modules[0] ??
    null
  )
}
