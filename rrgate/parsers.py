"""Read test results from JUnit XML (pytest, Maven Surefire, Newman, Cucumber junit plugin) and Cucumber JSON."""
from __future__ import annotations

import json
import xml.etree.ElementTree as ET
from pathlib import Path

import pandas as pd

COLUMNS = ["build", "suite", "test", "status", "duration_s", "message"]


def parse_junit(xml_text: str, build: int) -> list[dict]:
    """Status is one of: passed, failed, error, skipped. Handles <testsuites> and a single <testsuite> root."""
    root = ET.fromstring(xml_text)
    suites = [root] if root.tag == "testsuite" else root.iter("testsuite")
    rows = []
    for suite in suites:
        for case in suite.iter("testcase"):
            status, message = "passed", ""
            for tag in ("failure", "error", "skipped"):
                node = case.find(tag)
                if node is not None:
                    status = {"failure": "failed", "error": "error", "skipped": "skipped"}[tag]
                    message = (node.get("message") or node.text or "").strip().splitlines()[0] if \
                        (node.get("message") or node.text) else ""
                    break
            classname = case.get("classname") or suite.get("name") or ""
            rows.append({
                "build": build,
                "suite": suite.get("name") or classname,
                "test": f"{classname}::{case.get('name')}" if classname else case.get("name"),
                "status": status,
                "duration_s": float(case.get("time") or 0),
                "message": message,
            })
    return rows


def parse_cucumber_json(json_text: str, build: int) -> list[dict]:
    """One row per scenario. A scenario fails if any step failed; skipped/undefined steps count as skipped."""
    rows = []
    for feature in json.loads(json_text):
        for element in feature.get("elements", []):
            if element.get("type") == "background":
                continue
            results = [s.get("result", {}) for s in element.get("steps", [])]
            statuses = [r.get("status", "skipped") for r in results]
            if "failed" in statuses:
                status = "failed"
                message = next((r.get("error_message", "") for r in results if r.get("status") == "failed"), "")
            elif all(s == "passed" for s in statuses):
                status, message = "passed", ""
            else:
                status, message = "skipped", ""
            rows.append({
                "build": build,
                "suite": feature.get("name", ""),
                "test": f"{feature.get('name', '')}::{element.get('name', '')}",
                "status": status,
                "duration_s": sum(r.get("duration", 0) for r in results) / 1e9,
                "message": (message or "").strip().splitlines()[0] if message else "",
            })
    return rows


def load_runs(runs_dir: str | Path) -> pd.DataFrame:
    """Expects one folder per build: runs/build-001/*.xml|*.json"""
    rows = []
    for build_dir in sorted(Path(runs_dir).glob("build-*")):
        build = int(build_dir.name.split("-")[1])
        for f in sorted(build_dir.iterdir()):
            if f.suffix == ".xml":
                rows += parse_junit(f.read_text(encoding="utf-8"), build)
            elif f.suffix == ".json":
                rows += parse_cucumber_json(f.read_text(encoding="utf-8"), build)
    if not rows:
        raise FileNotFoundError(f"No test results found under {runs_dir}/build-*/")
    return pd.DataFrame(rows, columns=COLUMNS)
