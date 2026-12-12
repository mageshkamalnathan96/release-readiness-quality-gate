"""Parser, classification, failure grouping, gate decisions and CLI tests."""
import json

import pandas as pd
import pytest

from data.generate_data import generate
from rrgate import analysis, cli, parsers, readiness

JUNIT = """<?xml version="1.0"?>
<testsuites>
  <testsuite name="pytest" tests="4">
    <testcase classname="tests.test_api" name="test_ok" time="0.1"/>
    <testcase classname="tests.test_api" name="test_bad" time="0.2"><failure message="AssertionError: 1 != 2">trace</failure></testcase>
    <testcase classname="tests.test_api" name="test_err" time="0.3"><error message="ConnectionError">trace</error></testcase>
    <testcase classname="tests.test_api" name="test_skip" time="0"><skipped message="not ready"/></testcase>
  </testsuite>
</testsuites>"""

SINGLE_SUITE = """<testsuite name="Surefire"><testcase classname="com.x.LoginTest" name="login" time="1.5"/></testsuite>"""

CUCUMBER = json.dumps([{"name": "Payments", "elements": [
    {"type": "background", "name": "", "steps": [{"result": {"status": "passed"}}]},
    {"type": "scenario", "name": "Pay approved", "steps": [{"result": {"status": "passed", "duration": 2_000_000_000}}]},
    {"type": "scenario", "name": "Pay held", "steps": [
        {"result": {"status": "passed"}}, {"result": {"status": "failed", "error_message": "expected 1 but was 2\nstack"}}]},
    {"type": "scenario", "name": "Pay later", "steps": [{"result": {"status": "undefined"}}]},
]}])


def test_parse_junit_statuses_and_ids():
    rows = {r["test"]: r for r in parsers.parse_junit(JUNIT, build=7)}
    assert {k.split("::")[1]: v["status"] for k, v in rows.items()} == \
        {"test_ok": "passed", "test_bad": "failed", "test_err": "error", "test_skip": "skipped"}
    assert rows["tests.test_api::test_bad"]["message"] == "AssertionError: 1 != 2"
    assert all(r["build"] == 7 for r in rows.values())


def test_parse_single_testsuite_root():
    rows = parsers.parse_junit(SINGLE_SUITE, build=1)
    assert rows[0]["test"] == "com.x.LoginTest::login" and rows[0]["duration_s"] == 1.5


def test_parse_cucumber_json():
    rows = {r["test"]: r for r in parsers.parse_cucumber_json(CUCUMBER, build=2)}
    assert len(rows) == 3  # background ignored
    assert rows["Payments::Pay approved"]["status"] == "passed"
    assert rows["Payments::Pay approved"]["duration_s"] == 2.0
    assert rows["Payments::Pay held"]["status"] == "failed"
    assert rows["Payments::Pay held"]["message"] == "expected 1 but was 2"
    assert rows["Payments::Pay later"]["status"] == "skipped"


def history(pattern: str, test="t", latest_only=False) -> pd.DataFrame:
    rows = []
    for i, ch in enumerate(pattern, start=1):
        rows.append({"build": i, "suite": "s", "test": test, "status": "passed" if ch == "P" else "failed",
                     "duration_s": 0.1, "message": "" if ch == "P" else "boom"})
    return pd.DataFrame(rows)


@pytest.mark.parametrize("pattern,category", [
    ("PPPPPPPPPP", "stable"),
    ("FFFFFFFFFF", "broken"),
    ("PPPPPPPPPF", "regression"),
    ("PPPPPPPFFF", "regression"),
    ("PPFFPPPPPP", "fixed"),
    ("PFPPFPPPPP", "flaky"),
    ("PPPFPPFPPF", "flaky"),
])
def test_classification(pattern, category):
    assert analysis.classify_tests(history(pattern))["category"].iloc[0] == category


def test_new_test_only_in_latest_build():
    df = pd.concat([history("PPP", "old"), history("P", "new").assign(build=3)])
    c = analysis.classify_tests(df).set_index("test")
    assert c.loc["new", "category"] == "new"


def test_window_ignores_old_failures():
    assert analysis.classify_tests(history("FF" + "P" * 10), window=10)["category"].iloc[0] == "stable"


def test_skipped_runs_do_not_count():
    df = history("PPPP")
    df.loc[2, "status"] = "skipped"
    c = analysis.classify_tests(df).iloc[0]
    assert (c["runs"], c["category"]) == (3, "stable")


@pytest.mark.parametrize("a,b", [
    ("Expected 1412.50 but was 1469.00 for INV-1001", "Expected 1500.00 but was 99.10 for INV-77"),
    ("Timeout after 10 s waiting for 'flash-message'", "Timeout after 30 s waiting for 'status'"),
    ("Order 3f2a9c1e-1d2b-4c3d-9e8f-001122334455 failed on 2026-11-30 10:15",
     "Order 00000000-1111-2222-3333-444455556666 failed on 2026-12-01 08:00"),
])
def test_message_normalisation_groups_same_cause(a, b):
    assert analysis.normalize_message(a) == analysis.normalize_message(b)


def test_different_causes_stay_separate():
    assert analysis.normalize_message("TimeoutException") != analysis.normalize_message("AssertionError")


def test_build_summary_pass_rate_excludes_skipped():
    df = pd.DataFrame(parsers.parse_junit(JUNIT, build=1))
    s = analysis.build_summary(df).iloc[0]
    assert (s["executed"], s["passed"], s["failed"], s["skipped"]) == (3, 1, 2, 1)
    assert s["pass_rate_pct"] == 33.3


# ----------------------------------------------------------------- decisions ----

def scenario(latest="P", defects=(), p1_tests=("t1",)):
    """Two tests over 5 builds; t2 is always green. latest controls t1 in the last build."""
    results = pd.concat([history("PPPP" + latest, "t1"), history("PPPPP", "t2")])
    d = pd.DataFrame(list(defects) or [("X-1", "s", "Low", "Closed", "c")],
                     columns=["key", "summary", "severity", "status", "component"])
    rtm = pd.DataFrame([("R1", "req", "P1", ";".join(p1_tests))],
                       columns=["requirement_id", "requirement", "priority", "test_ids"])
    return results, d, rtm


def test_all_green_is_go():
    d = readiness.evaluate(*scenario())
    assert d.decision == "GO" and all(g.passed for g in d.gates) and d.score >= 90


def test_open_critical_defect_is_no_go():
    d = readiness.evaluate(*scenario(defects=[("X-2", "s", "Critical", "Open", "c")]))
    assert d.decision == "NO-GO"
    assert not next(g for g in d.gates if g.name == "Open Critical defects").passed


def test_new_regression_is_no_go_and_breaks_p1_coverage():
    d = readiness.evaluate(*scenario(latest="F"))
    assert d.decision == "NO-GO"
    assert d.components["regressions"] == ["t1"]
    assert d.components["p1_coverage_pct"] == 0.0


def test_unknown_test_in_rtm_counts_as_not_covered():
    d = readiness.evaluate(*scenario(p1_tests=("t1", "missing_test")))
    assert d.components["p1_coverage_pct"] == 0.0 and d.decision == "NO-GO"


def test_three_high_defects_breaks_gate():
    highs = [(f"X-{i}", "s", "High", "Open", "c") for i in range(3)]
    assert readiness.evaluate(*scenario(defects=highs)).decision == "NO-GO"


def test_flaky_test_is_quarantined_and_gives_conditions():
    results = pd.concat([history("PFPFP", "flaky"), history("PPPPP", "t1")])
    _, defects, rtm = scenario()
    d = readiness.evaluate(results, defects, rtm)
    assert d.components["pass_rate_pct"] == 100.0       # flaky excluded from the gate
    assert d.decision == "GO WITH CONDITIONS"
    assert "flaky" in d.conditions[0]


# ---------------------------------------------------------------------- CLI ----

@pytest.fixture(scope="module")
def dataset(tmp_path_factory):
    folder = tmp_path_factory.mktemp("data")
    generate(folder)
    return folder


def test_sample_release_is_no_go(dataset, tmp_path):
    code = cli.main(["--runs", str(dataset / "runs"), "--defects", str(dataset / "defects.csv"),
                     "--rtm", str(dataset / "rtm.csv"), "--out", str(tmp_path)])
    assert code == 1
    summary = json.loads((tmp_path / "readiness.json").read_text())
    assert summary["decision"] == "NO-GO"
    failed = {g["name"] for g in summary["gates"] if not g["passed"]}
    assert failed == {"P1 requirement coverage (passing tests)", "New regressions in latest build"}
    for f in ["release_readiness_report.md", "test_stability.csv", "charts/pass_rate.png", "charts/stability.png"]:
        assert (tmp_path / f).exists(), f


def test_sample_classification_matches_planted_story(dataset):
    c = analysis.classify_tests(parsers.load_runs(dataset / "runs")).set_index("test")["category"]
    assert c[c == "flaky"].size == 2
    assert c[c == "regression"].size == 2
    assert c["tests.test_api::test_wrong_printed_tax_is_held"] == "fixed"


def test_missing_runs_folder_exit_code_2(tmp_path):
    assert cli.main(["--runs", str(tmp_path / "none"), "--out", str(tmp_path)]) == 2
