export const SOURCE_LABELS: Record<string, string> = {
  live_llm: "Live LLM",
  file_prompt: "File prompt (LLM)",
  direct_simulate: "Direct simulate",
  reference_example: "Reference example",
  benchmark: "Benchmark",
};

export function formatMs(value: number | null | undefined): string {
  return value === null || value === undefined ? "—" : `${value.toFixed(1)} ms`;
}

export function formatNumber(value: number | null | undefined, digits = 2): string {
  return value === null || value === undefined ? "—" : value.toFixed(digits);
}

export function formatPercent(value: number | null | undefined): string {
  return value === null || value === undefined ? "—" : `${(value * 100).toFixed(1)}%`;
}

export function formatTvd(value: number | null | undefined): string {
  if (value === null || value === undefined) {
    return "—";
  }
  return value !== 0 && Math.abs(value) < 1e-4 ? value.toExponential(1) : value.toFixed(4);
}

export function formatTime(iso: string): string {
  const date = new Date(iso);
  return Number.isNaN(date.getTime()) ? iso : date.toLocaleString();
}
