"""Command line benchmark runner.

    python -m app.research.benchmarks run --mode reference --seed 1234 \
        --output "runs/benchmark-<ts>.json"

`<ts>` (or `{ts}`) in --output becomes a UTC timestamp. A relative --output is
resolved against the directory that holds RESEARCH_DB_PATH, which is the
persistent /data volume in Docker. Records are also written to the research
database, exactly as the API endpoint does.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

from app.core.config import Settings
from app.core.errors import AppError
from app.research.benchmarks.definitions import load_suite
from app.research.benchmarks.runner import MAX_REPEATS, MODES, run_benchmarks
from app.research.repository import build_repository
from app.research.tracker import ExperimentTracker
from app.services.llm.groq import GroqProvider
from app.utils.redact import install_redaction


def output_path(template: str, settings: Settings, now: datetime) -> Path:
    stamp = now.strftime("%Y%m%dT%H%M%SZ")
    path = Path(template.replace("<ts>", stamp).replace("{ts}", stamp)).expanduser()
    if path.is_absolute():
        return path
    if "://" in settings.research_db_path:
        return Path.cwd() / path
    return Path(settings.research_db_path).expanduser().resolve().parent / path


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="python -m app.research.benchmarks")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("list", help="Print the benchmark definitions as JSON.")
    run = commands.add_parser("run", help="Run benchmark cases and write a JSON report.")
    run.add_argument("--mode", choices=MODES, default="reference")
    run.add_argument("--ids", nargs="*", default=None, help="Benchmark ids. Default: all.")
    run.add_argument("--shots", type=int, default=None)
    run.add_argument("--seed", type=int, default=None)
    run.add_argument("--repeats", type=int, default=1, help=f"1 to {MAX_REPEATS}.")
    run.add_argument("--output", default="runs/benchmark-<ts>.json")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(sys.argv[1:] if argv is None else argv)
    if args.command == "list":
        suite = load_suite()
        print(json.dumps([case.public_dict() for case in suite.cases], indent=2))
        return 0

    settings = Settings()
    install_redaction(settings.groq_api_key)
    repository = build_repository(settings.research_tracking_enabled, settings.research_db_path)
    tracker = ExperimentTracker(repository, settings)
    try:
        report = asyncio.run(
            run_benchmarks(
                tracker=tracker,
                provider=GroqProvider(settings),
                settings=settings,
                mode=args.mode,
                benchmark_ids=args.ids,
                shots=args.shots,
                seed=args.seed,
                repeats=args.repeats,
                endpoint="cli",
            )
        )
    except AppError as exc:
        print(f"error: {exc.code}: {exc.message}", file=sys.stderr)
        return 2

    path = output_path(args.output, settings, datetime.now(timezone.utc))
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    totals = report["summary"]["totals"] if "summary" in report else None
    print(report["label"])
    for case in report["cases"]:
        print(
            f"  {case['benchmark_id']:<14} repeat={case['repeat']} status={case['status']:<9} "
            f"structural={case['structurally_matching']} functional={case['functionally_verified']} "
            f"exact_tvd={case['exact_tvd']} sampled_tvd={case['sampled_tvd']} n={case['sampled_n']}"
        )
    if totals:
        verified = totals["functionally_verified"]
        print(f"functionally verified: {verified['count']}/{verified['n']}")
    print(f"run_id={report['run_id']} stored={report['stored']} report={path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
