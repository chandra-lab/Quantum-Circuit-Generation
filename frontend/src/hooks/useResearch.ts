import { useCallback, useEffect, useState } from "react";
import { ApiError, getHealth } from "../services/api";
import { getBenchmarks, getResearchSummary, listExperiments, runBenchmarks } from "../services/research";
import type {
  BenchmarkCatalog,
  BenchmarkRunRequest,
  BenchmarkRunResult,
  ExperimentFilters,
  ExperimentPage,
  ResearchSummary,
} from "../types/research";

export const PAGE_SIZE = 20;

function message(error: unknown, fallback: string): string {
  return error instanceof ApiError ? error.message : fallback;
}

export function useResearch() {
  const [summary, setSummary] = useState<ResearchSummary | null>(null);
  const [summaryError, setSummaryError] = useState<string | null>(null);
  const [filters, setFiltersState] = useState<ExperimentFilters>({ source: "", status: "" });
  const [offset, setOffset] = useState(0);
  const [page, setPage] = useState<ExperimentPage | null>(null);
  const [pageError, setPageError] = useState<string | null>(null);
  const [catalog, setCatalog] = useState<BenchmarkCatalog | null>(null);
  const [llmConfigured, setLlmConfigured] = useState<boolean | null>(null);
  const [run, setRun] = useState<BenchmarkRunResult | null>(null);
  const [running, setRunning] = useState(false);
  const [runError, setRunError] = useState<string | null>(null);

  const refreshSummary = useCallback(async () => {
    try {
      setSummary(await getResearchSummary());
      setSummaryError(null);
    } catch (error) {
      setSummaryError(message(error, "Could not load the research summary."));
    }
  }, []);

  const refreshCatalog = useCallback(async () => {
    try {
      setCatalog(await getBenchmarks());
    } catch {
      setCatalog(null);
    }
  }, []);

  const refreshPage = useCallback(async () => {
    try {
      setPage(await listExperiments(filters, PAGE_SIZE, offset));
      setPageError(null);
    } catch (error) {
      setPageError(message(error, "Could not load experiments."));
    }
  }, [filters, offset]);

  useEffect(() => {
    void refreshSummary();
    void refreshCatalog();
    getHealth()
      .then((health) => setLlmConfigured(health.llm.configured))
      .catch(() => setLlmConfigured(null));
  }, [refreshSummary, refreshCatalog]);

  useEffect(() => {
    void refreshPage();
  }, [refreshPage]);

  const setFilters = useCallback((next: ExperimentFilters) => {
    setFiltersState(next);
    setOffset(0);
  }, []);

  const runBenchmark = useCallback(
    async (body: BenchmarkRunRequest) => {
      setRunning(true);
      setRunError(null);
      try {
        setRun(await runBenchmarks(body));
      } catch (error) {
        if (error instanceof ApiError && error.code === "configuration_error") {
          setLlmConfigured(false);
        }
        setRunError(message(error, "The benchmark run failed."));
      } finally {
        setRunning(false);
        void refreshSummary();
        void refreshCatalog();
        void refreshPage();
      }
    },
    [refreshSummary, refreshCatalog, refreshPage],
  );

  return {
    summary,
    summaryError,
    filters,
    setFilters,
    offset,
    setOffset,
    page,
    pageError,
    catalog,
    llmConfigured,
    run,
    running,
    runError,
    runBenchmark,
  };
}
