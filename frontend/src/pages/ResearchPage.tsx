import { useCallback, useState } from "react";
import { BarList } from "../components/research/BarList";
import { BenchmarkPanel } from "../components/research/BenchmarkPanel";
import { ExperimentDrawer } from "../components/research/ExperimentDrawer";
import { ExperimentTable } from "../components/research/ExperimentTable";
import { SummaryCards } from "../components/research/SummaryCards";
import { formatNumber, formatPercent } from "../components/research/format";
import { PAGE_SIZE, useResearch } from "../hooks/useResearch";
import { exportUrl } from "../services/research";
import type { SummaryGroupKey } from "../types/research";

const GROUP_TABS: { key: SummaryGroupKey; label: string }[] = [
  { key: "live_llm", label: "Live LLM" },
  { key: "direct_simulation", label: "Direct simulations" },
  { key: "benchmark_reference", label: "Benchmark: reference self-check" },
  { key: "benchmark_llm", label: "Benchmark: LLM" },
];

export function ResearchPage() {
  const research = useResearch();
  const [group, setGroup] = useState<SummaryGroupKey>("live_llm");
  const [selected, setSelected] = useState<string | null>(null);
  const closeDrawer = useCallback(() => setSelected(null), []);
  const block = research.summary?.groups[group] ?? null;

  return (
    <div className="mx-auto max-w-6xl space-y-6 px-4 py-8 sm:px-6 lg:px-8">
      <header>
        <p className="text-xs font-semibold uppercase tracking-[0.18em] text-copper">Research</p>
        <h1 className="mt-1 font-serif text-4xl font-medium tracking-tight text-navy">Research Experiments</h1>
        <p className="mt-3 max-w-3xl text-base leading-relaxed text-ink/80">
          Every generate, simulate, file prompt, and benchmark attempt is stored as one record, including failures.
          All numbers here are computed from those records, and each one shows its sample size n. Benchmark results
          and live LLM traffic are summarized separately and never combined.
        </p>
      </header>

      <section className="panel" aria-labelledby="summary-heading">
        <h2 id="summary-heading" className="font-serif text-xl text-navy">
          Summary
        </h2>
        <div role="tablist" aria-label="Result group" className="mt-3 flex flex-wrap gap-2">
          {GROUP_TABS.map((tab) => (
            <button
              key={tab.key}
              type="button"
              role="tab"
              aria-selected={group === tab.key}
              onClick={() => setGroup(tab.key)}
              className={`rounded-md border px-3 py-1.5 text-sm font-semibold ${
                group === tab.key ? "border-navy bg-navy text-white" : "border-line text-ink/70 hover:text-navy"
              }`}
            >
              {tab.label}
            </button>
          ))}
        </div>
        {research.summaryError ? (
          <p className="mt-4 text-sm text-copper" role="status">
            {research.summaryError}
          </p>
        ) : null}
        {block ? (
          <div className="mt-4 space-y-5">
            <p className="text-sm text-ink/70" data-testid="group-label">
              {block.label}
            </p>
            <SummaryCards block={block} />
            <p className="text-xs text-ink/60">
              Validation success rate {formatPercent(block.validation_success_rate.value)} (n=
              {block.validation_success_rate.n}) · simulation success rate{" "}
              {formatPercent(block.simulation_success_rate.value)} (n={block.simulation_success_rate.n}) · median
              generation latency {formatNumber(block.generation_latency_ms.median, 1)} ms (n=
              {block.generation_latency_ms.n})
            </p>
            {block.benchmark ? (
              <p className="text-sm font-semibold text-navy" data-testid="group-benchmark">
                Structurally matching {block.benchmark.structurally_matching.count} of{" "}
                {block.benchmark.structurally_matching.n} · functionally verified{" "}
                {block.benchmark.functionally_verified.count} of {block.benchmark.functionally_verified.n}
              </p>
            ) : null}
            <div className="grid gap-6 md:grid-cols-3">
              <BarList
                title="Gate frequency"
                data={block.gates.frequency}
                n={block.gates.n_circuits}
                testId="gate-frequency"
              />
              <div>
                <BarList
                  title="Qubits per circuit"
                  data={block.qubits.distribution}
                  n={block.qubits.n}
                  testId="qubit-distribution"
                  numericKeys
                />
                <p className="mt-2 text-xs text-ink/60">
                  mean {formatNumber(block.qubits.mean)} · max {block.qubits.max ?? "—"}
                </p>
              </div>
              <div>
                <BarList
                  title="Circuit depth"
                  data={block.depth.distribution}
                  n={block.depth.n}
                  testId="depth-distribution"
                  numericKeys
                />
                <p className="mt-2 text-xs text-ink/60">
                  mean {formatNumber(block.depth.mean)} · max {block.depth.max ?? "—"} · measurements included
                </p>
              </div>
            </div>
          </div>
        ) : null}
      </section>

      <BenchmarkPanel
        catalog={research.catalog}
        llmConfigured={research.llmConfigured}
        run={research.run}
        running={research.running}
        error={research.runError}
        onRun={(body) => {
          void research.runBenchmark(body);
        }}
        onOpenExperiment={setSelected}
      />

      <ExperimentTable
        page={research.page}
        error={research.pageError}
        filters={research.filters}
        pageSize={PAGE_SIZE}
        offset={research.offset}
        exportHref={exportUrl(research.filters)}
        onFiltersChange={research.setFilters}
        onOffsetChange={research.setOffset}
        onSelect={setSelected}
      />

      {selected ? <ExperimentDrawer experimentId={selected} onClose={closeDrawer} /> : null}
    </div>
  );
}
