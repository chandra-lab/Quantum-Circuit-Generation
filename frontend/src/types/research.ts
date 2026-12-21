export type ExperimentSource = "live_llm" | "file_prompt" | "direct_simulate" | "reference_example" | "benchmark";
export type ExperimentStatus = "succeeded" | "failed";
export type BenchmarkMode = "reference" | "llm";

export type ExperimentSummary = {
  id: string;
  created_at: string;
  source: ExperimentSource;
  status: ExperimentStatus;
  endpoint: string | null;
  http_status: number | null;
  run_id: string | null;
  benchmark_id: string | null;
  benchmark_mode: BenchmarkMode | null;
  reference_id: string | null;
  prompt: string | null;
  llm_provider: string | null;
  llm_model: string | null;
  generation_status: string;
  validation_status: string;
  simulation_status: string;
  num_qubits: number | null;
  gate_count: number | null;
  depth: number | null;
  shots: number | null;
  generation_latency_ms: number | null;
  simulation_latency_ms: number | null;
  error_stage: string | null;
  error_code: string | null;
};

export type Experiment = ExperimentSummary & {
  input_meta: Record<string, unknown> | null;
  llm_vision_model: string | null;
  llm_attempts: number | null;
  circuit_spec: unknown;
  validation_errors: string[];
  num_clbits: number | null;
  gate_counts: Record<string, number> | null;
  seed: number | null;
  counts: Record<string, number> | null;
  probabilities: Record<string, number> | null;
  error_message: string | null;
  evaluation: Record<string, unknown> | null;
  app_version: string | null;
  git_sha: string | null;
};

export type ExperimentPage = {
  items: ExperimentSummary[];
  total: number;
  limit: number;
  offset: number;
};

export type Rate = { value: number | null; count: number; n: number };
export type NumericStat = { mean: number | null; median: number | null; max: number | null; n: number };
export type StageCounts = { attempted: number; succeeded: number; failed: number };

export type SummaryBlock = {
  n: number;
  succeeded: number;
  failed: number;
  stages: { generation: StageCounts; validation: StageCounts; simulation: StageCounts };
  failures_by_stage: Record<string, number>;
  validation_success_rate: Rate;
  simulation_success_rate: Rate;
  generation_latency_ms: NumericStat;
  simulation_latency_ms: NumericStat;
  gates: { frequency: Record<string, number>; n_circuits: number };
  qubits: NumericStat & { distribution: Record<string, number> };
  depth: NumericStat & { distribution: Record<string, number> };
  benchmark?: { n: number; structurally_matching: Rate; functionally_verified: Rate };
};

export type SummaryGroupKey = "live_llm" | "direct_simulation" | "benchmark_reference" | "benchmark_llm";

export type ResearchSummary = {
  filters: { source: string | null; since: string | null; until: string | null };
  total_records: number;
  groups: Record<SummaryGroupKey, SummaryBlock & { label: string }>;
  by_source: Record<ExperimentSource, SummaryBlock>;
};

export type BenchmarkCase = {
  id: string;
  title: string;
  prompt: string;
  reference_example_id: string;
  reference_spec: unknown;
  expected: {
    num_qubits: number;
    num_clbits: number;
    gate_multisets: Record<string, number>[];
    measured_qubits: number[];
  };
  ideal_distribution: Record<string, number>;
};

export type RunRate = { count: number; n: number; rate: number | null };

export type RunSummaryBlock = {
  n: number;
  generated: RunRate;
  validated: RunRate;
  structurally_matching: RunRate;
  functionally_verified: RunRate;
  mean_sampled_tvd: { value: number | null; n: number };
};

export type BenchmarkRun = {
  run_id: string;
  created_at: string;
  mode: BenchmarkMode;
  status: string;
  benchmark_ids: string[];
  shots: number;
  seed: number | null;
  repeats: number;
  llm_provider: string | null;
  llm_model: string | null;
  summary: { label: string; totals: RunSummaryBlock; per_benchmark: Record<string, RunSummaryBlock> } | null;
  error_code: string | null;
  error_message: string | null;
};

export type BenchmarkCaseResult = {
  benchmark_id: string;
  repeat: number;
  seed: number;
  experiment_id: string;
  status: ExperimentStatus;
  error_stage: string | null;
  error_code: string | null;
  error_message: string | null;
  state: "generated" | "validated" | "structurally_matching" | "functionally_verified" | null;
  generated: boolean | null;
  validated: boolean | null;
  structurally_matching: boolean | null;
  structural_checks: Record<string, boolean> | null;
  functionally_verified: boolean | null;
  exact_tvd: number | null;
  tolerance: number | null;
  sampled_tvd: number | null;
  sampled_n: number | null;
};

export type BenchmarkRunResult = BenchmarkRun & {
  label: string;
  tolerance: number;
  stored: boolean;
  cases: BenchmarkCaseResult[];
};

export type BenchmarkCatalog = {
  tracking_enabled: boolean;
  version: number;
  tolerance: number;
  validation_criteria: Record<string, unknown>;
  modes: Record<BenchmarkMode, string>;
  cases: BenchmarkCase[];
  recent_runs: BenchmarkRun[];
};

export type ExperimentFilters = {
  source: ExperimentSource | "";
  status: ExperimentStatus | "";
};

export type BenchmarkRunRequest = {
  mode: BenchmarkMode;
  benchmark_ids?: string[];
  shots?: number;
  seed?: number;
  repeats?: number;
};
