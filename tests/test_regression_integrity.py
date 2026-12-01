"""Regression & data-integrity tests for PRJ-004, PRJ-005, MCP Server, and SBC-Bench."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
PROJECTS_DIR = ROOT_DIR / "04_Projects"


def test_prj005_pareto_distinct_monotonic_and_boq_consistent():
    out_dir = PROJECTS_DIR / "PRJ-005_Dammam_Logistics_Hangar_24x42" / "outputs"
    pareto = json.loads((out_dir / "pareto_front_options.json").read_text(encoding="utf-8"))
    boq = json.loads((out_dir / "boq_and_cost_estimate.json").read_text(encoding="utf-8"))

    rec = pareto["recommended_options"]
    a = rec["option_a_economy"]["data"]
    b = rec["option_b_balanced"]["data"]
    c = rec["option_c_high_stiffness"]["data"]

    # Strictly distinct section tuples
    sig_a = (a["columns_section"], a["rafter_section"], a["purlin_section"])
    sig_b = (b["columns_section"], b["rafter_section"], b["purlin_section"])
    sig_c = (c["columns_section"], c["rafter_section"], c["purlin_section"])
    assert len({sig_a, sig_b, sig_c}) == 3, f"Duplicate Pareto options: {sig_a}, {sig_b}, {sig_c}"

    # Strictly monotonic cost (A < B < C) and drift (A > B > C)
    assert a["grand_tender_total_sar"] < b["grand_tender_total_sar"] < c["grand_tender_total_sar"]
    assert a["max_drift_mm"] > b["max_drift_mm"] > c["max_drift_mm"]

    # Option A matches BOQ grand tender total within 0.05 SAR
    boq_total = float(boq["financial_estimate_sar"]["grand_tender_total_sar"])
    assert abs(a["grand_tender_total_sar"] - boq_total) <= 0.05, (
        f"Pareto Option A ({a['grand_tender_total_sar']}) != BOQ ({boq_total})"
    )


def test_prj004_rc_boq_integrity():
    out_dir = PROJECTS_DIR / "PRJ-004_Jeddah_3Story_RC_Admin" / "outputs"
    boq = json.loads((out_dir / "boq_and_cost_estimate.json").read_text(encoding="utf-8"))
    assert boq["structure_type"] == "REINFORCED_CONCRETE"

    q = boq["quantities_summary"]
    assert q["concrete_superstructure_rc_c35_m3"] > 0.0
    assert q["formwork_superstructure_m2"] > 0.0
    assert q["roof_covering"]["sandwich_panel_75mm_pir_m2"] == 0.0
    assert q["columns_anchor_grout_sets_count"] == 0


def test_mcp_server_registers_13_tools_stdio():
    mcp_script = ROOT_DIR / "engine" / "mcp_structural_server.py"
    req_init = json.dumps({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}})
    req_list = json.dumps({"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}})
    proc = subprocess.run(
        [sys.executable, str(mcp_script)],
        input=f"{req_init}\n{req_list}\n",
        capture_output=True,
        text=True,
        cwd=ROOT_DIR,
        timeout=20,
        check=True,
    )
    lines = [json.loads(line) for line in proc.stdout.strip().splitlines() if line.strip()]
    assert len(lines) >= 2
    tools = lines[1]["result"]["tools"]
    assert len(tools) == 13, f"Expected 13 MCP tools, got {len(tools)}"


def test_benchmark_score_b3_zero_unsafe_errors(tmp_path: Path):
    score_script = ROOT_DIR / "benchmark" / "scoring" / "score.py"
    pred_file = ROOT_DIR / "results" / "B3" / "all_predictions.json"
    out_file = tmp_path / "scores.json"

    proc = subprocess.run(
        [
            sys.executable,
            str(score_script),
            "--cases", str(ROOT_DIR / "benchmark" / "cases"),
            "--reference", str(ROOT_DIR / "benchmark" / "reference"),
            "--pred", str(pred_file),
            "--out", str(out_file),
        ],
        capture_output=True,
        text=True,
        cwd=ROOT_DIR,
        timeout=30,
        check=True,
    )
    assert proc.returncode == 0
    metrics = json.loads(out_file.read_text(encoding="utf-8"))
    assert len(metrics["M4_silent_errors"]) == 0, f"Expected M4 == 0, got {metrics['M4_silent_errors']}"
