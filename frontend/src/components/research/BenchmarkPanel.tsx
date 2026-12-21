import { useState } from "react";
import type { BenchmarkCatalog, BenchmarkMode, BenchmarkRunRequest, BenchmarkRunResult } from "../../types/research";
import { formatTime, formatTvd } from "./format";

type BenchmarkPanelProps = {
  catalog: BenchmarkCatalog | null;
  llmConfigured: boolean | null;
  run: BenchmarkRunResult | null;
  running: boolean;
  error: string | null;
  onRun: (body: BenchmarkRunRequest) => void;
  onOpenExperiment: (id: string) => void;
};

function ModeBadge({ mode }: { mode: BenchmarkMode }) {
  return mode === "reference" ? (
    <span className="inline-flex rounded-full bg-copper/10 px-2.5 py-1 text-xs font-semibold text-copper">
      Reference self-check — not LLM performance
    </span>
  ) : (
    <span className="inline-flex rounded-full bg-navy/10 px-2.5 py-1 text-xs font-semibold text-navy">
      Live LLM benchmark
    </span>
  );
}

function Check({ value }: { value: boolean | null }) {
  if (value === null) {
    return <span className="text-ink/40">—</span>;
  }
  return value ? <span className="font-semibold text-pine">yes</span> : <span className="font-semibold text-red-800">no</span>;
}

function multiset(item: Record<string, number>): string {
  return Object.entries(item)
    .map(([gate, count]) => `${gate}×${count}`)
    .join(", ");
}

export function BenchmarkPanel({
  catalog,
  llmConfigured,
  run,
  running,
  error,
  onRun,
  onOpenExperiment,
}: BenchmarkPanelProps) {
  const [mode, setMode] = useState<BenchmarkMode>("reference");
  const [shots, setShots] = useState("1000");
  const [seed, setSeed] = useState("1234");
  const llmDisabled = llmConfigured === false;
  const effectiveMode: BenchmarkMode = llmDisabled ? "reference" : mode;

  function submit() {
    const body: BenchmarkRunRequest = { mode: effectiveMode };
    if (shots.trim()) body.shots = Number(shots);
    if (seed.trim()) body.seed = Number(seed);
    onRun(body);
  }

  return (
    <section className="panel" aria-labelledby="benchmark-heading">
      <h2 id="benchmark-heading" className="font-serif text-xl text-navy">
        Benchmarks
      </h2>
      <p className="mt-2 max-w-3xl text-sm leading-relaxed text-ink/75">
        Reference mode runs the predefined reference circuits through validation and Qiskit Aer. It checks the
        pipeline and says nothing about LLM accuracy. LLM mode sends each prompt to the configured model. Structural
        match and functional verification are reported separately: passing validation is not correctness.
        {catalog ? ` Functional check: exact TVD ≤ ${catalog.tolerance}.` : ""}
      </p>

      {catalog ? (
        <ul className="mt-4 grid gap-3 md:grid-cols-2" data-testid="benchmark-cases">
          {catalog.cases.map((item) => (
            <li key={item.id} className="rounded-lg border border-line bg-card px-4 py-3 text-sm">
              <div className="flex items-baseline justify-between gap-2">
                <span className="font-semibold text-navy">{item.title}</span>
                <span className="font-mono text-xs text-ink/50">{item.id}</span>
              </div>
              <p className="mt-1 text-ink/75">{item.prompt}</p>
              <p className="mt-2 font-mono text-xs text-ink/60">
                {item.expected.num_qubits}q · gates {item.expected.gate_multisets.map(multiset).join(" or ")} · ideal{" "}
                {Object.entries(item.ideal_distribution)
                  .map(([bits, p]) => `${bits}:${p}`)
                  .join(" ")}
              </p>
            </li>
          ))}
        </ul>
      ) : null}

      <div className="mt-5 flex flex-wrap items-end gap-4 text-sm">
        <fieldset className="flex flex-col gap-1">
          <legend className="text-xs font-semibold uppercase tracking-wide text-ink/55">Mode</legend>
          <div className="flex gap-3 pt-1">
            <label className="flex items-center gap-1.5">
              <input
                type="radio"
                name="benchmark-mode"
                value="reference"
                checked={effectiveMode === "reference"}
                onChange={() => setMode("reference")}
              />
              Reference (no key needed)
            </label>
            <label className={`flex items-center gap-1.5 ${llmDisabled ? "text-ink/40" : ""}`}>
              <input
                type="radio"
                name="benchmark-mode"
                value="llm"
                disabled={llmDisabled}
                checked={effectiveMode === "llm"}
                onChange={() => setMode("llm")}
              />
              LLM
            </label>
          </div>
        </fieldset>
        <label className="flex flex-col gap-1">
          <span className="text-xs font-semibold uppercase tracking-wide text-ink/55">Shots</span>
          <input
            aria-label="Benchmark shots"
            className="w-24 rounded-md border border-line bg-card px-2 py-1"
            inputMode="numeric"
            value={shots}
            onChange={(event) => setShots(event.target.value)}
          />
        </label>
        <label className="flex flex-col gap-1">
          <span className="text-xs font-semibold uppercase tracking-wide text-ink/55">Seed</span>
          <input
            aria-label="Benchmark seed"
            className="w-28 rounded-md border border-line bg-card px-2 py-1"
            inputMode="numeric"
            value={seed}
            onChange={(event) => setSeed(event.target.value)}
          />
        </label>
        <button
          type="button"
          onClick={submit}
          disabled={running}
          className="rounded-md bg-navy px-4 py-2 font-semibold text-white disabled:opacity-50"
        >
          {running ? "Running…" : "Run benchmarks"}
        </button>
      </div>
      {llmDisabled ? (
        <p className="mt-2 text-sm text-copper" role="note">
          LLM mode is unavailable: GROQ_API_KEY is not configured on the backend. Reference mode still works.
        </p>
      ) : null}
      {error ? (
        <p className="mt-2 text-sm text-red-800" role="alert">
          {error}
        </p>
      ) : null}

      {run ? (
        <div className="mt-6" data-testid="benchmark-result">
          <div className="flex flex-wrap items-center gap-2">
            <ModeBadge mode={run.mode} />
            <span className="text-xs text-ink/60">
              run {run.run_id.slice(0, 8)} · seed {run.seed} · {run.shots} shots
              {run.llm_model ? ` · ${run.llm_provider}/${run.llm_model}` : ""}
            </span>
          </div>
          <p className="mt-2 text-sm text-ink/75">{run.label}</p>
          {run.summary ? (
            <p className="mt-1 text-sm font-semibold text-navy">
              Functionally verified {run.summary.totals.functionally_verified.count} of{" "}
              {run.summary.totals.functionally_verified.n} · structurally matching{" "}
              {run.summary.totals.structurally_matching.count} of {run.summary.totals.structurally_matching.n}
            </p>
          ) : null}
          <div className="mt-3 overflow-x-auto">
            <table className="w-full min-w-[44rem] text-left text-sm">
              <thead className="border-b border-line text-xs uppercase tracking-wide text-ink/55">
                <tr>
                  <th className="py-2 pr-3">Case</th>
                  <th className="py-2 pr-3">Status</th>
                  <th className="py-2 pr-3">State</th>
                  <th className="py-2 pr-3">Structural</th>
                  <th className="py-2 pr-3">Functional</th>
                  <th className="py-2 pr-3">Exact TVD</th>
                  <th className="py-2 pr-3">Sampled TVD (n)</th>
                  <th className="py-2">Record</th>
                </tr>
              </thead>
              <tbody>
                {run.cases.map((item) => (
                  <tr key={`${item.benchmark_id}-${item.repeat}`} className="border-b border-line/60" data-testid="benchmark-case-row">
                    <td className="py-2 pr-3 font-mono">
                      {item.benchmark_id}
                      {run.repeats > 1 ? ` #${item.repeat + 1}` : ""}
                    </td>
                    <td className="py-2 pr-3">
                      {item.status}
                      {item.error_code ? <span className="block font-mono text-xs text-red-800">{item.error_code}</span> : null}
                    </td>
                    <td className="py-2 pr-3 font-mono text-xs">{item.state ?? "—"}</td>
                    <td className="py-2 pr-3">
                      <Check value={item.structurally_matching} />
                    </td>
                    <td className="py-2 pr-3">
                      <Check value={item.functionally_verified} />
                    </td>
                    <td className="py-2 pr-3 font-mono">{formatTvd(item.exact_tvd)}</td>
                    <td className="py-2 pr-3 font-mono">
                      {formatTvd(item.sampled_tvd)} {item.sampled_n !== null ? `(n=${item.sampled_n})` : ""}
                    </td>
                    <td className="py-2">
                      <button
                        type="button"
                        className="text-navy underline underline-offset-2"
                        onClick={() => onOpenExperiment(item.experiment_id)}
                      >
                        details
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      ) : null}

      {catalog && catalog.recent_runs.length > 0 ? (
        <div className="mt-6">
          <h3 className="text-sm font-semibold text-navy">Recent runs</h3>
          <ul className="mt-2 space-y-1 text-sm" data-testid="recent-runs">
            {catalog.recent_runs.map((item) => (
              <li key={item.run_id} className="flex flex-wrap items-center gap-2">
                <span className="font-mono text-xs text-ink/60">{formatTime(item.created_at)}</span>
                <ModeBadge mode={item.mode} />
                {item.summary ? (
                  <span>
                    verified {item.summary.totals.functionally_verified.count}/{item.summary.totals.functionally_verified.n}
                  </span>
                ) : (
                  <span className="text-red-800">
                    {item.status}
                    {item.error_code ? `: ${item.error_code}` : ""}
                  </span>
                )}
              </li>
            ))}
          </ul>
        </div>
      ) : null}
    </section>
  );
}
