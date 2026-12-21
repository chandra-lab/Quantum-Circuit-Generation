import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import App from "../App";
import { routeFromHash } from "../hooks/useHashRoute";
import type {
  BenchmarkCatalog,
  BenchmarkRunResult,
  Experiment,
  ExperimentPage,
  ResearchSummary,
  SummaryBlock,
} from "../types/research";
import { ResearchPage } from "./ResearchPage";

function block(overrides: Partial<SummaryBlock> = {}): SummaryBlock {
  return {
    n: 0,
    succeeded: 0,
    failed: 0,
    stages: {
      generation: { attempted: 0, succeeded: 0, failed: 0 },
      validation: { attempted: 0, succeeded: 0, failed: 0 },
      simulation: { attempted: 0, succeeded: 0, failed: 0 },
    },
    failures_by_stage: {},
    validation_success_rate: { value: null, count: 0, n: 0 },
    simulation_success_rate: { value: null, count: 0, n: 0 },
    generation_latency_ms: { mean: null, median: null, max: null, n: 0 },
    simulation_latency_ms: { mean: null, median: null, max: null, n: 0 },
    gates: { frequency: {}, n_circuits: 0 },
    qubits: { mean: null, median: null, max: null, n: 0, distribution: {} },
    depth: { mean: null, median: null, max: null, n: 0, distribution: {} },
    ...overrides,
  };
}

const summary: ResearchSummary = {
  filters: { source: null, since: null, until: null },
  total_records: 9,
  groups: {
    live_llm: {
      label: "Live LLM traffic (typed and file prompts)",
      ...block({
        n: 5,
        succeeded: 3,
        failed: 2,
        stages: {
          generation: { attempted: 4, succeeded: 3, failed: 1 },
          validation: { attempted: 3, succeeded: 2, failed: 1 },
          simulation: { attempted: 2, succeeded: 2, failed: 0 },
        },
        generation_latency_ms: { mean: 812.5, median: 800, max: 900, n: 3 },
        simulation_latency_ms: { mean: 41.25, median: 40, max: 50, n: 2 },
        gates: { frequency: { cx: 3, h: 2 }, n_circuits: 2 },
        qubits: { mean: 2.5, median: 2.5, max: 3, n: 2, distribution: { "2": 1, "3": 1 } },
        depth: { mean: 3.5, median: 3.5, max: 4, n: 2, distribution: { "3": 1, "4": 1 } },
      }),
    },
    direct_simulation: { label: "Direct simulations (user specs and reference examples, no LLM)", ...block() },
    benchmark_reference: {
      label: "Benchmark, reference mode (pipeline self-check, not LLM performance)",
      ...block({
        n: 4,
        succeeded: 4,
        stages: {
          generation: { attempted: 0, succeeded: 0, failed: 0 },
          validation: { attempted: 4, succeeded: 4, failed: 0 },
          simulation: { attempted: 4, succeeded: 4, failed: 0 },
        },
        simulation_latency_ms: { mean: 12, median: 12, max: 14, n: 4 },
        benchmark: {
          n: 4,
          structurally_matching: { value: 1, count: 4, n: 4 },
          functionally_verified: { value: 1, count: 4, n: 4 },
        },
      }),
    },
    benchmark_llm: { label: "Benchmark, LLM mode", ...block() },
  },
  by_source: {
    live_llm: block(),
    file_prompt: block(),
    direct_simulate: block(),
    reference_example: block(),
    benchmark: block(),
  },
};

const page: ExperimentPage = {
  total: 45,
  limit: 20,
  offset: 0,
  items: [
    {
      id: "exp-1",
      created_at: "2026-12-01T10:00:00+00:00",
      source: "live_llm",
      status: "failed",
      endpoint: "/api/circuits/generate-and-simulate",
      http_status: 422,
      run_id: null,
      benchmark_id: null,
      benchmark_mode: null,
      reference_id: null,
      prompt: "Make a Toffoli",
      llm_provider: "groq",
      llm_model: "openai/gpt-oss-20b",
      generation_status: "succeeded",
      validation_status: "failed",
      simulation_status: "not_reached",
      num_qubits: null,
      gate_count: null,
      depth: null,
      shots: null,
      generation_latency_ms: 900,
      simulation_latency_ms: null,
      error_stage: "validation",
      error_code: "validation_error",
    },
  ],
};

const detail: Experiment = {
  ...page.items[0],
  input_meta: null,
  llm_vision_model: null,
  llm_attempts: 3,
  circuit_spec: { circuit_name: "Toffoli attempt", gates: [{ gate: "ccx", qubits: [0] }] },
  validation_errors: ["gates.0.gate: unsupported gate 'ccx'"],
  num_clbits: null,
  gate_counts: null,
  seed: null,
  counts: null,
  probabilities: null,
  error_message: "unsupported gate 'ccx'",
  evaluation: null,
  app_version: "0.1.0",
  git_sha: null,
};

const catalog: BenchmarkCatalog = {
  tracking_enabled: true,
  version: 1,
  tolerance: 1e-6,
  validation_criteria: {},
  modes: { reference: "Pipeline self-check", llm: "Live LLM benchmark" },
  cases: ["superposition", "bit-flip", "bell", "ghz-3"].map((id) => ({
    id,
    title: `Case ${id}`,
    prompt: `Prompt for ${id}`,
    reference_example_id: id,
    reference_spec: {},
    expected: { num_qubits: 1, num_clbits: 1, gate_multisets: [{ h: 1 }], measured_qubits: [0] },
    ideal_distribution: { "0": 0.5, "1": 0.5 },
  })),
  recent_runs: [],
};

const runResult: BenchmarkRunResult = {
  run_id: "run-abcdef12",
  created_at: "2026-12-01T10:00:00+00:00",
  mode: "reference",
  status: "completed",
  benchmark_ids: ["superposition", "bit-flip", "bell", "ghz-3"],
  shots: 1000,
  seed: 1234,
  repeats: 1,
  llm_provider: null,
  llm_model: null,
  label: "Pipeline self-check: predefined reference specs run through validation and Qiskit Aer. This does not measure LLM performance.",
  tolerance: 1e-6,
  stored: true,
  error_code: null,
  error_message: null,
  summary: {
    label: "Pipeline self-check",
    totals: {
      n: 4,
      generated: { count: 4, n: 4, rate: 1 },
      validated: { count: 4, n: 4, rate: 1 },
      structurally_matching: { count: 4, n: 4, rate: 1 },
      functionally_verified: { count: 4, n: 4, rate: 1 },
      mean_sampled_tvd: { value: 0.01, n: 4 },
    },
    per_benchmark: {},
  },
  cases: ["superposition", "bit-flip", "bell", "ghz-3"].map((id, index) => ({
    benchmark_id: id,
    repeat: 0,
    seed: 1234,
    experiment_id: `bench-${index}`,
    status: "succeeded",
    error_stage: null,
    error_code: null,
    error_message: null,
    state: "functionally_verified",
    generated: true,
    validated: true,
    structurally_matching: true,
    structural_checks: { num_qubits: true },
    functionally_verified: true,
    exact_tvd: 0,
    tolerance: 1e-6,
    sampled_tvd: 0.012,
    sampled_n: 1000,
  })),
};

type Handler = (url: URL, init?: RequestInit) => Response | undefined;

function json(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), { status });
}

function mockApi({ configured = true, run }: { configured?: boolean; run?: Handler } = {}) {
  const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = new URL(String(input), "http://localhost");
    if (url.pathname === "/api/health") return json({ llm: { provider: "groq", configured, model: "m" } });
    if (url.pathname === "/api/research/summary") return json(summary);
    if (url.pathname === "/api/research/benchmarks") return json(catalog);
    if (url.pathname === "/api/research/experiments") return json({ ...page, offset: Number(url.searchParams.get("offset") ?? 0) });
    if (url.pathname === "/api/research/experiments/exp-1") return json(detail);
    if (url.pathname === "/api/research/benchmarks/run") return run?.(url, init) ?? json(runResult);
    return json({ error: { code: "not_found", message: "not mocked", details: [] } }, 404);
  });
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}

function calls(fetchMock: ReturnType<typeof mockApi>, path: string): URL[] {
  return fetchMock.mock.calls
    .map(([input]) => new URL(String(input), "http://localhost"))
    .filter((url) => url.pathname === path);
}

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  window.location.hash = "";
});

describe("ResearchPage summary", () => {
  it("renders live LLM cards with sample sizes and keeps benchmarks separate", async () => {
    mockApi();
    render(<ResearchPage />);
    const cards = await screen.findAllByTestId("summary-card");
    expect(cards).toHaveLength(6);
    const text = cards.map((card) => card.textContent);
    expect(text[0]).toContain("Total experiments");
    expect(text[0]).toContain("5");
    expect(text[0]).toContain("n=5");
    expect(text[1]).toMatch(/Successful generations3n=4/);
    expect(text[2]).toMatch(/Validation failures1n=3/);
    expect(text[3]).toMatch(/Simulation failures0n=2/);
    expect(text[4]).toContain("812.5 ms");
    expect(text[4]).toContain("n=3");
    expect(text[5]).toContain("41.3 ms");
    expect(screen.getByTestId("group-label").textContent).toMatch(/Live LLM traffic/);
    expect(screen.queryByTestId("group-benchmark")).toBeNull();
    expect(within(screen.getByTestId("gate-frequency")).getByText("n=2 circuits")).toBeTruthy();

    fireEvent.click(screen.getByRole("tab", { name: "Benchmark: reference self-check" }));
    expect(screen.getByTestId("group-label").textContent).toMatch(/not LLM performance/);
    expect(screen.getByTestId("group-benchmark").textContent).toMatch(/functionally verified 4 of 4/);
    const benchCards = screen.getAllByTestId("summary-card").map((card) => card.textContent);
    expect(benchCards[1]).toMatch(/Successful generations—n=0/);
  });
});

describe("ResearchPage history table", () => {
  it("lists experiments, filters, paginates, and opens the detail drawer", async () => {
    const fetchMock = mockApi();
    render(<ResearchPage />);
    const rows = await screen.findAllByTestId("experiment-row");
    expect(rows).toHaveLength(1);
    expect(within(rows[0]).getByText("Make a Toffoli")).toBeTruthy();
    expect(within(rows[0]).getByText("validation: validation_error")).toBeTruthy();
    expect(screen.getByTestId("page-range").textContent).toBe("Showing 1–20 of 45");

    fireEvent.change(screen.getByLabelText("Filter by status"), { target: { value: "failed" } });
    await waitFor(() => expect(calls(fetchMock, "/api/research/experiments").some((url) => url.searchParams.get("status") === "failed")).toBe(true));

    fireEvent.click(screen.getByRole("button", { name: "Next" }));
    await waitFor(() => expect(calls(fetchMock, "/api/research/experiments").some((url) => url.searchParams.get("offset") === "20")).toBe(true));
    await waitFor(() => expect(screen.getByTestId("page-range").textContent).toBe("Showing 21–40 of 45"));

    fireEvent.click(screen.getByRole("button", { name: "Open experiment exp-1" }));
    const drawer = await screen.findByRole("dialog", { name: "Experiment details" });
    await within(drawer).findByText("Toffoli attempt", { exact: false });
    expect(within(drawer).getByText("gates.0.gate: unsupported gate 'ccx'")).toBeTruthy();
    expect(within(drawer).getByText(/Error at validation: validation_error/)).toBeTruthy();
    fireEvent.click(within(drawer).getByRole("button", { name: "Close" }));
    expect(screen.queryByRole("dialog")).toBeNull();
  });
});

describe("ResearchPage benchmarks", () => {
  it("runs reference mode and labels it as a self-check with per-case results", async () => {
    const fetchMock = mockApi();
    render(<ResearchPage />);
    expect(await screen.findByText("Case ghz-3")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Run benchmarks" }));
    const result = await screen.findByTestId("benchmark-result");

    const post = fetchMock.mock.calls.find(([input]) => String(input).endsWith("/api/research/benchmarks/run"));
    expect(post?.[1]?.method).toBe("POST");
    expect(JSON.parse(String(post?.[1]?.body))).toEqual({ mode: "reference", shots: 1000, seed: 1234 });

    expect(within(result).getByText("Reference self-check — not LLM performance")).toBeTruthy();
    expect(within(result).getByText(/does not measure LLM performance/)).toBeTruthy();
    expect(within(result).getByText(/Functionally verified 4 of 4/)).toBeTruthy();
    const rows = within(result).getAllByTestId("benchmark-case-row");
    expect(rows).toHaveLength(4);
    expect(within(rows[2]).getByText("bell")).toBeTruthy();
    expect(within(rows[2]).getByText(/0\.0120 \(n=1000\)/)).toBeTruthy();
    expect(within(rows[2]).getAllByText("yes")).toHaveLength(2);
  });

  it("disables LLM mode with a note when the key is missing", async () => {
    mockApi({ configured: false });
    render(<ResearchPage />);
    expect(await screen.findByRole("note")).toBeTruthy();
    expect(screen.getByRole("note").textContent).toMatch(/GROQ_API_KEY is not configured/);
    expect((screen.getByRole("radio", { name: "LLM" }) as HTMLInputElement).disabled).toBe(true);
  });

  it("shows the configuration error and disables LLM mode after a 503", async () => {
    mockApi({
      run: () =>
        json({ error: { code: "configuration_error", message: "GROQ_API_KEY is not configured.", details: [] } }, 503),
    });
    render(<ResearchPage />);
    const llm = (await screen.findByRole("radio", { name: "LLM" })) as HTMLInputElement;
    await waitFor(() => expect(llm.disabled).toBe(false));
    fireEvent.click(llm);
    fireEvent.click(screen.getByRole("button", { name: "Run benchmarks" }));
    expect((await screen.findByRole("alert")).textContent).toMatch(/GROQ_API_KEY/);
    await waitFor(() => expect(llm.disabled).toBe(true));
    expect(screen.queryByTestId("benchmark-result")).toBeNull();
  });
});

describe("ResearchPage export", () => {
  it("links to the JSONL export with the active filters", async () => {
    mockApi();
    render(<ResearchPage />);
    const link = (await screen.findByRole("link", { name: "Export JSONL" })) as HTMLAnchorElement;
    expect(link.getAttribute("href")).toBe("/api/research/export/jsonl");
    expect(link.hasAttribute("download")).toBe(true);
    fireEvent.change(screen.getByLabelText("Filter by source"), { target: { value: "benchmark" } });
    fireEvent.change(screen.getByLabelText("Filter by status"), { target: { value: "succeeded" } });
    expect(link.getAttribute("href")).toBe("/api/research/export/jsonl?source=benchmark&status=succeeded");
  });
});

describe("navigation", () => {
  it("maps hashes to routes", () => {
    expect(routeFromHash("")).toBe("home");
    expect(routeFromHash("#/")).toBe("home");
    expect(routeFromHash("#/research")).toBe("research");
    expect(routeFromHash("#research")).toBe("research");
  });

  it("opens the research page from the nav", async () => {
    mockApi();
    render(<App />);
    expect(screen.getByRole("heading", { name: /LLM-Based Quantum Circuit Generation/ })).toBeTruthy();
    const link = screen.getByRole("link", { name: "Research Experiments" });
    expect(link.getAttribute("href")).toBe("#/research");
    window.location.hash = "#/research";
    window.dispatchEvent(new HashChangeEvent("hashchange"));
    expect(await screen.findByRole("heading", { name: "Research Experiments" })).toBeTruthy();
    expect(screen.getByRole("link", { name: "Research Experiments" }).getAttribute("aria-current")).toBe("page");
  });
});
