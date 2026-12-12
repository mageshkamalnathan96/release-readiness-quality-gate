"""Release readiness: hard gates + weighted score -> GO / GO WITH CONDITIONS / NO-GO."""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

import pandas as pd

from rrgate import analysis

DEFAULT_CONFIG = Path(__file__).with_name("gates.json")


@dataclass
class Gate:
    name: str
    actual: float
    target: str
    passed: bool

    def __post_init__(self):
        self.actual, self.passed = float(self.actual), bool(self.passed)


@dataclass
class Decision:
    decision: str
    score: float
    gates: list[Gate]
    components: dict
    conditions: list[str] = field(default_factory=list)


def load_config(path: str | Path = DEFAULT_CONFIG) -> dict:
    return json.loads(Path(path).read_text())


def requirement_coverage(rtm: pd.DataFrame, classified: pd.DataFrame, priority: str | None = None) -> tuple[float, list[str]]:
    """% of requirements whose linked tests all pass in the latest build. Returns (pct, uncovered ids)."""
    latest = dict(zip(classified["test"], classified["latest"]))
    req = rtm if priority is None else rtm[rtm["priority"] == priority]
    uncovered = []
    for r in req.itertuples():
        tests = [t.strip() for t in str(r.test_ids).split(";") if t.strip()]
        if not tests or any(latest.get(t) != "PASS" for t in tests):
            uncovered.append(r.requirement_id)
    pct = 100.0 if len(req) == 0 else round((len(req) - len(uncovered)) / len(req) * 100, 1)
    return pct, uncovered


def evaluate(results: pd.DataFrame, defects: pd.DataFrame, rtm: pd.DataFrame, config: dict | None = None) -> Decision:
    cfg = config or load_config()
    latest_build = int(results["build"].max())
    classified = analysis.classify_tests(results, window=cfg["history_window"])
    summary = analysis.build_summary(results).set_index("build")

    # Pass rate of the latest build, excluding known-flaky tests (they are quarantined and reported separately)
    flaky = set(classified.loc[classified["category"] == "flaky", "test"])
    latest = results[(results["build"] == latest_build) & (results["status"] != "skipped") & ~results["test"].isin(flaky)]
    pass_rate = round(float((latest["status"] == "passed").mean()) * 100, 1) if len(latest) else 0.0
    flaky_rate = round(len(flaky) / max(len(classified), 1) * 100, 1)

    open_def = defects[defects["status"].str.lower() != "closed"]
    open_crit = int((open_def["severity"] == "Critical").sum())
    open_high = int((open_def["severity"] == "High").sum())
    p1_cov, p1_uncovered = requirement_coverage(rtm, classified, "P1")
    all_cov, _ = requirement_coverage(rtm, classified)
    regressions = classified.loc[classified["category"] == "regression", "test"].tolist()
    prev = summary["pass_rate_pct"].iloc[-cfg["trend_builds"] - 1:-1].mean() if len(summary) > 1 else pass_rate
    trend = round(float(summary["pass_rate_pct"].iloc[-1] - prev), 1)

    g = cfg["gates"]
    gates = [
        Gate("Pass rate, latest build (excl. quarantined flaky)", pass_rate, f">= {g['min_pass_rate_pct']}%",
             pass_rate >= g["min_pass_rate_pct"]),
        Gate("Open Critical defects", open_crit, f"<= {g['max_open_critical']}", open_crit <= g["max_open_critical"]),
        Gate("Open High defects", open_high, f"<= {g['max_open_high']}", open_high <= g["max_open_high"]),
        Gate("P1 requirement coverage (passing tests)", p1_cov, f">= {g['min_p1_coverage_pct']}%",
             p1_cov >= g["min_p1_coverage_pct"]),
        Gate("New regressions in latest build", len(regressions), f"<= {g['max_new_regressions']}",
             len(regressions) <= g["max_new_regressions"]),
    ]

    w = cfg["weights"]
    components = {
        "pass_rate": min(pass_rate / 100, 1.0),
        "defects": max(0.0, 1 - (open_crit * 0.5 + open_high * 0.1)),
        "coverage": all_cov / 100,
        "stability": max(0.0, 1 - flaky_rate / 20),
        "trend": 1.0 if trend >= 0 else max(0.0, 1 + trend / 10),
    }
    score = round(sum(components[k] * w[k] for k in w) / sum(w.values()) * 100, 1)

    failed_gates = [x for x in gates if not x.passed]
    conditions = []
    if flaky:
        conditions.append(f"{len(flaky)} flaky test(s) quarantined; fix or re-run before sign-off: "
                          + ", ".join(sorted(t.split('::')[-1] for t in flaky)))
    if p1_uncovered:
        conditions.append("P1 requirements without a passing test: " + ", ".join(p1_uncovered))
    if failed_gates or score < cfg["score"]["no_go_below"]:
        decision = "NO-GO"
    elif score < cfg["score"]["go_at_or_above"] or conditions:
        decision = "GO WITH CONDITIONS"
    else:
        decision = "GO"

    components.update({"pass_rate_pct": pass_rate, "flaky_rate_pct": flaky_rate, "open_critical": open_crit,
                       "open_high": open_high, "p1_coverage_pct": p1_cov, "all_coverage_pct": all_cov,
                       "trend_pts": trend, "latest_build": latest_build, "regressions": regressions})
    return Decision(decision, score, gates, components, conditions)
