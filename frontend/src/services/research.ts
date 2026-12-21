import type {
  BenchmarkCatalog,
  BenchmarkRunRequest,
  BenchmarkRunResult,
  Experiment,
  ExperimentFilters,
  ExperimentPage,
  ResearchSummary,
} from "../types/research";
import { request } from "./api";

const apiBase = import.meta.env.VITE_API_BASE_URL ?? "";

function query(params: Record<string, string | number | undefined>): string {
  const search = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    if (value !== undefined && value !== "") {
      search.set(key, String(value));
    }
  }
  const text = search.toString();
  return text ? `?${text}` : "";
}

export function getResearchSummary(): Promise<ResearchSummary> {
  return request<ResearchSummary>("/api/research/summary");
}

export function listExperiments(filters: ExperimentFilters, limit: number, offset: number): Promise<ExperimentPage> {
  return request<ExperimentPage>(
    `/api/research/experiments${query({ source: filters.source, status: filters.status, limit, offset })}`,
  );
}

export function getExperiment(id: string): Promise<Experiment> {
  return request<Experiment>(`/api/research/experiments/${encodeURIComponent(id)}`);
}

export function getBenchmarks(): Promise<BenchmarkCatalog> {
  return request<BenchmarkCatalog>("/api/research/benchmarks");
}

export function runBenchmarks(body: BenchmarkRunRequest): Promise<BenchmarkRunResult> {
  return request<BenchmarkRunResult>("/api/research/benchmarks/run", {
    method: "POST",
    body: JSON.stringify(body),
  });
}

export function exportUrl(filters: ExperimentFilters): string {
  return `${apiBase}/api/research/export/jsonl${query({ source: filters.source, status: filters.status })}`;
}
