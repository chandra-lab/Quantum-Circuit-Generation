import { useEffect, useState, type ReactNode } from "react";
import { ApiError } from "../../services/api";
import { getExperiment } from "../../services/research";
import type { Experiment } from "../../types/research";
import { Histogram } from "../Histogram";
import { ProbabilityBars } from "../ProbabilityBars";
import { SOURCE_LABELS, formatMs, formatTime } from "./format";

type ExperimentDrawerProps = {
  experimentId: string;
  onClose: () => void;
};

function Field({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div>
      <dt className="text-xs font-semibold uppercase tracking-wide text-ink/55">{label}</dt>
      <dd className="mt-0.5 break-words text-sm">{children ?? "—"}</dd>
    </div>
  );
}

function Json({ value }: { value: unknown }) {
  return (
    <pre className="max-h-72 overflow-auto rounded-lg bg-ink px-4 py-3 font-mono text-xs leading-relaxed text-paper">
      {JSON.stringify(value, null, 2)}
    </pre>
  );
}

export function ExperimentDrawer({ experimentId, onClose }: ExperimentDrawerProps) {
  const [experiment, setExperiment] = useState<Experiment | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    setExperiment(null);
    setError(null);
    getExperiment(experimentId)
      .then((value) => active && setExperiment(value))
      .catch((caught: unknown) => {
        if (active) {
          setError(caught instanceof ApiError ? caught.message : "Could not load this experiment.");
        }
      });
    return () => {
      active = false;
    };
  }, [experimentId]);

  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        onClose();
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);

  return (
    <div className="fixed inset-0 z-40 flex justify-end bg-ink/30" onClick={onClose}>
      <aside
        role="dialog"
        aria-modal="true"
        aria-label="Experiment details"
        className="h-full w-full max-w-2xl overflow-y-auto bg-paper p-6 shadow-card"
        onClick={(event) => event.stopPropagation()}
      >
        <div className="flex items-start justify-between gap-4">
          <div>
            <h2 className="font-serif text-2xl text-navy">Experiment</h2>
            <p className="mt-1 font-mono text-xs text-ink/60">{experimentId}</p>
          </div>
          <button type="button" className="rounded-md border border-line px-3 py-1 text-sm" onClick={onClose}>
            Close
          </button>
        </div>

        {error ? <p className="mt-6 text-sm text-copper">{error}</p> : null}
        {!experiment && !error ? <p className="mt-6 text-sm text-ink/60">Loading…</p> : null}

        {experiment ? (
          <div className="mt-6 space-y-6">
            <dl className="grid grid-cols-2 gap-4">
              <Field label="Time">{formatTime(experiment.created_at)}</Field>
              <Field label="Source">
                {SOURCE_LABELS[experiment.source] ?? experiment.source}
                {experiment.benchmark_mode ? ` (${experiment.benchmark_mode} mode)` : ""}
              </Field>
              <Field label="Status">
                {experiment.status}
                {experiment.http_status ? ` (HTTP ${experiment.http_status})` : ""}
              </Field>
              <Field label="Endpoint">{experiment.endpoint}</Field>
              <Field label="LLM">
                {experiment.llm_provider ? `${experiment.llm_provider} / ${experiment.llm_model}` : "not used"}
              </Field>
              <Field label="Vision model">{experiment.llm_vision_model ?? "not used"}</Field>
              <Field label="Generation">
                {experiment.generation_status} · {formatMs(experiment.generation_latency_ms)}
                {experiment.llm_attempts ? ` · ${experiment.llm_attempts} attempt(s)` : ""}
              </Field>
              <Field label="Validation">{experiment.validation_status}</Field>
              <Field label="Simulation">
                {experiment.simulation_status} · {formatMs(experiment.simulation_latency_ms)}
              </Field>
              <Field label="Shots / seed">
                {experiment.shots ?? "—"} / {experiment.seed ?? "unseeded"}
              </Field>
              <Field label="Qubits / clbits / depth">
                {experiment.num_qubits ?? "—"} / {experiment.num_clbits ?? "—"} / {experiment.depth ?? "—"}
              </Field>
              <Field label="Gate counts">
                {experiment.gate_counts
                  ? Object.entries(experiment.gate_counts)
                      .map(([gate, count]) => `${gate}×${count}`)
                      .join(", ") || "none"
                  : "—"}
              </Field>
              {experiment.run_id ? <Field label="Benchmark run">{experiment.run_id}</Field> : null}
              {experiment.benchmark_id ? <Field label="Benchmark case">{experiment.benchmark_id}</Field> : null}
              {experiment.reference_id ? <Field label="Reference example">{experiment.reference_id}</Field> : null}
              <Field label="App version">
                {experiment.app_version ?? "—"}
                {experiment.git_sha ? ` (${experiment.git_sha})` : ""}
              </Field>
            </dl>

            <section>
              <h3 className="text-sm font-semibold text-navy">Prompt</h3>
              <p className="mt-1 whitespace-pre-wrap rounded-lg border border-line bg-card px-4 py-3 text-sm">
                {experiment.prompt ?? "—"}
              </p>
              {experiment.input_meta ? (
                <div className="mt-2">
                  <Json value={experiment.input_meta} />
                </div>
              ) : null}
            </section>

            {experiment.error_code ? (
              <section className="rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-900">
                <h3 className="font-semibold">
                  Error at {experiment.error_stage}: {experiment.error_code}
                </h3>
                <p className="mt-1">{experiment.error_message}</p>
              </section>
            ) : null}

            {experiment.validation_errors.length > 0 ? (
              <section>
                <h3 className="text-sm font-semibold text-navy">Validation errors</h3>
                <ul className="mt-1 list-disc space-y-1 pl-5 font-mono text-xs">
                  {experiment.validation_errors.map((item) => (
                    <li key={item}>{item}</li>
                  ))}
                </ul>
              </section>
            ) : null}

            <section>
              <h3 className="text-sm font-semibold text-navy">Circuit JSON</h3>
              <div className="mt-1">
                {experiment.circuit_spec ? <Json value={experiment.circuit_spec} /> : <p className="text-sm">—</p>}
              </div>
            </section>

            {experiment.counts ? (
              <section className="grid gap-6 sm:grid-cols-2">
                <div>
                  <h3 className="text-sm font-semibold text-navy">Counts</h3>
                  <Histogram counts={experiment.counts} />
                </div>
                <div>
                  <h3 className="text-sm font-semibold text-navy">Probabilities</h3>
                  <div className="mt-2">
                    <ProbabilityBars probabilities={experiment.probabilities ?? {}} />
                  </div>
                </div>
              </section>
            ) : null}

            {experiment.evaluation ? (
              <section>
                <h3 className="text-sm font-semibold text-navy">Benchmark evaluation</h3>
                <div className="mt-1">
                  <Json value={experiment.evaluation} />
                </div>
              </section>
            ) : null}
          </div>
        ) : null}
      </aside>
    </div>
  );
}
