"""Release readiness report (Markdown), charts and JSON summary."""
from __future__ import annotations

import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.colors import ListedColormap  # noqa: E402
import pandas as pd  # noqa: E402

from rrgate import analysis  # noqa: E402
from rrgate.readiness import Decision  # noqa: E402

BANNER = {"GO": "🟢 GO", "GO WITH CONDITIONS": "🟠 GO WITH CONDITIONS", "NO-GO": "🔴 NO-GO"}
NAVY, BLUE, RED, GREY = "#1f3a5f", "#4a90c2", "#b42318", "#9aa5b1"


def pass_rate_chart(results: pd.DataFrame, path: Path, threshold: float) -> Path:
    s = analysis.build_summary(results)
    fig, ax = plt.subplots(figsize=(8, 3.6))
    colours = [RED if v < threshold else BLUE for v in s["pass_rate_pct"]]
    ax.bar(s["build"].astype(str), s["pass_rate_pct"], color=colours)
    ax.axhline(threshold, color=NAVY, linestyle="--", alpha=0.6)
    ax.text(len(s) - 0.5, threshold + 0.4, f"gate {threshold:g}%", ha="right", fontsize=8, color=NAVY)
    ax.set_ylim(80, 101)
    ax.set_xlabel("Build")
    ax.set_ylabel("Pass rate %")
    ax.set_title("Pass rate by build (all tests)", loc="left", fontweight="bold")
    ax.spines[["top", "right"]].set_visible(False)
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)
    return path


def stability_chart(results: pd.DataFrame, classified: pd.DataFrame, path: Path) -> Path:
    unstable = classified[classified["category"] != "stable"]
    if unstable.empty:
        unstable = classified.head(1)
    builds = sorted(results["build"].unique())
    grid = []
    for t in unstable["test"]:
        row = results[results["test"] == t].set_index("build")["status"]
        grid.append([1 if row.get(b) in analysis.FAIL else 0 if row.get(b) == "passed" else 0.5 for b in builds])
    fig, ax = plt.subplots(figsize=(9, 0.55 * len(grid) + 1.4))
    ax.imshow(grid, cmap=ListedColormap(["#d9f0de", "#eeeeee", "#f6c7c3"]), aspect="auto", vmin=0, vmax=1)
    labels = [f"[{c}] {t.split('::')[-1][:55]}" for t, c in zip(unstable["test"], unstable["category"])]
    ax.set_yticks(range(len(grid)), labels, fontsize=8)
    ax.set_xticks(range(len(builds)), [str(b) for b in builds], fontsize=8)
    for i, row in enumerate(grid):
        for j, v in enumerate(row):
            ax.text(j, i, "F" if v == 1 else "P", ha="center", va="center", fontsize=8,
                    color=RED if v == 1 else "#2e7d32")
    ax.set_xlabel("Build")
    ax.set_title("Tests that are not stable (P = pass, F = fail)", loc="left", fontweight="bold")
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)
    return path


def markdown(release: str, d: Decision, results: pd.DataFrame, classified: pd.DataFrame,
             defects: pd.DataFrame, rtm: pd.DataFrame) -> str:
    c = d.components
    latest = c["latest_build"]
    groups = analysis.group_failures(results, latest)
    open_def = defects[defects["status"].str.lower() != "closed"].copy()
    sev_order = {"Critical": 0, "High": 1, "Medium": 2, "Low": 3}
    open_def = open_def.sort_values("severity", key=lambda s: s.map(sev_order))
    flaky = classified[classified["category"] == "flaky"]
    regress = classified[classified["category"] == "regression"]

    lines = [
        f"# Release Readiness Report: {release}",
        f"**Release candidate: build {latest}**  ·  **Decision: {BANNER[d.decision]}**  ·  Readiness score **{d.score}/100**",
        "",
        "## Quality gates",
        "| Gate | Actual | Target | Result |",
        "|---|---:|---:|---|",
        *[f"| {g.name} | {g.actual:g} | {g.target} | {'✅ Pass' if g.passed else '❌ Fail'} |" for g in d.gates],
        "",
        "## Readiness score breakdown",
        "| Component | Value | Score (0-1) |",
        "|---|---:|---:|",
        f"| Pass rate (latest, excl. flaky) | {c['pass_rate_pct']}% | {c['pass_rate']:.2f} |",
        f"| Open defects | {c['open_critical']} Critical, {c['open_high']} High | {c['defects']:.2f} |",
        f"| Requirement coverage (all) | {c['all_coverage_pct']}% | {c['coverage']:.2f} |",
        f"| Stability (flaky tests) | {c['flaky_rate_pct']}% flaky | {c['stability']:.2f} |",
        f"| Trend vs previous builds | {c['trend_pts']:+g} pts | {c['trend']:.2f} |",
        "",
        "![Pass rate by build](charts/pass_rate.png)",
        "",
        "## New regressions",
        *(["| Test | History (oldest → latest) | Failure |", "|---|---|---|"]
          + [f"| {t.test} | `{t.history}` | {t.last_message} |" for t in regress.itertuples()]
          if len(regress) else ["None."]),
        "",
        "## Flaky tests (quarantined from the pass-rate gate)",
        *(["| Test | History | Failure episodes | Last failure |", "|---|---|---:|---|"]
          + [f"| {t.test} | `{t.history}` | {t.fail_episodes} | {t.last_message} |" for t in flaky.itertuples()]
          if len(flaky) else ["None."]),
        "",
        "![Unstable tests](charts/stability.png)",
        "",
        f"## Failures in build {latest}, grouped by cause",
        *(["| Count | Failure signature | Tests |", "|---:|---|---|"]
          + [f"| {g['count']} | `{g['signature']}` | {g['tests']} |" for _, g in groups.iterrows()]
          if len(groups) else ["No failures."]),
        "",
        "## Requirements coverage",
        "| Requirement | Priority | Covered by passing tests |",
        "|---|---|---|",
        *[f"| {r.requirement_id} {r.requirement} | {r.priority} | "
          f"{'❌ No' if r.requirement_id in uncovered_ids(d) else '✅ Yes'} |" for r in rtm.itertuples()],
        "",
        "## Open defects",
        "| Key | Severity | Component | Summary |",
        "|---|---|---|---|",
        *[f"| {r.key} | {r.severity} | {r.component} | {r.summary} |" for r in open_def.itertuples()],
        "",
        "## Conditions and next steps",
        *[f"1. {x}" for x in next_steps(d, regress)],
        "",
        "## Sign-off",
        "| Role | Name | Decision | Date |",
        "|---|---|---|---|",
        "| QA Lead | | | |",
        "| Development Lead | | | |",
        "| Product Owner | | | |",
        "| Application Manager | | | |",
    ]
    return "\n".join(lines) + "\n"


def uncovered_ids(d: Decision) -> set[str]:
    for cond in d.conditions:
        if cond.startswith("P1 requirements without"):
            return {x.strip() for x in cond.split(":", 1)[1].split(",")}
    return set()


def next_steps(d: Decision, regress: pd.DataFrame) -> list[str]:
    steps = []
    for g in d.gates:
        if not g.passed:
            steps.append(f"**Blocker:** {g.name} is {g.actual:g} (target {g.target}).")
    if len(regress):
        steps.append("Fix the new regression(s), re-run the full regression suite, and confirm the linked defect is closed.")
    steps += d.conditions
    if not steps:
        steps.append("All gates passed. Proceed with the go-live checklist.")
    return steps


def write_all(out: Path, release: str, d: Decision, results, classified, defects, rtm, threshold) -> dict:
    (out / "charts").mkdir(parents=True, exist_ok=True)
    pass_rate_chart(results, out / "charts" / "pass_rate.png", threshold)
    stability_chart(results, classified, out / "charts" / "stability.png")
    (out / "release_readiness_report.md").write_text(markdown(release, d, results, classified, defects, rtm),
                                                     encoding="utf-8")
    classified.to_csv(out / "test_stability.csv", index=False)
    summary = {"release": release, "decision": d.decision, "score": d.score,
               "gates": [g.__dict__ for g in d.gates], "conditions": d.conditions,
               "components": {k: v for k, v in d.components.items()}}
    (out / "readiness.json").write_text(json.dumps(summary, indent=2, default=str))
    return summary
