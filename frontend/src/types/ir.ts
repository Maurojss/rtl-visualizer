export type Severity = 'error' | 'warning' | 'info'

export interface Diagnostic {
  severity: Severity
  code: string
  message: string
  file?: string | null
  line?: number | null
  column?: number | null
}

export interface SourceRef {
  file: string
  line?: number | null
}

export interface Port {
  name: string
  direction: 'input' | 'output' | 'inout'
  width: number
  signed: boolean
  type_name: string
  source?: SourceRef | null
}

export interface Signal {
  id: string
  name: string
  kind: string
  width: number
  signed: boolean
  source?: SourceRef | null
}

export interface ResetInfo {
  signal: string
  type: 'asynchronous' | 'synchronous'
  polarity: 'positive' | 'negative'
  value?: string | null
}

export interface EnableInfo {
  signal: string
  polarity: 'positive' | 'negative'
}

export interface Register {
  id: string
  module: string
  name: string
  width: number
  ff_type: string
  clock?: string | null
  clock_edge?: 'posedge' | 'negedge' | null
  reset?: ResetInfo | null
  enable?: EnableInfo | null
  update_condition?: string | null
  source?: SourceRef | null
  provenance: string
}

export interface Pin {
  name: string
  direction: 'input' | 'output' | 'inout'
  width: number
}

export interface Component {
  id: string
  kind: string
  name: string
  width: number
  ports: Pin[]
  props: Record<string, unknown>
  source?: SourceRef | null
  provenance: string
}

export interface Connection {
  id: string
  src: { component: string; pin: string }
  dst: { component: string; pin: string }
  net: string
  width: number
}

export interface Instance {
  id: string
  module: string
  name: string
  port_map: Record<string, string>
}

export interface Module {
  name: string
  parameters: Record<string, string>
  ports: Port[]
  signals: Signal[]
  registers: Register[]
  components: Component[]
  connections: Connection[]
  instances: Instance[]
  diagnostics: Diagnostic[]
  source?: SourceRef | null
}

export interface Stats {
  flip_flops: number
  latches: number
  gates: number
  multiplexers: number
  modules: number
  signals: number
  internal_nets: number
}

export interface SynthesisReport {
  tool: string
  version?: string | null
  available: boolean
  status: 'ok' | 'unavailable' | 'error'
  message?: string | null
  sandboxed?: boolean
  stats: Stats
  netlist?: Module[]
  netlist_diagnostics?: Diagnostic[]
}

export type CrossCheckStatus = 'ok' | 'mismatch' | 'partial' | 'unavailable'

export interface CrossCheckItem {
  module: string
  check: string
  label: string
  rtl?: string | null
  netlist?: string | null
  status: 'ok' | 'mismatch' | 'info' | 'skipped'
  detail?: string | null
}

export interface NetlistCrossCheck {
  status: CrossCheckStatus
  summary: string
  compared_modules: number
  skipped_modules: number
  items: CrossCheckItem[]
  diagnostics: Diagnostic[]
}

export interface WaveChange {
  t: number
  bits: string
  hex?: string | null
}

export interface WaveSignal {
  name: string
  width: number
  /** Absent/null for internal signals, which are not ports. */
  direction?: 'input' | 'output' | 'inout' | null
  role: 'clock' | 'reset' | 'enable' | 'input' | 'output' | 'internal'
  changes: WaveChange[]
}

export interface SimulationReport {
  tool: string
  version?: string | null
  available: boolean
  status: 'ok' | 'unavailable' | 'error'
  message?: string | null
  sandboxed: boolean
  module?: string | null
  clock?: string | null
  reset?: string | null
  enable?: string | null
  period_ns: number
  reset_cycles: number
  /** Number of data cycles the testbench drove. */
  cycles: number
  seed: number
  stimulus: string
  simulated_ns: number
  sample_times_ns: number[]
  signals: WaveSignal[]
  testbench?: string | null
  diagnostics: Diagnostic[]
}

export interface IndependentCheck {
  tool: string
  version?: string | null
  available: boolean
  status: 'ok' | 'unavailable' | 'error'
  message?: string | null
  diagnostics: Diagnostic[]
}

export interface AnalysisResult {
  ir_version: string
  project: {
    name: string
    top_module?: string | null
    files: string[]
    created_at?: string | null
  }
  modules: Module[]
  diagnostics: Diagnostic[]
  rtl_stats: Stats
  synthesis?: SynthesisReport | null
  independent_check?: IndependentCheck | null
  crosscheck?: NetlistCrossCheck | null
}

export interface HealthInfo {
  status: string
  service: string
  version: string
  limits: Record<string, number>
  tools: {
    yosys: { available: boolean; path?: string | null; version?: string | null }
    slang?: { available: boolean; version?: string | null }
    simulation?: {
      available: boolean
      podman?: boolean
      image?: string
      image_present?: boolean
      local_binary?: string | null
      unsandboxed_allowed?: boolean
    }
  }
}

export interface ExampleInfo {
  name: string
  top_module?: string | null
  files: string[]
  description?: string
}
