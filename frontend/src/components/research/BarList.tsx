type BarListProps = {
  title: string;
  data: Record<string, number>;
  n: number;
  testId: string;
  numericKeys?: boolean;
};

/** Horizontal bars for counts. Values are shown as stored counts, never rescaled. */
export function BarList({ title, data, n, testId, numericKeys = false }: BarListProps) {
  const entries = Object.entries(data).sort(([left], [right]) =>
    numericKeys ? Number(left) - Number(right) : left.localeCompare(right),
  );
  const max = Math.max(1, ...entries.map(([, value]) => value));
  return (
    <figure data-testid={testId}>
      <figcaption className="flex items-baseline justify-between text-sm font-semibold text-navy">
        <span>{title}</span>
        <span className="font-mono text-xs font-normal text-ink/60">n={n} circuits</span>
      </figcaption>
      {entries.length === 0 ? (
        <p className="mt-3 text-sm text-ink/60">No validated circuits yet.</p>
      ) : (
        <ul className="mt-3 space-y-2">
          {entries.map(([key, value]) => (
            <li key={key} className="grid grid-cols-[4rem_1fr_3rem] items-center gap-2 text-xs">
              <span className="font-mono">{key}</span>
              <span className="h-2 rounded-full bg-line" aria-hidden="true">
                <span className="block h-2 rounded-full bg-navy" style={{ width: `${(value / max) * 100}%` }} />
              </span>
              <span className="text-right font-mono">{value}</span>
            </li>
          ))}
        </ul>
      )}
    </figure>
  );
}
