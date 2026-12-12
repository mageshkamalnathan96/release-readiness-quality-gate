"""Test history analysis: per-build pass rate, test stability classification and failure grouping."""
from __future__ import annotations

import re

import pandas as pd

FAIL = {"failed", "error"}


def build_summary(results: pd.DataFrame) -> pd.DataFrame:
    """Per build: executed (excluding skipped), passed, failed, pass rate."""
    r = results.copy()
    r["is_fail"] = r["status"].isin(FAIL)
    r["is_pass"] = r["status"] == "passed"
    s = r.groupby("build").agg(total=("test", "count"), passed=("is_pass", "sum"), failed=("is_fail", "sum"),
                               skipped=("status", lambda x: (x == "skipped").sum()))
    s["executed"] = s["passed"] + s["failed"]
    s["pass_rate_pct"] = (s["passed"] / s["executed"] * 100).round(1)
    return s.reset_index()


def classify_tests(results: pd.DataFrame, window: int = 10, flaky_min_episodes: int = 2) -> pd.DataFrame:
    """Classify every test over the last `window` builds.

    stable     - passed in every build
    flaky      - failed in at least `flaky_min_episodes` separate episodes with passes in between
                 (an episode is a run of consecutive failures, e.g. PFPPFP has 2 episodes)
    regression - passed before, then started failing and is still failing in the latest build
    fixed      - one failure episode in the past, passing since
    broken     - failed in every build of the window
    new        - only present in the latest build
    """
    builds = sorted(results["build"].unique())[-window:]
    latest = builds[-1]
    r = results[results["build"].isin(builds) & (results["status"] != "skipped")]
    rows = []
    for test, g in r.sort_values("build").groupby("test"):
        outcome = ["F" if s in FAIL else "P" for s in g["status"]]
        flips = sum(1 for a, b in zip(outcome, outcome[1:]) if a != b)
        episodes = sum(1 for i, o in enumerate(outcome) if o == "F" and (i == 0 or outcome[i - 1] == "P"))
        fails = outcome.count("F")
        latest_failed = g["build"].iloc[-1] == latest and outcome[-1] == "F"
        if len(outcome) == 1 and g["build"].iloc[0] == latest:
            category = "new"
        elif fails == 0:
            category = "stable"
        elif fails == len(outcome):
            category = "broken"
        elif episodes >= flaky_min_episodes:
            category = "flaky"
        elif latest_failed:
            category = "regression"
        else:
            category = "fixed"
        rows.append({
            "test": test, "suite": g["suite"].iloc[0], "runs": len(outcome), "failures": fails,
            "fail_rate_pct": round(fails / len(outcome) * 100, 1), "flips": flips, "fail_episodes": episodes,
            "history": "".join(outcome), "latest": "FAIL" if outcome[-1] == "F" else "PASS",
            "category": category,
            "last_message": g.loc[g["status"].isin(FAIL), "message"].iloc[-1] if fails else "",
        })
    order = {"regression": 0, "broken": 1, "flaky": 2, "new": 3, "fixed": 4, "stable": 5}
    out = pd.DataFrame(rows)
    return out.sort_values(["category", "fail_rate_pct"], key=lambda c: c.map(order) if c.name == "category" else -c) \
        .reset_index(drop=True)


_PATTERNS = [
    (re.compile(r"\b[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\b", re.I), "<uuid>"),
    (re.compile(r"\b\d{4}-\d{2}-\d{2}([ T]\d{2}:\d{2}(:\d{2})?)?\b"), "<date>"),
    (re.compile(r"\b[A-Z]{2,5}-\d+\b"), "<id>"),
    (re.compile(r"\d+(\.\d+)?"), "<n>"),
    (re.compile(r"'[^']*'"), "'<value>'"),
    (re.compile(r"\s+"), " "),
]


def normalize_message(message: str) -> str:
    """Turn 'Expected 1412.50 but was 1469.00 for INV-1001' into 'Expected <n> but was <n> for <id>'
    so the same underlying failure is counted once."""
    text = (message or "").strip()
    for pattern, replacement in _PATTERNS:
        text = pattern.sub(replacement, text)
    return text[:160]


def group_failures(results: pd.DataFrame, build: int) -> pd.DataFrame:
    failed = results[(results["build"] == build) & results["status"].isin(FAIL)].copy()
    if failed.empty:
        return pd.DataFrame(columns=["signature", "count", "tests", "example"])
    failed["signature"] = failed["message"].map(normalize_message)
    grouped = failed.groupby("signature").agg(count=("test", "count"),
                                              tests=("test", lambda x: ", ".join(sorted(x))[:300]),
                                              example=("message", "first"))
    return grouped.sort_values("count", ascending=False).reset_index()
