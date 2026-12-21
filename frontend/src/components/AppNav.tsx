import { ROUTE_HASHES, type Route } from "../hooks/useHashRoute";

const LINKS: { route: Route; label: string }[] = [
  { route: "home", label: "Circuit workbench" },
  { route: "research", label: "Research Experiments" },
];

export function AppNav({ route }: { route: Route }) {
  return (
    <nav aria-label="Main" className="border-b border-line bg-card/70">
      <ul className="mx-auto flex max-w-6xl gap-1 px-4 sm:px-6 lg:px-8">
        {LINKS.map((link) => {
          const current = link.route === route;
          return (
            <li key={link.route}>
              <a
                href={ROUTE_HASHES[link.route]}
                aria-current={current ? "page" : undefined}
                className={`inline-block border-b-2 px-3 py-2.5 text-sm font-semibold ${
                  current ? "border-copper text-navy" : "border-transparent text-ink/60 hover:text-navy"
                }`}
              >
                {link.label}
              </a>
            </li>
          );
        })}
      </ul>
    </nav>
  );
}
