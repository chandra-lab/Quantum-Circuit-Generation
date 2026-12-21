import type { SummaryBlock } from "../../types/research";
import { formatMs } from "./format";

type Card = { label: string; value: string; n: number; note: string };

function cards(block: SummaryBlock): Card[] {
  const { generation, validation, simulation } = block.stages;
  return [
    { label: "Total experiments", value: String(block.n), n: block.n, note: "records in this group" },
    {
      label: "Successful generations",
      value: generation.attempted ? String(generation.succeeded) : "—",
      n: generation.attempted,
      note: "of LLM generation attempts",
    },
    {
      label: "Validation failures",
      value: validation.attempted ? String(validation.failed) : "—",
      n: validation.attempted,
      note: "of circuits validated",
    },
    {
      label: "Simulation failures",
      value: simulation.attempted ? String(simulation.failed) : "—",
      n: simulation.attempted,
      note: "of simulations run",
    },
    {
      label: "Avg generation latency",
      value: formatMs(block.generation_latency_ms.mean),
      n: block.generation_latency_ms.n,
      note: "successful generations",
    },
    {
      label: "Avg simulation latency",
      value: formatMs(block.simulation_latency_ms.mean),
      n: block.simulation_latency_ms.n,
      note: "successful simulations",
    },
  ];
}

export function SummaryCards({ block }: { block: SummaryBlock }) {
  return (
    <dl className="grid grid-cols-2 gap-3 md:grid-cols-3 xl:grid-cols-6">
      {cards(block).map((card) => (
        <div key={card.label} className="rounded-lg border border-line bg-card px-4 py-3" data-testid="summary-card">
          <dt className="text-xs font-semibold uppercase tracking-wide text-ink/55">{card.label}</dt>
          <dd className="mt-1 font-serif text-2xl text-navy">{card.value}</dd>
          <dd className="mt-1 text-xs text-ink/60">
            <span className="font-mono">n={card.n}</span> {card.note}
          </dd>
        </div>
      ))}
    </dl>
  );
}
