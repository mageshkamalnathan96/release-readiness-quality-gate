# Release Readiness Quality Gate

![CI](https://github.com/YOUR-GITHUB-USERNAME/release-readiness-quality-gate/actions/workflows/ci.yml/badge.svg)
![Python](https://img.shields.io/badge/Python-3.12-blue) ![pytest](https://img.shields.io/badge/tests-27%20passing-brightgreen)
![Jenkins](https://img.shields.io/badge/CI-Jenkins%20gate-D24939)

A CI quality gate that turns test results from many builds (**JUnit XML** from pytest, Maven Surefire and
Newman, plus **Cucumber JSON**), open **Jira** defects and the **requirements traceability matrix** into an
objective **GO / GO WITH CONDITIONS / NO-GO** decision. It also detects **flaky tests and new regressions**
and groups failures by root cause. The exit code makes Jenkins or GitHub Actions stop a release that isn't ready.

> Portfolio project. The release "AP Invoice Processing R1.4" and its 10 builds of results are fictional
> (`data/generate_data.py`).

## Sample decision: 🔴 NO-GO (build 10)
| Gate | Actual | Target | Result |
|---|---:|---:|---|
| Pass rate, latest build (excl. quarantined flaky) | 95.5% | ≥ 95% | ✅ |
| Open Critical defects | 0 | 0 | ✅ |
| Open High defects | 1 | ≤ 2 | ✅ |
| P1 requirement coverage (passing tests) | 83.3% | 100% | ❌ |
| New regressions in latest build | 2 | 0 | ❌ |

The overall pass rate looks acceptable, but the gate found that **approval routing at the Finance Director
limit broke in build 10**: a business-critical control. It caught it in both the pytest and the Cucumber
suite, and P1 requirement AP-09 is no longer covered. Two flaky tests were quarantined, not hidden.

![Unstable tests](sample_output/charts/stability.png)

Full sample: [release readiness report](sample_output/release_readiness_report.md) · `readiness.json` ·
`test_stability.csv`.

## How it works
| Step | What happens |
|---|---|
| **Parse** | Reads `runs/build-NNN/*.xml` (JUnit: pytest, Surefire, Newman) and `*.json` (Cucumber); one row per test per build |
| **Classify** | Last 10 builds per test → stable, **flaky** (≥ 2 separate failure episodes), **regression** (newly failing), broken, fixed, new |
| **Group failures** | Normalises messages (numbers, IDs, dates, UUIDs, quoted values) so one cause is counted once |
| **Gate** | 5 hard gates: pass rate, Critical and High defects, P1 coverage, new regressions (`rrgate/gates.json`) |
| **Score** | 0–100 weighted score: pass rate 35, defects 25, coverage 20, stability 10, trend 10 |
| **Decide** | NO-GO if any gate fails; GO WITH CONDITIONS if score < 90 or flaky tests or coverage gaps exist; otherwise GO |
| **Report** | Markdown report with sign-off table, charts, JSON for dashboards, exit code for CI |

## Run it
```bash
python -m venv .venv && source .venv/bin/activate     # Windows: .venv\Scripts\activate
pip install -r requirements.txt

python -m data.generate_data                          # 10 builds of sample results, defects, RTM
python -m rrgate.cli --out reports                    # exit code 1 = NO-GO
pytest
```
Exit codes: `0` GO (or GO WITH CONDITIONS), `1` NO-GO (or any non-GO with `--strict`), `2` input problem.

### Use it in a pipeline
After your test stages, archive each build's results into `runs/build-<number>/` and run
`python -m rrgate.cli --runs runs --defects defects.csv --rtm rtm.csv`. See the `Jenkinsfile`: a NO-GO
fails the build so the deploy stage never runs.

## Tests (27)
| Area | Examples |
|---|---|
| Parsers | JUnit `<testsuites>` and single `<testsuite>` roots; failure, error and skipped; Cucumber JSON with background, failed and undefined steps |
| Classification | 7 history patterns (stable, broken, regression ×2, fixed, flaky ×2), new tests, history window, skipped runs |
| Failure grouping | same cause with different amounts, IDs, UUIDs and timestamps groups together; different causes stay apart |
| Decisions | all green = GO; open Critical = NO-GO; new regression breaks P1 coverage; unknown test in RTM = not covered; 3 High defects; flaky quarantined → GO WITH CONDITIONS |
| CLI | sample release NO-GO with exactly the 2 expected failed gates; planted flaky, regression and fixed tests found; missing input → exit 2 |

## Documents
- [Release readiness process](docs/release-readiness-process.md): evidence, gates, scoring, flaky-test
  policy (quarantine is not silence), failure grouping, sign-off.

## Project structure
```
rrgate/         parsers (JUnit, Cucumber), analysis (stability, failure groups), readiness (gates, score), report, CLI, gates.json
data/           generator and sample data: runs/build-001..010, defects.csv, rtm.csv
tests/          parser, classification, decision and CLI tests
sample_output/  example report, charts, JSON
docs/           release readiness process
```

## Author
**Magesh Kamalanathan** · ISTQB Certified Tester · Certified ScrumMaster · Mississauga, ON
