"""Release readiness quality gate for CI pipelines.

    python -m rrgate.cli --runs data/runs --defects data/defects.csv --rtm data/rtm.csv --out reports

Exit codes (so Jenkins or GitHub Actions can stop a release):
    0  GO  (or GO WITH CONDITIONS unless --strict)
    1  NO-GO  (or GO WITH CONDITIONS with --strict)
    2  input problem
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import pandas as pd

from rrgate import analysis, parsers, readiness, report


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Release readiness quality gate")
    ap.add_argument("--runs", default="data/runs", help="folder with build-NNN sub-folders of JUnit XML / Cucumber JSON")
    ap.add_argument("--defects", default="data/defects.csv")
    ap.add_argument("--rtm", default="data/rtm.csv")
    ap.add_argument("--config", default=str(readiness.DEFAULT_CONFIG))
    ap.add_argument("--release", default="AP Invoice Processing R1.4")
    ap.add_argument("--out", default="reports")
    ap.add_argument("--strict", action="store_true", help="treat GO WITH CONDITIONS as a failure")
    args = ap.parse_args(argv)

    try:
        results = parsers.load_runs(args.runs)
        defects = pd.read_csv(args.defects)
        rtm = pd.read_csv(args.rtm)
    except (FileNotFoundError, pd.errors.EmptyDataError) as exc:
        print(f"Input problem: {exc}", file=sys.stderr)
        return 2

    config = readiness.load_config(args.config)
    decision = readiness.evaluate(results, defects, rtm, config)
    classified = analysis.classify_tests(results, window=config["history_window"])
    report.write_all(Path(args.out), args.release, decision, results, classified, defects, rtm,
                     config["gates"]["min_pass_rate_pct"])

    print(f"{args.release}: {decision.decision} (score {decision.score}/100)")
    for g in decision.gates:
        print(f"  [{'PASS' if g.passed else 'FAIL'}] {g.name}: {g.actual:g} (target {g.target})")
    for cond in decision.conditions:
        print(f"  condition: {cond}")
    print(f"Report: {Path(args.out) / 'release_readiness_report.md'}")

    if decision.decision == "NO-GO" or (args.strict and decision.decision != "GO"):
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
