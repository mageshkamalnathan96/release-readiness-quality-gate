# Release Readiness Report: AP Invoice Processing R1.4
**Release candidate: build 10**  ·  **Decision: 🔴 NO-GO**  ·  Readiness score **86.8/100**

## Quality gates
| Gate | Actual | Target | Result |
|---|---:|---:|---|
| Pass rate, latest build (excl. quarantined flaky) | 95.5 | >= 95% | ✅ Pass |
| Open Critical defects | 0 | <= 0 | ✅ Pass |
| Open High defects | 1 | <= 2 | ✅ Pass |
| P1 requirement coverage (passing tests) | 83.3 | >= 100% | ❌ Fail |
| New regressions in latest build | 2 | <= 0 | ❌ Fail |

## Readiness score breakdown
| Component | Value | Score (0-1) |
|---|---:|---:|
| Pass rate (latest, excl. flaky) | 95.5% | 0.95 |
| Open defects | 0 Critical, 1 High | 0.90 |
| Requirement coverage (all) | 90.0% | 0.90 |
| Stability (flaky tests) | 4.3% flaky | 0.79 |
| Trend vs previous builds | -5 pts | 0.50 |

![Pass rate by build](charts/pass_rate.png)

## New regressions
| Test | History (oldest → latest) | Failure |
|---|---|---|
| Approval routing and payment run::Invoice is routed by total amount including tax | `PPPPPPPPPF` | expected: "FINANCE_DIRECTOR" but was: "AP_MANAGER" (example row 3, total 32770.00) |
| tests.test_api::test_approval_routing[FINANCE_DIRECTOR] | `PPPPPPPPPF` | AssertionError: expected approval level FINANCE_DIRECTOR but was AP_MANAGER for total 32770.00 |

## Flaky tests (quarantined from the pass-rate gate)
| Test | History | Failure episodes | Last failure |
|---|---|---:|---|
| AP Invoice API::Payment run pays approved invoices | `PPPFPPFPPF` | 3 | AssertionError: Two invoices paid: expected 1 to deeply equal 2 |
| Upload and approve invoices in the web app::Clerk approves a clean invoice from the invoice page | `PFPPFPPPFP` | 3 | TimeoutException: Expected condition failed: waiting for visibility of [data-testid='flash-message'] (tried for 10 second(s)) |

![Unstable tests](charts/stability.png)

## Failures in build 10, grouped by cause
| Count | Failure signature | Tests |
|---:|---|---|
| 1 | `AssertionError: Two invoices paid: expected <n> to deeply equal <n>` | AP Invoice API::Payment run pays approved invoices |
| 1 | `AssertionError: expected approval level FINANCE_DIRECTOR but was AP_MANAGER for total <n>` | tests.test_api::test_approval_routing[FINANCE_DIRECTOR] |
| 1 | `expected: "FINANCE_DIRECTOR" but was: "AP_MANAGER" (example row <n>, total <n>)` | Approval routing and payment run::Invoice is routed by total amount including tax |

## Requirements coverage
| Requirement | Priority | Covered by passing tests |
|---|---|---|
| AP-01 Price within ±2% of PO passes; outside is held | P1 | ✅ Yes |
| AP-02 Billed quantity cannot exceed received quantity | P1 | ✅ Yes |
| AP-05 Exact duplicate invoices are rejected | P1 | ✅ Yes |
| AP-07 Tax must equal 13% HST | P2 | ✅ Yes |
| AP-08 Unusual amounts are held | P2 | ✅ Yes |
| AP-09 Approval routed by total (4 levels) | P1 | ❌ No |
| AP-10 Approvers cannot exceed their authority | P1 | ✅ Yes |
| AP-12 Payment run pays approved invoices only | P1 | ✅ Yes |
| AP-13 Invoices can be uploaded as PDF | P2 | ✅ Yes |
| AP-14 Invalid input is refused | P2 | ✅ Yes |

## Open defects
| Key | Severity | Component | Summary |
|---|---|---|---|
| APM-412 | High | Approvals | Approval routed to AP_MANAGER instead of FINANCE_DIRECTOR at $32,770 |
| APM-405 | Medium | Reporting | Aging report bucket off by one day |
| APM-360 | Medium | Test Automation | Payment run test depends on run order (test defect) |
| APM-398 | Low | Reporting | Export to Excel drops currency column |

## Conditions and next steps
1. **Blocker:** P1 requirement coverage (passing tests) is 83.3 (target >= 100%).
1. **Blocker:** New regressions in latest build is 2 (target <= 0).
1. Fix the new regression(s), re-run the full regression suite, and confirm the linked defect is closed.
1. 2 flaky test(s) quarantined; fix or re-run before sign-off: Clerk approves a clean invoice from the invoice page, Payment run pays approved invoices
1. P1 requirements without a passing test: AP-09

## Sign-off
| Role | Name | Decision | Date |
|---|---|---|---|
| QA Lead | | | |
| Development Lead | | | |
| Product Owner | | | |
| Application Manager | | | |
