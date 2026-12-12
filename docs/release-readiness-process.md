# Release Readiness Process

## 1. Purpose
Make the go/no-go decision objective and repeatable: the same evidence, the same gates and the same report
for every release, produced automatically by the CI pipeline.

## 2. Evidence collected per build
| Evidence | Source | Format |
|---|---|---|
| Unit and API test results | pytest / Maven Surefire | JUnit XML |
| API regression results | Postman collection run by Newman | JUnit XML |
| BDD acceptance results | Cucumber | JSON |
| Open defects | Jira export | CSV |
| Requirements traceability | RTM (requirement → test IDs) | CSV |

## 3. Hard gates (any failure = NO-GO)
| Gate | Target | Why |
|---|---|---|
| Pass rate of the release candidate, excluding quarantined flaky tests | ≥ 95% | Overall product health |
| Open Critical defects | 0 | Critical = wrong payment, data loss, no workaround |
| Open High defects | ≤ 2, each with an agreed workaround | Controls must not be broken |
| P1 requirement coverage by passing tests | 100% | Every business-critical requirement is proven |
| New regressions in the release candidate | 0 | Something that worked before must still work |

Targets live in `rrgate/gates.json` and can be changed per release by the QA lead and the product owner.

## 4. Readiness score (0–100)
Weighted: pass rate 35, defects 25, requirement coverage 20, stability (flaky rate) 10, trend 10.
- **GO:** all gates pass, score ≥ 90, no conditions.
- **GO WITH CONDITIONS:** all gates pass, but score is 75–90 or there are conditions (e.g. quarantined flaky tests).
- **NO-GO:** any gate fails, or score < 75.

## 5. Test stability classification (last 10 builds)
| Category | Rule | Action |
|---|---|---|
| Stable | Passed in every run | None |
| Flaky | Two or more separate failure episodes with passes in between | Quarantine from the pass-rate gate, raise a test defect, fix within 1 sprint |
| Regression | Passed before, failing now and still failing in the latest build | Blocker: raise a product defect |
| Broken | Failed in every run of the window | Fix or remove; must not be ignored |
| Fixed | One past failure episode, passing since | Monitor |
| New | Only in the latest build | Review after more runs |

Quarantine is **not** silence: flaky tests are listed as conditions in every report until they are fixed.

## 6. Failure grouping
Failure messages are normalised (numbers, IDs, dates, UUIDs and quoted values replaced) so that one
underlying cause appears once with a count, instead of dozens of separate failures.

## 7. Sign-off
The report ends with a sign-off table for the QA Lead, Development Lead, Product Owner and Application
Manager. A NO-GO can only be overridden by the sponsor, with the reason recorded in the release notes.
