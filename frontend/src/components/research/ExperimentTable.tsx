import type { ExperimentFilters, ExperimentPage, ExperimentSource, ExperimentStatus } from "../../types/research";
import { SOURCE_LABELS, formatMs, formatTime } from "./format";

type ExperimentTableProps = {
  page: ExperimentPage | null;
  error: string | null;
  filters: ExperimentFilters;
  pageSize: number;
  offset: number;
  exportHref: string;
  onFiltersChange: (filters: ExperimentFilters) => void;
  onOffsetChange: (offset: number) => void;
  onSelect: (id: string) => void;
};

const SOURCES = Object.keys(SOURCE_LABELS) as ExperimentSource[];

export function ExperimentTable({
  page,
  error,
  filters,
  pageSize,
  offset,
  exportHref,
  onFiltersChange,
  onOffsetChange,
  onSelect,
}: ExperimentTableProps) {
  const total = page?.total ?? 0;
  const first = total === 0 ? 0 : offset + 1;
  const last = Math.min(offset + pageSize, total);

  return (
    <section className="panel" aria-labelledby="history-heading">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <h2 id="history-heading" className="font-serif text-xl text-navy">
          Experiment history
        </h2>
        <div className="flex flex-wrap items-end gap-3 text-sm">
          <label className="flex flex-col gap-1">
            <span className="text-xs font-semibold uppercase tracking-wide text-ink/55">Source</span>
            <select
              aria-label="Filter by source"
              className="rounded-md border border-line bg-card px-2 py-1"
              value={filters.source}
              onChange={(event) => onFiltersChange({ ...filters, source: event.target.value as ExperimentSource | "" })}
            >
              <option value="">All sources</option>
              {SOURCES.map((source) => (
                <option key={source} value={source}>
                  {SOURCE_LABELS[source]}
                </option>
              ))}
            </select>
          </label>
          <label className="flex flex-col gap-1">
            <span className="text-xs font-semibold uppercase tracking-wide text-ink/55">Status</span>
            <select
              aria-label="Filter by status"
              className="rounded-md border border-line bg-card px-2 py-1"
              value={filters.status}
              onChange={(event) => onFiltersChange({ ...filters, status: event.target.value as ExperimentStatus | "" })}
            >
              <option value="">All statuses</option>
              <option value="succeeded">Succeeded</option>
              <option value="failed">Failed</option>
            </select>
          </label>
          <a
            href={exportHref}
            download="experiments.jsonl"
            className="rounded-md border border-navy px-3 py-1.5 font-semibold text-navy hover:bg-navy hover:text-white"
          >
            Export JSONL
          </a>
        </div>
      </div>

      {error ? (
        <p className="mt-4 text-sm text-copper" role="status">
          {error}
        </p>
      ) : null}

      <div className="mt-4 overflow-x-auto">
        <table className="w-full min-w-[56rem] text-left text-sm">
          <thead className="border-b border-line text-xs uppercase tracking-wide text-ink/55">
            <tr>
              <th className="py-2 pr-3">Time</th>
              <th className="py-2 pr-3">Source</th>
              <th className="py-2 pr-3">Status</th>
              <th className="py-2 pr-3">Prompt</th>
              <th className="py-2 pr-3">Qubits</th>
              <th className="py-2 pr-3">Gates</th>
              <th className="py-2 pr-3">Depth</th>
              <th className="py-2 pr-3">Generation</th>
              <th className="py-2 pr-3">Simulation</th>
              <th className="py-2">Error</th>
            </tr>
          </thead>
          <tbody>
            {page?.items.map((item) => (
              <tr key={item.id} className="border-b border-line/60 align-top hover:bg-paper" data-testid="experiment-row">
                <td className="py-2 pr-3 whitespace-nowrap">
                  <button
                    type="button"
                    className="text-left text-navy underline decoration-line underline-offset-2 hover:decoration-navy"
                    onClick={() => onSelect(item.id)}
                    aria-label={`Open experiment ${item.id}`}
                  >
                    {formatTime(item.created_at)}
                  </button>
                </td>
                <td className="py-2 pr-3 whitespace-nowrap">
                  {SOURCE_LABELS[item.source] ?? item.source}
                  {item.benchmark_mode ? <span className="ml-1 text-xs text-ink/55">({item.benchmark_mode})</span> : null}
                </td>
                <td className="py-2 pr-3">
                  <span
                    className={`rounded-full px-2 py-0.5 text-xs font-semibold ${
                      item.status === "succeeded" ? "bg-pine/10 text-pine" : "bg-red-100 text-red-900"
                    }`}
                  >
                    {item.status}
                  </span>
                </td>
                <td className="max-w-xs truncate py-2 pr-3" title={item.prompt ?? ""}>
                  {item.prompt ?? <span className="text-ink/40">—</span>}
                </td>
                <td className="py-2 pr-3 font-mono">{item.num_qubits ?? "—"}</td>
                <td className="py-2 pr-3 font-mono">{item.gate_count ?? "—"}</td>
                <td className="py-2 pr-3 font-mono">{item.depth ?? "—"}</td>
                <td className="py-2 pr-3 font-mono whitespace-nowrap">{formatMs(item.generation_latency_ms)}</td>
                <td className="py-2 pr-3 font-mono whitespace-nowrap">{formatMs(item.simulation_latency_ms)}</td>
                <td className="py-2 font-mono text-xs">
                  {item.error_code ? `${item.error_stage ?? "?"}: ${item.error_code}` : ""}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
        {page && page.items.length === 0 ? (
          <p className="py-6 text-center text-sm text-ink/60">No experiments match these filters yet.</p>
        ) : null}
      </div>

      <div className="mt-4 flex items-center justify-between text-sm">
        <span className="text-ink/60" data-testid="page-range">
          Showing {first}–{last} of {total}
        </span>
        <div className="flex gap-2">
          <button
            type="button"
            className="rounded-md border border-line px-3 py-1 disabled:opacity-40"
            disabled={offset === 0}
            onClick={() => onOffsetChange(Math.max(0, offset - pageSize))}
          >
            Previous
          </button>
          <button
            type="button"
            className="rounded-md border border-line px-3 py-1 disabled:opacity-40"
            disabled={offset + pageSize >= total}
            onClick={() => onOffsetChange(offset + pageSize)}
          >
            Next
          </button>
        </div>
      </div>
    </section>
  );
}
