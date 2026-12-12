"""Generate 10 CI builds of test results for a fictional AP release, plus open defects and an RTM.

Story planted in the data (the release candidate is build 10):
  - 2 flaky tests (a UI scenario with a timing issue, an API check that depends on run order)
  - 1 test that failed in builds 3-4 and was fixed
  - 1 NEW regression in build 10: approval routing for the FINANCE_DIRECTOR limit
  - 1 open High defect raised for that regression; P1 requirement AP-09 is no longer covered
Expected decision: NO-GO.

    python -m data.generate_data
"""
from __future__ import annotations

import json
import random
from pathlib import Path
from xml.sax.saxutils import escape

import pandas as pd

OUT = Path(__file__).resolve().parent

PYTEST = [
    "test_clean_invoice_goes_to_approval", "test_price_variance_puts_invoice_on_hold",
    "test_exact_duplicate_is_rejected", "test_over_billing_across_two_invoices",
    "test_amount_anomaly_for_unusually_large_invoice", "test_wrong_printed_tax_is_held",
    "test_unknown_vendor_returns_422", "test_invalid_payload_returns_422[lines]",
    "test_invalid_payload_returns_422[invoice_date]", "test_approval_routing[AP_CLERK]",
    "test_approval_routing[AP_MANAGER]", "test_approval_routing[FINANCE_DIRECTOR]", "test_approval_routing[CFO]",
    "test_approver_without_authority_gets_403", "test_end_to_end_hold_release_approve_pay",
    "test_upload_valid_pdf", "test_upload_pdf_with_exception[price]", "test_upload_pdf_with_exception[qty]",
    "test_upload_non_pdf_is_refused", "test_ui_pages_render", "test_payment_run_totals",
    "test_vendor_mismatch_is_held", "test_item_not_on_po_is_held", "test_future_dated_invoice_is_held",
]
NEWMAN = ["Health check", "List vendors", "Clean invoice goes to approval", "Price 4% above PO goes on hold",
          "Quantity above receipt goes on hold", "Same invoice number is rejected", "Held invoice cannot be approved",
          "Release hold with reason", "AP_MANAGER cannot approve FINANCE_DIRECTOR invoice",
          "Payment run pays approved invoices", "Unknown vendor returns 422", "Invalid date returns 422"]
CUCUMBER = {
    "Three-way match": ["Invoice matching PO price and received quantity goes to approval",
                        "Billing more than was received is held", "Item that is not on the purchase order is held"],
    "Duplicate invoice prevention": ["Same invoice number in a different format is rejected",
                                     "Same amount within 7 days is held as a possible duplicate"],
    "Approval routing and payment run": ["Invoice is routed by total amount including tax",
                                         "Approver below the required level is refused",
                                         "Payment run pays approved invoices only"],
    "Upload and approve invoices in the web app": ["Clean PDF invoice is read and sent for approval",
                                                   "Clerk approves a clean invoice from the invoice page"],
}

FLAKY_UI = "Upload and approve invoices in the web app::Clerk approves a clean invoice from the invoice page"
FLAKY_API = "AP Invoice API::Payment run pays approved invoices"
FIXED = "tests.test_api::test_wrong_printed_tax_is_held"
REGRESSION = "tests.test_api::test_approval_routing[FINANCE_DIRECTOR]"
REGRESSION_BDD = "Approval routing and payment run::Invoice is routed by total amount including tax"

FAIL_PLAN = {
    FLAKY_UI: {2: "TimeoutException: Expected condition failed: waiting for visibility of [data-testid='flash-message'] (tried for 10 second(s))",
               5: "TimeoutException: Expected condition failed: waiting for visibility of [data-testid='flash-message'] (tried for 10 second(s))",
               9: "TimeoutException: Expected condition failed: waiting for visibility of [data-testid='flash-message'] (tried for 10 second(s))"},
    FLAKY_API: {4: "AssertionError: Two invoices paid: expected 1 to deeply equal 2",
                7: "AssertionError: Two invoices paid: expected 3 to deeply equal 2",
                10: "AssertionError: Two invoices paid: expected 1 to deeply equal 2"},
    FIXED: {3: "AssertionError: 'TAX_MISMATCH' not in set()", 4: "AssertionError: 'TAX_MISMATCH' not in set()"},
    REGRESSION: {10: "AssertionError: expected approval level FINANCE_DIRECTOR but was AP_MANAGER for total 32770.00"},
    REGRESSION_BDD: {10: "expected: \"FINANCE_DIRECTOR\" but was: \"AP_MANAGER\" (example row 3, total 32770.00)"},
}


def _junit(suite_name: str, cases: list[tuple[str, str, float, str | None]]) -> str:
    fails = sum(1 for c in cases if c[3])
    body = []
    for classname, name, secs, failure in cases:
        inner = f'<failure message="{escape(failure, {chr(34): "&quot;"})}">{escape(failure)}</failure>' if failure else ""
        body.append(f'    <testcase classname="{escape(classname)}" name="{escape(name)}" time="{secs:.3f}">{inner}</testcase>')
    return (f'<?xml version="1.0" encoding="utf-8"?>\n<testsuites>\n  <testsuite name="{escape(suite_name)}" '
            f'tests="{len(cases)}" failures="{fails}" errors="0" skipped="0">\n' + "\n".join(body)
            + "\n  </testsuite>\n</testsuites>\n")


def generate(out_dir: Path = OUT, builds: int = 10, seed: int = 3) -> None:
    rng = random.Random(seed)
    runs = out_dir / "runs"
    for b in range(1, builds + 1):
        d = runs / f"build-{b:03d}"
        d.mkdir(parents=True, exist_ok=True)

        cases = []
        for name in PYTEST:
            test_id = f"tests.test_api::{name}"
            cases.append(("tests.test_api", name, rng.uniform(0.01, 0.4), FAIL_PLAN.get(test_id, {}).get(b)))
        (d / "pytest.xml").write_text(_junit("pytest", cases), encoding="utf-8")

        cases = [("AP Invoice API", req, rng.uniform(0.01, 0.2), FAIL_PLAN.get(f"AP Invoice API::{req}", {}).get(b))
                 for req in NEWMAN]
        (d / "newman.xml").write_text(_junit("AP Invoice API", cases), encoding="utf-8")

        features = []
        for feature, scenarios in CUCUMBER.items():
            elements = []
            for sc in scenarios:
                failure = FAIL_PLAN.get(f"{feature}::{sc}", {}).get(b)
                steps = [{"name": "the AP test data is reset", "result": {"status": "passed", "duration": 120_000_000}},
                         {"name": "the scenario runs", "result": {"status": "failed" if failure else "passed",
                                                                  "duration": int(rng.uniform(0.2, 3) * 1e9),
                                                                  **({"error_message": failure} if failure else {})}}]
                elements.append({"type": "scenario", "name": sc, "steps": steps})
            features.append({"name": feature, "elements": elements})
        (d / "cucumber.json").write_text(json.dumps(features, indent=1), encoding="utf-8")

    pd.DataFrame([
        ("APM-412", "Approval routed to AP_MANAGER instead of FINANCE_DIRECTOR at $32,770", "High", "Open", "Approvals"),
        ("APM-405", "Aging report bucket off by one day", "Medium", "Open", "Reporting"),
        ("APM-398", "Export to Excel drops currency column", "Low", "Open", "Reporting"),
        ("APM-377", "Printed tax not compared when subtotal missing", "High", "Closed", "Three-Way Match"),
        ("APM-360", "Payment run test depends on run order (test defect)", "Medium", "Open", "Test Automation"),
    ], columns=["key", "summary", "severity", "status", "component"]).to_csv(out_dir / "defects.csv", index=False)

    pd.DataFrame([
        ("AP-01", "Price within ±2% of PO passes; outside is held", "P1",
         "tests.test_api::test_price_variance_puts_invoice_on_hold;Three-way match::Invoice matching PO price and received quantity goes to approval"),
        ("AP-02", "Billed quantity cannot exceed received quantity", "P1",
         "tests.test_api::test_over_billing_across_two_invoices;Three-way match::Billing more than was received is held"),
        ("AP-05", "Exact duplicate invoices are rejected", "P1",
         "tests.test_api::test_exact_duplicate_is_rejected;Duplicate invoice prevention::Same invoice number in a different format is rejected"),
        ("AP-07", "Tax must equal 13% HST", "P2", "tests.test_api::test_wrong_printed_tax_is_held"),
        ("AP-08", "Unusual amounts are held", "P2", "tests.test_api::test_amount_anomaly_for_unusually_large_invoice"),
        ("AP-09", "Approval routed by total (4 levels)", "P1",
         "tests.test_api::test_approval_routing[AP_CLERK];tests.test_api::test_approval_routing[AP_MANAGER];"
         "tests.test_api::test_approval_routing[FINANCE_DIRECTOR];tests.test_api::test_approval_routing[CFO];"
         "Approval routing and payment run::Invoice is routed by total amount including tax"),
        ("AP-10", "Approvers cannot exceed their authority", "P1",
         "tests.test_api::test_approver_without_authority_gets_403;Approval routing and payment run::Approver below the required level is refused"),
        ("AP-12", "Payment run pays approved invoices only", "P1",
         "tests.test_api::test_end_to_end_hold_release_approve_pay;Approval routing and payment run::Payment run pays approved invoices only"),
        ("AP-13", "Invoices can be uploaded as PDF", "P2",
         "tests.test_api::test_upload_valid_pdf;Upload and approve invoices in the web app::Clean PDF invoice is read and sent for approval"),
        ("AP-14", "Invalid input is refused", "P2",
         "tests.test_api::test_unknown_vendor_returns_422;tests.test_api::test_upload_non_pdf_is_refused"),
    ], columns=["requirement_id", "requirement", "priority", "test_ids"]).to_csv(out_dir / "rtm.csv", index=False)


if __name__ == "__main__":
    generate()
    print("Wrote data/runs/build-001..010, data/defects.csv, data/rtm.csv")
