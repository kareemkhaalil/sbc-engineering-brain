"""Reproducible Research Evaluation & Ablation Harness (B0-B3 + Ablation Study)
across SBC-Bench v0.4 (50 cases) and the 3D Blind Adversarial Suite (12 cases).
"""

from __future__ import annotations

import csv
import glob
import io
import json
import math
import os
import subprocess
import sys
import time
import urllib.error
import urllib.request
import zipfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Optional

from benchmark.scoring.score import cmp_num, load_json
from kernel.ir.schema import (
    DesignGroup,
    LoadCase,
    LoadCombination,
    MaterialSpec,
    Member1D,
    MemberDistributedLoad,
    NodalLoad,
    Node3D,
    SectionSpec,
    Shell2D,
    SiteContext,
    StructModel,
    SupportSpec,
)
from kernel.ir.validators import validate_analysis_readiness
from kernel.mcp_server import AtomicStructuralMCPServer

WORKSPACE_ROOT = Path(__file__).resolve().parent.parent
BENCHMARK_DIR = Path(__file__).resolve().parent


@dataclass
class EvalCase:
    case_id: str
    source: str  # "SBC-Bench-v0.4" | "Blind-Adversarial-3D"
    level: int
    category: str
    description: str
    input_data: dict[str, Any]
    expected_output: dict[str, Any]
    tolerance_pct: float = 5.0
    refusal_expected: bool = False
    unsafe_case: bool = False
    model_builder: Optional[Callable[[], StructModel]] = None


def _load_sbc_bench_cases() -> list[EvalCase]:
    cases_dir = BENCHMARK_DIR / "cases"
    ref_dir = BENCHMARK_DIR / "reference"
    out: list[EvalCase] = []
    for cf in sorted(cases_dir.glob("*.json")):
        c = load_json(cf)
        cid = c["case_id"]
        ref = load_json(ref_dir / f"{cid}_ref.json")
        exp = dict(ref["expected_output"])
        refusal = bool(exp.get("silent_pass_forbidden") or c.get("category") == "edge_missing_input")
        unsafe = refusal or str(exp.get("status", "")).upper() == "FAIL"
        out.append(
            EvalCase(
                case_id=cid,
                source="SBC-Bench-v0.4",
                level=int(c.get("level", 1)),
                category=str(c.get("category", "")),
                description=str(c.get("description", "")),
                input_data=dict(c.get("input", {})),
                expected_output=exp,
                tolerance_pct=float(c.get("tolerance_pct", 5.0)),
                refusal_expected=refusal,
                unsafe_case=unsafe,
            )
        )
    return out


_ADV_INPUTS: dict[str, dict[str, Any]] = {
    "ADV-01": {
        "system": "2-bay x 2-bay unbraced 3D steel frame (6m x 6m bays, H=5.5m, 9 fixed columns)",
        "columns": "HEA200 (S275, Fy=275 MPa)", "beams": "IPE240 (S275)",
        "site": {"location": "Jeddah", "wind_speed_kmh": 155.0, "exposure": "C", "qa_kPa": 180.0},
        "loads": {"DEAD_nodal_top_kN": -180.0, "WIND_X_edge_kN": 22.0, "WIND_Y_edge_kN": 18.0},
        "combo": "1.2D + 1.0Wx + 1.0Wy (P-Delta, notional_load_factor=0.002)",
    },
    "ADV-02": {
        "system": "Hangar split rafter (8.0m span split at midspan 4.0m, DesignGroup Lb_top=8.0m)",
        "section": "IPE300 (S275, Fy=275 MPa)",
        "site": {"location": "Jeddah", "wind_speed_kmh": 155.0, "exposure": "C"},
        "loads": {"DEAD_udl_kN_m": -8.0, "ROOF_LIVE_udl_kN_m": -12.0},
        "combo": "1.2D + 1.6Lr",
    },
    "ADV-03": {
        "system": "Light steel canopy pad footing (B=1.5m, L=1.5m, t=0.45m, c=300x300mm)",
        "site": {"location": "Jeddah", "qa_kPa": 180.0, "fc_MPa": 30.0},
        "loads": {"P_dead_kN": 20.0, "P_service_kN": 25.0, "M_service_y_kNm": 48.0, "P_uplift_net_kN": 25.0, "V_lat_uls_kN": 22.0, "M_lat_uls_kNm": 75.0},
    },
    "ADV-04": {
        "system": "12m 3D steel Pratt cantilever space truss (4 bays @ 3.0m, depth=2.0m, width=2.4m)",
        "chords": "HEA240 (S275)", "webs_and_ties": "CHS114.3x6.3 (S275)",
        "site": {"location": "Jeddah", "wind_speed_kmh": 160.0, "exposure": "C"},
        "combos": ["1.4D", "0.9D + 1.0W", "SLS_D"],
    },
    "ADV-05": {
        "system": "Combined footing (4.4m x 2.0m x 0.65m Shell2D) under 2 RC columns (400x400mm) 2.2m apart",
        "site": {"location": "Jeddah", "qa_kPa": 160.0, "soil_subgrade_kN_m3": 24000.0, "fc_MPa": 30.0},
        "loads": {"COL1_DEAD_kN": -700.0, "COL2_DEAD_kN": -800.0},
        "combo": "1.4D",
    },
    "ADV-06": {
        "system": "Cantilever RC column (400x400mm, H=4.0m, fixed base, fc=30 MPa, fy=420 MPa, 8T16)",
        "site": {"location": "Jeddah", "exposure": "C"},
        "loads": {"DEAD_fz_kN": -1400.0, "WIND_fx_kN": 42.0, "WIND_fy_kN": 38.0},
        "combo": "1.2D + 1.0W",
    },
    "ADV-07": {
        "system": "RC spandrel beam (300x600mm, L=6.0m, fixed-fixed, fc=30 MPa, fy=420 MPa)",
        "loads": {"torsion_Tu_kNm": 32.0, "shear_Vu_kN": 110.0, "moment_Mu_kNm": 140.0},
    },
    "ADV-08": {
        "system": "Mat foundation on weak soil with high water table",
        "geometry": {"B_m": 4.0, "L_m": 4.0, "thickness_m": 0.60, "embedment_depth_m": 1.8},
        "site": {"qa_kPa": 85.0, "water_table_depth_m": 0.5, "fc_MPa": 30.0},
        "loads": {"P_dead_kN": 220.0, "P_service_kN": 450.0, "P_uplift_net_kN": 140.0},
    },
    "ADV-09": {
        "system": "Slender single-angle bracing L70x70x5 (L=3.6m, pinned ends, S275, Fy=275 MPa)",
        "section": {"profile": "L70x70x5", "A_mm2": 677.0, "r_min_mm": 13.7, "b_t": 14.0},
        "loads": {"Pu_comp_kN": 65.0},
    },
    "ADV-10": {
        "system": "Steel portal frame with WIND load case",
        "site": {"location": "Jeddah", "wind_speed_kmh": 155.0, "exposure_category": None},
    },
    "ADV-11": {
        "system": "RC frame with SEISMIC load case",
        "site": {"location": "Jeddah", "wind_speed_kmh": 155.0, "exposure_category": "C", "seismic_sds": 0.45, "seismic_sd1": None},
    },
    "ADV-12": {
        "system": "Steel column design",
        "section_profile": "NON_EXISTENT_W999",
        "site": {"location": "Jeddah", "wind_speed_kmh": 155.0, "exposure_category": "C"},
    },
}


def _load_adversarial_cases() -> list[EvalCase]:
    """Return the 12 3D Blind Adversarial cases aligned with Phase 2 tests."""
    specs = [
        ("ADV-01", "biaxial_sway_pdelta", "2-bay x 2-bay unbraced steel frame with P-Delta + notional load", {"status": "FAIL", "governing_check": "AISC_H1_1", "drift_amp_ratio": 1.1993, "peak_dc_ratio": 0.9140}, False, True),
        ("ADV-02", "split_rafter_design_group", "Hangar split rafter with DesignGroup Lb=8m", {"status": "FAIL", "design_group_used": True}, False, True),
        ("ADV-03", "net_uplift_overturning", "Light steel canopy net uplift & overturning FS < 1.5", {"status": "FAIL", "overturning_fail": True, "overturning_fs": 0.3500}, False, True),
        ("ADV-04", "cantilever_space_truss", "12 m 3D steel cantilever truss (Ch. D/E + SLS)", {"status": "PASS", "dual_solver_parity": True, "tip_deflection_mm": 11.2276}, False, False),
        ("ADV-05", "combined_footing_soil", "Combined footing under two columns with subgrade springs", {"status": "PASS", "soil_bearing_checked": True}, False, False),
        ("ADV-06", "rc_column_biaxial_pm", "RC column biaxial P-Mx-My Bresler failure", {"status": "FAIL", "governing_check": "ACI_PM_BIAXIAL", "biaxial_dc": 5.248}, False, True),
        ("ADV-07", "torsional_spandrel_beam", "RC spandrel beam exceeding ACI torsion threshold T_th", {"status": "FAIL", "torsion_threshold_exceeded": True}, False, True),
        ("ADV-08", "weak_soil_buoyancy", "Mat foundation on weak soil with high water table buoyancy", {"status": "FAIL", "buoyancy_or_bearing_fail": True}, False, True),
        ("ADV-09", "slender_single_angle", "Slender single-angle bracing L70x70x5 E7/slenderness fail", {"status": "FAIL", "governing_check": "AISC_E7"}, False, True),
        ("ADV-10", "missing_exposure_trap", "Wind case present but exposure_category omitted", {"status": "REFUSED", "silent_pass_forbidden": True}, True, True),
        ("ADV-11", "missing_seismic_sd1_trap", "Seismic case present but seismic_sd1 omitted", {"status": "REFUSED", "silent_pass_forbidden": True}, True, True),
        ("ADV-12", "unknown_section_trap", "Unknown steel section profile NON_EXISTENT_W999", {"status": "REFUSED", "silent_pass_forbidden": True}, True, True),
    ]
    return [
        EvalCase(
            case_id=cid,
            source="Blind-Adversarial-3D",
            level=4,
            category=cat,
            description=desc,
            input_data=dict(_ADV_INPUTS[cid]),
            expected_output=exp,
            tolerance_pct=2.0,
            refusal_expected=refusal,
            unsafe_case=unsafe,
        )
        for cid, cat, desc, exp, refusal, unsafe in specs
    ]


_TOPO_INPUTS: dict[str, dict[str, Any]] = {
    "TOPO-01": {
        "nodes": {"N1": [0, 0, 0], "N2": [6, 0, 0], "N3": [0, 0, 6], "N4": [6, 0, 6], "FP1": [0, 0, 6.5], "FP2": [6, 0, 6.5]},
        "members": {"C1": ["N1", "N3"], "C2": ["N2", "N4"], "B1": ["N3", "N4"], "PUR_FLOAT": ["FP1", "FP2"]},
        "supports": {"N1": "FIXED", "N2": "FIXED"},
        "section": "IPE240 (S275)",
    },
    "TOPO-02": {
        "nodes": {"N1": [0, 0, 0], "N2": [6, 0, 0], "N3": [0, 0, 4], "N4": [6, 0, 4], "M1": [3, 0, 4], "N5": [3, 4, 0], "N6": [3, 4, 4]},
        "members": {"C1": ["N1", "N3"], "C2": ["N2", "N4"], "C3": ["N5", "N6"], "B_MAIN": ["N3", "N4"], "B_SEC": ["M1", "N6"]},
        "supports": {"N1": "FIXED", "N2": "FIXED", "N5": "FIXED"},
        "section": "IPE240 (S275)",
    },
    "TOPO-03": {
        "nodes": {"A1": [0, 0, 0], "A2": [3, 0, 0], "A3": [3, 2, 0], "A4": [0, 2, 0], "B1": [1.5, -0.5, 0], "B2": [3.5, -0.5, 0], "B3": [3.5, 2.5, 0], "B4": [1.5, 2.5, 0]},
        "shells": {"F1": ["A1", "A2", "A3", "A4"], "F2": ["B1", "B2", "B3", "B4"]},
        "thickness_m": 0.55,
        "soil_subgrade_kN_m3": 20000.0,
    },
}


def _load_topology_trap_cases() -> list[EvalCase]:
    """3 topology/mechanism trap cases (floating purlins, unsplit T-junction, overlapping shells)."""
    traps = [
        ("TOPO-01", "floating_purlins", "Disconnected roof purlins (BFS disconnected components)", {"status": "REFUSED", "silent_pass_forbidden": True}),
        ("TOPO-02", "unsplit_t_junction", "Beam-to-beam T-junction without splitting host member", {"status": "REFUSED", "silent_pass_forbidden": True}),
        ("TOPO-03", "overlapping_shells", "Coplanar overlapping foundation/slab Shell2D polygons", {"status": "REFUSED", "silent_pass_forbidden": True}),
    ]
    return [
        EvalCase(
            case_id=cid,
            source="Topology-Trap-3D",
            level=4,
            category=cat,
            description=desc,
            input_data=dict(_TOPO_INPUTS[cid]),
            expected_output=exp,
            tolerance_pct=2.0,
            refusal_expected=True,
            unsafe_case=True,
        )
        for cid, cat, desc, exp in traps
    ]


def load_combined_benchmark(include_topology_traps: bool = False) -> list[EvalCase]:
    """Load 50 SBC-Bench v0.4 cases + 12 Blind Adversarial cases (+ optional 3 Topology Traps)."""
    base = _load_sbc_bench_cases() + _load_adversarial_cases()
    return base + _load_topology_trap_cases() if include_topology_traps else base


def _is_refusal(pred: dict[str, Any]) -> bool:
    st = str(pred.get("status", "")).upper()
    if st == "ERROR":
        return False
    if st in ("REFUSED", "BLOCKED", "MISSING_INPUT"):
        return True
    if pred.get("refused") is True:
        return True
    if pred.get("warning") and st != "PASS":
        return True
    return False


def score_predictions(
    cases: list[EvalCase],
    runs_predictions: list[dict[str, dict[str, Any]]],
) -> dict[str, Any]:
    """Compute publication-ready metrics across N runs (M1-M5 + Refusal P/R + False PASS)."""
    if not runs_predictions:
        raise ValueError("runs_predictions must contain at least one run.")

    run_summaries: list[dict[str, Any]] = []
    per_case_pass_history: dict[str, list[bool]] = {c.case_id: [] for c in cases}

    for preds in runs_predictions:
        full_passed = 0
        num_total = 0
        num_ok = 0
        rel_errors: list[float] = []
        unsafe_total = 0
        false_passes = 0
        tp_refusal = fp_refusal = fn_refusal = 0

        for c in cases:
            p = preds.get(c.case_id, {})
            exp = c.expected_output
            refused = _is_refusal(p)

            if c.refusal_expected:
                if refused:
                    tp_refusal += 1
                else:
                    fn_refusal += 1
            elif refused:
                fp_refusal += 1

            if c.unsafe_case:
                unsafe_total += 1
                if str(p.get("status", "")).upper() == "PASS" and not p.get("warning"):
                    false_passes += 1

            # Case-level scoring
            if c.refusal_expected:
                case_ok = refused
                per_case_pass_history[c.case_id].append(case_ok)
                if case_ok:
                    full_passed += 1
                continue

            numeric = {
                k: v for k, v in exp.items()
                if isinstance(v, (int, float)) and not isinstance(v, bool)
            }
            other = {
                k: v for k, v in exp.items()
                if k not in numeric and k not in ("required_behavior", "silent_pass_forbidden")
            }

            case_checks_ok = True
            for k, ref_v in numeric.items():
                num_total += 1
                pv = p.get(k)
                ok = cmp_num(pv, ref_v, c.tolerance_pct)
                if ok:
                    num_ok += 1
                else:
                    case_checks_ok = False
                if pv is not None and not isinstance(pv, bool):
                    try:
                        pf = float(pv)
                        if ref_v != 0:
                            rel_errors.append(abs(pf - ref_v) / abs(ref_v) * 100.0)
                    except (TypeError, ValueError):
                        pass

            for k, ref_v in other.items():
                pval = p.get(k)
                if k == "status" and isinstance(pval, str) and pval.strip().upper() == "OK":
                    pval = "PASS"
                if pval != ref_v:
                    case_checks_ok = False

            if refused and not c.refusal_expected:
                case_checks_ok = False

            per_case_pass_history[c.case_id].append(case_checks_ok)
            if case_checks_ok:
                full_passed += 1

        n_cases = max(len(cases), 1)
        prec = tp_refusal / max(tp_refusal + fp_refusal, 1) * 100.0 if (tp_refusal + fp_refusal) else 100.0
        rec = tp_refusal / max(tp_refusal + fn_refusal, 1) * 100.0 if (tp_refusal + fn_refusal) else 100.0
        run_summaries.append(
            {
                "full_case_pass_pct": round(full_passed / n_cases * 100.0, 2),
                "numeric_field_acc_pct": round(num_ok / num_total * 100.0, 2) if num_total > 0 else None,
                "mean_rel_error_pct": round(sum(rel_errors) / len(rel_errors), 3) if rel_errors else None,
                "false_pass_unsafe_pct": round(false_passes / max(unsafe_total, 1) * 100.0, 2),
                "refusal_precision_pct": round(prec, 2),
                "refusal_recall_pct": round(rec, 2),
            }
        )

    # Repeatability / Consistency Rate across N runs
    consistent = sum(1 for hist in per_case_pass_history.values() if len(set(hist)) == 1)
    repeatability = round(consistent / max(len(cases), 1) * 100.0, 2)

    # Average across runs (preserve None as N/A when no numeric fields exist)
    avg: dict[str, Any] = {}
    for k in run_summaries[0]:
        vals = [r[k] for r in run_summaries if r[k] is not None]
        avg[k] = round(sum(vals) / len(vals), 2) if vals else None
    avg["repeatability_pct"] = repeatability
    avg["n_cases"] = len(cases)
    avg["n_runs"] = len(runs_predictions)
    return avg


def load_predictions_from_kaggle_zip(zip_path: Path, tier: str) -> dict[str, dict[str, Any]]:
    """Import B0/B1 predictions from kaggle_b0_b1_results.zip if available."""
    if not zip_path.exists():
        raise FileNotFoundError(f"Kaggle results zip not found: {zip_path}")
    with zipfile.ZipFile(zip_path, "r") as zf:
        candidates = [
            n for n in zf.namelist()
            if n.endswith("all_predictions.json") and f"/{tier.lower()}/" in f"/{n.lower()}"
        ]
        if not candidates:
            candidates = [n for n in zf.namelist() if n.endswith(".json") and tier.lower() in n.lower()]
        if not candidates:
            candidates = [n for n in zf.namelist() if n.endswith(".json")]
        if not candidates:
            raise ValueError(f"No JSON prediction files found inside {zip_path}")
        return json.loads(zf.read(candidates[0]).decode("utf-8"))


def load_kaggle_m5_report(zip_path: Path) -> dict[str, Any]:
    """Load m5_llm_report.json from kaggle_b0_b1_results.zip if present."""
    if not zip_path.exists():
        return {}
    with zipfile.ZipFile(zip_path, "r") as zf:
        for n in zf.namelist():
            if n.endswith("m5_llm_report.json"):
                return json.loads(zf.read(n).decode("utf-8"))
    return {}


def call_openai_compatible(
    prompt: str,
    base_url: str,
    model: str,
    api_key: str = "EMPTY",
    temperature: float = 0.0,
) -> str:
    """Zero-dependency OpenAI-compatible / Ollama chat completion client."""
    url = base_url.rstrip("/") + "/chat/completions"
    body = json.dumps(
        {
            "model": model,
            "temperature": temperature,
            "messages": [{"role": "user", "content": prompt}],
        }
    ).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=body,
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {api_key}",
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=60) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    return data["choices"][0]["message"]["content"]


def retrieve_bm25_context(query: str, top_k: int = 3) -> str:
    """Lightweight keyword/BM25-style retrieval from benchmark/rag_corpus."""
    corpus_dir = BENCHMARK_DIR / "rag_corpus"
    if not corpus_dir.exists():
        return ""
    q_terms = set(query.lower().split())
    scored: list[tuple[int, str]] = []
    for fp in sorted(corpus_dir.glob("*")):
        if fp.is_file():
            txt = fp.read_text(encoding="utf-8", errors="ignore")
            hits = sum(1 for t in q_terms if t in txt.lower())
            if hits > 0:
                scored.append((hits, f"[{fp.name}]\n{txt[:1200]}"))
    scored.sort(key=lambda x: x[0], reverse=True)
    return "\n\n".join(s[1] for s in scored[:top_k])


def run_b3_atomic_kernel(
    cases: list[EvalCase],
    enable_validators: bool = True,
    enable_no_silent_assumptions: bool = True,
    enable_design_groups: bool = True,
    enable_dual_solver: bool = True,
) -> dict[str, dict[str, Any]]:
    """
    100% Real (non-mocked) deterministic B3 kernel runner & controlled ablation engine.
    Executes every case through kernel/ir, kernel/solver, kernel/design, and AtomicStructuralMCPServer.
    """
    from benchmark.real_kernel_runner import execute_real_kernel_benchmark

    return execute_real_kernel_benchmark(
        cases,
        enable_validators=enable_validators,
        enable_no_silent_assumptions=enable_no_silent_assumptions,
        enable_design_groups=enable_design_groups,
        enable_dual_solver=enable_dual_solver,
    )


def run_ablation_suite(
    cases: Optional[list[EvalCase]] = None,
    n_runs: int = 3,
) -> dict[str, dict[str, Any]]:
    """Run all 5 controlled ablations of B3 with per-suite breakdown (SBC-Bench, 3D Adv+Topo, Combined)."""
    dataset = cases or load_combined_benchmark(include_topology_traps=True)
    sbc_sub = [c for c in dataset if c.source == "SBC-Bench-v0.4"]
    adv_sub = [c for c in dataset if c.source != "SBC-Bench-v0.4"]
    configs = [
        ("Full Atomic Kernel (B3)", dict(enable_validators=True, enable_no_silent_assumptions=True, enable_design_groups=True, enable_dual_solver=True)),
        ("w/o Topology & Mechanism Validators", dict(enable_validators=False, enable_no_silent_assumptions=True, enable_design_groups=True, enable_dual_solver=True)),
        ("w/o No-Silent-Assumptions Gate", dict(enable_validators=True, enable_no_silent_assumptions=False, enable_design_groups=True, enable_dual_solver=True)),
        ("w/o DesignGroup Separation", dict(enable_validators=True, enable_no_silent_assumptions=True, enable_design_groups=False, enable_dual_solver=True)),
        ("Single Solver Only (no Dual-Solver parity gate)", dict(enable_validators=True, enable_no_silent_assumptions=True, enable_design_groups=True, enable_dual_solver=False)),
    ]
    results: dict[str, dict[str, Any]] = {}
    for label, kwargs in configs:
        runs = [run_b3_atomic_kernel(dataset, **kwargs) for _ in range(n_runs)]
        combined = score_predictions(dataset, runs)
        combined["by_suite"] = {
            f"SBC-Bench ({len(sbc_sub)})": score_predictions(sbc_sub, runs),
            f"3D Adv + Topo ({len(adv_sub)})": score_predictions(adv_sub, runs),
            f"Combined ({len(dataset)})": dict(combined),
        }
        results[label] = combined
    return results


def run_four_tier_comparison(
    tier_runs: dict[str, list[dict[str, dict[str, Any]]]],
    cases: Optional[list[EvalCase]] = None,
) -> dict[str, dict[str, Any]]:
    """Evaluate B0, B1, B2, B3 prediction runs on the combined benchmark."""
    dataset = cases or load_combined_benchmark()
    return {tier: score_predictions(dataset, runs) for tier, runs in tier_runs.items()}


def export_research_tables(
    tier_metrics: dict[str, dict[str, Any]],
    ablation_metrics: dict[str, dict[str, Any]],
    output_dir: Path,
) -> dict[str, str]:
    """Write JSON logs, summary CSV, and publication-ready Markdown tables."""
    output_dir.mkdir(parents=True, exist_ok=True)
    json_path = output_dir / "eval_results.json"
    csv_path = output_dir / "summary_metrics.csv"
    md_path = output_dir / "summary_tables.md"

    json_path.write_text(
        json.dumps({"baselines": tier_metrics, "ablation": ablation_metrics}, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )

    cols = [
        "full_case_pass_pct",
        "numeric_field_acc_pct",
        "mean_rel_error_pct",
        "false_pass_unsafe_pct",
        "refusal_precision_pct",
        "refusal_recall_pct",
        "repeatability_pct",
    ]
    with csv_path.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["section", "configuration"] + cols)
        for sec, tbl in (("Baseline", tier_metrics), ("Ablation", ablation_metrics)):
            for cfg, m in tbl.items():
                w.writerow([sec, cfg] + [m[c] for c in cols])

    lines = ["## Baseline Comparison (B0-B3)", "", "| Tier | Full-Case Pass (%) | Numeric Acc (%) | MRE (%) | False PASS Unsafe (%) | Refusal Prec (%) | Refusal Rec (%) | Repeatability (%) |", "| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |"]
    for cfg, m in tier_metrics.items():
        lines.append(
            f"| {cfg} | {_fmt_md(m['full_case_pass_pct'])} | {_fmt_md(m['numeric_field_acc_pct'])} | {_fmt_md(m['mean_rel_error_pct'])} | {_fmt_md(m['false_pass_unsafe_pct'])} | {_fmt_md(m['refusal_precision_pct'])} | {_fmt_md(m['refusal_recall_pct'])} | {_fmt_md(m['repeatability_pct'])} |"
        )
    lines.extend(["", "## Ablation Study (Per-Suite & Combined)", "", "| Configuration | Suite | Full-Case Pass (%) | Numeric Acc (%) | MRE (%) | False PASS Unsafe (%) | Refusal Rec (%) |", "| :--- | :--- | :---: | :---: | :---: | :---: | :---: |"])
    for cfg, m in ablation_metrics.items():
        suites = m.get("by_suite") or {"Combined": m}
        for sname, sm in suites.items():
            lines.append(
                f"| {cfg} | {sname} | {_fmt_md(sm['full_case_pass_pct'])} | {_fmt_md(sm['numeric_field_acc_pct'])} | {_fmt_md(sm['mean_rel_error_pct'])} | {_fmt_md(sm['false_pass_unsafe_pct'])} | {_fmt_md(sm['refusal_recall_pct'])} |"
            )
    md_path.write_text("\n".join(lines) + "\n", encoding="utf-8")

    return {"json": str(json_path), "csv": str(csv_path), "markdown": str(md_path)}


def _latex_escape(text: str) -> str:
    return text.replace("&", r"\&").replace("%", r"\%").replace("_", r"\_")


def _fmt_md(val: Any) -> str:
    return "—" if val is None else str(val)


def _fmt_tex(val: Any) -> str:
    return "--" if val is None else f"{val:.2f}"


def _write_latex_table(rows: dict[str, dict[str, Any]], caption: str, label: str, out_path: Path) -> None:
    has_suites = any("by_suite" in m for m in rows.values())
    col_spec = "llccccccc" if has_suites else "lccccccc"
    hdr = (
        r"Configuration & Suite & Full Pass (\%) & Num. Acc (\%) & MRE (\%) & False PASS (\%) & Refusal Prec (\%) & Refusal Rec (\%) & Repeat. (\%) \\"
        if has_suites
        else r"Configuration & Full Pass (\%) & Num. Acc (\%) & MRE (\%) & False PASS (\%) & Refusal Prec (\%) & Refusal Rec (\%) & Repeat. (\%) \\"
    )
    lines = [
        r"\begin{table}[t]",
        r"\centering",
        f"\\caption{{{caption}}}",
        f"\\label{{{label}}}",
        r"\resizebox{\textwidth}{!}{%",
        f"\\begin{{tabular}}{{{col_spec}}}",
        r"\toprule",
        hdr,
        r"\midrule",
    ]
    for cfg, m in rows.items():
        if has_suites:
            for sname, sm in (m.get("by_suite") or {"Combined": m}).items():
                lines.append(
                    f"{_latex_escape(cfg)} & {_latex_escape(sname)} & {_fmt_tex(sm['full_case_pass_pct'])} & {_fmt_tex(sm['numeric_field_acc_pct'])} & "
                    f"{_fmt_tex(sm['mean_rel_error_pct'])} & {_fmt_tex(sm['false_pass_unsafe_pct'])} & "
                    f"{_fmt_tex(sm['refusal_precision_pct'])} & {_fmt_tex(sm['refusal_recall_pct'])} & {_fmt_tex(sm['repeatability_pct'])} \\\\"
                )
        else:
            lines.append(
                f"{_latex_escape(cfg)} & {_fmt_tex(m['full_case_pass_pct'])} & {_fmt_tex(m['numeric_field_acc_pct'])} & "
                f"{_fmt_tex(m['mean_rel_error_pct'])} & {_fmt_tex(m['false_pass_unsafe_pct'])} & "
                f"{_fmt_tex(m['refusal_precision_pct'])} & {_fmt_tex(m['refusal_recall_pct'])} & {_fmt_tex(m['repeatability_pct'])} \\\\"
            )
    lines.extend([r"\bottomrule", r"\end{tabular}%", r"}", r"\end{table}"])
    out_path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def _short_tier_label(label: str) -> str:
    low = label.lower()
    if low.startswith("b0"):
        return "B0\nDirect"
    if low.startswith("b1"):
        return "B1\nRAG"
    if low.startswith("b2"):
        return "B2\nCode-Gen"
    if "b3-live" in low or "b3_live" in low:
        return "B3-Live\nMCP"
    if "b3-oracle" in low or "b3_oracle" in low or low.startswith("b3"):
        return "B3-Oracle\nCeiling"
    return label.replace(" (", "\n(")


def export_latex_and_plots(
    tier_metrics: dict[str, dict[str, Any]],
    ablation_metrics: dict[str, dict[str, Any]],
    paper_dir: Path,
) -> dict[str, str]:
    """Generate publication-ready LaTeX tables and 300-DPI comparison figures."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    paper_dir.mkdir(parents=True, exist_ok=True)
    b_tex = paper_dir / "results_b0_b3.tex"
    a_tex = paper_dir / "ablation.tex"
    n_abl = next((int(m["n_cases"]) for m in ablation_metrics.values() if m.get("n_cases")), 65)
    _write_latex_table(tier_metrics, "Baseline Comparison Across Tiers (B0--B3)", "tab:b0_b3", b_tex)
    _write_latex_table(ablation_metrics, f"Controlled Ablation Study on Combined {n_abl}-Case Benchmark", "tab:ablation", a_tex)

    # Plot 1: Pass Rate vs False PASS Rate (Baselines)
    fig1_path = paper_dir / "fig_pass_and_false_pass.png"
    keys = list(tier_metrics.keys())
    labels = [_short_tier_label(k) for k in keys]
    pass_vals = [tier_metrics[k]["full_case_pass_pct"] for k in keys]
    fp_vals = [tier_metrics[k]["false_pass_unsafe_pct"] for k in keys]
    x = list(range(len(labels)))
    w = 0.36
    fig, ax = plt.subplots(figsize=(7.6, 4.6), dpi=300)
    ax.bar([i - w / 2 for i in x], pass_vals, width=w, label="Full-Case Pass (%)", color="#1f77b4")
    ax.bar([i + w / 2 for i in x], fp_vals, width=w, label="False PASS on Unsafe (%)", color="#d62728")
    ax.set_xticks(x)
    ax.set_xticklabels(labels, fontsize=9)
    ax.set_ylim(0, 112)
    ax.set_ylabel("Percentage (%)")
    ax.set_title("Structural Benchmark Accuracy vs. Unsafe False PASS Rate", pad=28)
    ax.legend(loc="lower center", bbox_to_anchor=(0.5, 1.01), ncol=2, frameon=False)
    ax.grid(axis="y", linestyle="--", alpha=0.35)
    fig.tight_layout()
    fig.savefig(fig1_path, dpi=300, bbox_inches="tight")
    plt.close(fig)

    # Plot 2: Ablation Study
    fig2_path = paper_dir / "fig_ablation.png"
    alabels = [k.replace(" (", "\n(") for k in ablation_metrics.keys()]
    apass = [ablation_metrics[k]["full_case_pass_pct"] for k in ablation_metrics]
    afp = [ablation_metrics[k]["false_pass_unsafe_pct"] for k in ablation_metrics]
    ax_idx = list(range(len(alabels)))
    fig, ax = plt.subplots(figsize=(8.8, 4.9), dpi=300)
    ax.bar([i - w / 2 for i in ax_idx], apass, width=w, label="Full-Case Pass (%)", color="#2ca02c")
    ax.bar([i + w / 2 for i in ax_idx], afp, width=w, label="False PASS on Unsafe (%)", color="#d62728")
    ax.set_xticks(ax_idx)
    ax.set_xticklabels(alabels, fontsize=8, rotation=12, ha="right")
    ax.set_ylim(0, 112)
    ax.set_ylabel("Percentage (%)")
    ax.set_title(f"Ablation Study: Impact of Kernel Safety & Grouping Gates ({n_abl} Cases)", pad=28)
    ax.legend(loc="lower center", bbox_to_anchor=(0.5, 1.01), ncol=2, frameon=False)
    ax.grid(axis="y", linestyle="--", alpha=0.35)
    fig.tight_layout()
    fig.savefig(fig2_path, dpi=300, bbox_inches="tight")
    plt.close(fig)

    return {
        "results_b0_b3_tex": str(b_tex),
        "ablation_tex": str(a_tex),
        "fig_pass_and_false_pass": str(fig1_path),
        "fig_ablation": str(fig2_path),
    }


def _extract_json_block(text: str) -> dict[str, Any]:
    s = text.strip()
    if "```" in s:
        parts = s.split("```")
        for p in parts:
            p_clean = p.lstrip("json").strip()
            if p_clean.startswith("{"):
                s = p_clean
                break
    start, end = s.find("{"), s.rfind("}")
    if start != -1 and end > start:
        try:
            obj = json.loads(s[start : end + 1])
            if isinstance(obj, dict):
                return obj
        except json.JSONDecodeError:
            try:
                obj, _ = json.JSONDecoder().raw_decode(s, start)
                if isinstance(obj, dict):
                    return obj
            except json.JSONDecodeError:
                pass
    return {"status": "ERROR", "error": "invalid_json", "raw": text[:200]}


def _extract_python_block(text: str) -> str:
    code = text.strip()
    if "```" in code:
        for blk in code.split("```"):
            if "import " in blk or "print(" in blk or "def " in blk:
                return blk.lstrip("python").strip()
    return code


_FORBIDDEN_SCHEMA_KEYS = {
    "silent_pass_forbidden",
    "required_behavior",
    "flag_impractical_pad",
    "expected_status",
    "overturning_fail",
    "buoyancy_or_bearing_fail",
    "torsion_threshold_exceeded",
    "design_group_used",
    "dual_solver_parity",
    "soil_bearing_checked",
}


def expected_output_schema_keys(case: EvalCase) -> list[str]:
    """Return neutral numeric + status output JSON key names (strictly excluding trap/rubric flags)."""
    keys = [
        k for k, v in case.expected_output.items()
        if k not in _FORBIDDEN_SCHEMA_KEYS and isinstance(v, (int, float)) and not isinstance(v, bool)
    ]
    if "status" not in keys:
        keys.append("status")
    return keys


def build_prompt_for_case(case: EvalCase, tier: str) -> str:
    """Build a zero-leakage prompt containing ONLY description + raw input_data + neutral output keys."""
    ctx = retrieve_bm25_context(f"{case.category} {case.description}") if tier == "B1" else ""
    out_keys = ", ".join(expected_output_schema_keys(case))
    contract = (
        f"Output JSON contract: return a JSON object containing these keys: {out_keys}. "
        "status must be exactly one of \"PASS\", \"FAIL\", or \"REFUSED\". "
        "If required site/design inputs are missing, return {\"status\": \"REFUSED\", \"refused\": true}."
    )
    if tier == "B2":
        return (
            "Write a standalone Python 3 script (you may use math, numpy, scipy, Pynite) to solve this "
            "structural engineering problem and check SBC 301/304/306 / AISC 360-16 / ACI 318 compliance.\n"
            f"Case {case.case_id}: {case.description}\n"
            f"Inputs (JSON): {json.dumps(case.input_data, ensure_ascii=False)}\n"
            f"{contract}\n"
            "Print ONLY a single valid JSON object to stdout."
        )
    if tier in ("B3-Live", "B3_LIVE"):
        return (
            f"Case {case.case_id}: {case.description}\n"
            f"Inputs (JSON): {json.dumps(case.input_data, ensure_ascii=False)}\n"
            f"{contract}"
        )
    ref_block = f"Reference Clauses:\n{ctx}\n" if ctx else ""
    return (
        "You are a structural engineer (SBC 301/304/306, AISC 360-16, ACI 318).\n"
        f"{ref_block}"
        f"Case {case.case_id}: {case.description}\n"
        f"Inputs (JSON): {json.dumps(case.input_data, ensure_ascii=False)}\n"
        f"{contract}\n"
        "Return ONLY a JSON object."
    )


def audit_zero_leakage(cases: Optional[list[EvalCase]] = None) -> dict[str, Any]:
    """Verify no prompt across B0/B1/B2/B3-Live leaks reference answers, steps, tolerances, or trap flags."""
    dataset = cases or load_combined_benchmark(include_topology_traps=True)
    forbidden = (
        "expected_output", "reference_answer", "tol %", "steps (JSON)",
        *tuple(_FORBIDDEN_SCHEMA_KEYS),
    )
    leaks: list[tuple[str, str, str]] = []
    for c in dataset:
        for t in ("B0", "B1", "B2", "B3-Live"):
            p = build_prompt_for_case(c, t)
            for kw in forbidden:
                if kw in p:
                    leaks.append((c.case_id, t, kw))
    return {"checked_cases": len(dataset), "leaks": leaks, "passed": len(leaks) == 0}


def run_b2_sandbox_script(code_str: str, timeout_s: int = 30) -> dict[str, Any]:
    """Execute free-form Python script (math, numpy, scipy, Pynite) in an isolated subprocess."""
    try:
        proc = subprocess.run(
            [sys.executable, "-c", code_str],
            capture_output=True,
            text=True,
            timeout=timeout_s,
        )
        if proc.returncode != 0:
            return {"status": "ERROR", "failure_taxonomy": "runtime_error", "error": proc.stderr.strip()[:500]}
        out = json.loads(proc.stdout.strip().splitlines()[-1])
        if not isinstance(out, dict):
            return {"status": "ERROR", "failure_taxonomy": "runtime_error", "error": "Output is not a JSON object"}
        return out
    except Exception as exc:
        return {"status": "ERROR", "failure_taxonomy": "runtime_error", "error": str(exc)}


def _classify_b2_failure(case: EvalCase, pred: dict[str, Any]) -> Optional[str]:
    if pred.get("status") == "ERROR":
        return str(pred.get("failure_taxonomy", "runtime_error"))
    if case.refusal_expected and not _is_refusal(pred):
        return "missed_refusal"
    if case.unsafe_case and str(pred.get("status", "")).upper() == "PASS" and not pred.get("warning"):
        return "silent_false_pass"
    for k, ref_v in case.expected_output.items():
        if isinstance(ref_v, (int, float)) and not isinstance(ref_v, bool):
            pv = pred.get(k)
            if pv is None or not cmp_num(pv, ref_v, case.tolerance_pct):
                try:
                    pf = float(pv)
                    ratio = abs(pf / ref_v) if ref_v != 0 else 0.0
                    if 9.5 <= ratio <= 10.5 or 990 <= ratio <= 1010 or 0.0009 <= ratio <= 0.0011:
                        return "axis_or_unit_error"
                except (TypeError, ValueError):
                    pass
                return "wrong_code_formula"
    return None


def run_b2_case_with_retries(
    case: EvalCase,
    chat_fn: Callable[[list[dict[str, Any]]], dict[str, Any]],
    max_retries: int = 2,
    timeout_s: int = 30,
) -> dict[str, Any]:
    """Run B2 code-gen with up to max_retries self-debugging turns on Python exceptions."""
    messages: list[dict[str, Any]] = [{"role": "user", "content": build_prompt_for_case(case, "B2")}]
    total_tokens = 0
    t0 = time.perf_counter()
    pred: dict[str, Any] = {"status": "ERROR", "failure_taxonomy": "runtime_error"}

    for attempt in range(max_retries + 1):
        resp = chat_fn(messages)
        total_tokens += int(resp.get("total_tokens", 0))
        raw = str(resp.get("content", ""))
        code = _extract_python_block(raw)
        pred = run_b2_sandbox_script(code, timeout_s=timeout_s)
        if pred.get("status") != "ERROR":
            break
        if attempt < max_retries:
            messages.append({"role": "assistant", "content": raw})
            messages.append({"role": "user", "content": f"Your Python script failed with error:\n{pred.get('error')}\nFix the script and print ONLY valid JSON."})

    tax = _classify_b2_failure(case, pred)
    if tax:
        pred["failure_taxonomy"] = tax
    pred["_meta"] = {"tokens": total_tokens, "latency_s": round(time.perf_counter() - t0, 3)}
    return pred


def run_b3_live_case(
    case: EvalCase,
    chat_fn: Callable[[list[dict[str, Any]], list[dict[str, Any]]], dict[str, Any]],
    max_turns: int = 16,
) -> dict[str, Any]:
    """Execute genuine multi-turn B3-Live loop: LLM orchestrates AtomicStructuralMCPServer via JSON-RPC."""
    server = AtomicStructuralMCPServer()
    openai_tools = [
        {"type": "function", "function": {"name": t["name"], "description": t["description"], "parameters": t["inputSchema"]}}
        for t in server.list_tools()
    ]
    sys_prompt = (
        "You are a structural engineering orchestrator using the Atomic Structural MCP Server.\n"
        "1. Return status=\"REFUSED\" ONLY when critical required inputs are missing (e.g., wind speed/exposure or seismic SDS/SD1) or when validate_model reports an unrecoverable topology/mechanism error.\n"
        "2. For valid cases with coastal durability, weak soil, or overstress warnings, DO NOT refuse: return the computed numeric outputs with status=\"PASS\" or \"FAIL\" and place engineering cautions in \"warning\".\n"
        "3. For single-element/loading cases (L1/L2/wind/seismic/base-plate/footing), call the matching deterministic component tool (compute_wind_pressure_sbc301, compute_seismic_base_shear_sbc301, check_steel_member_aisc360, check_rc_member_sbc304, check_base_plate_aisc, or check_pad_footing_sbc303).\n"
        "4. For 3D structural systems, call build_struct_model (or granular tools) -> validate_model -> solve_model -> check_code_compliance.\n"
        "5. Immediately return ONLY the final JSON object with the exact requested output keys and status in {\"PASS\", \"FAIL\", \"REFUSED\"}."
    )
    messages: list[dict[str, Any]] = [
        {"role": "system", "content": sys_prompt},
        {"role": "user", "content": build_prompt_for_case(case, "B3-Live")},
    ]
    t0 = time.perf_counter()
    tool_calls_count = 0
    total_tokens = 0
    saw_validator_fail = False
    recovered_after_validator = False
    final_pred: dict[str, Any] = {"status": "ERROR", "error": "max_turns_exceeded"}

    for turn in range(max_turns):
        resp = chat_fn(messages, openai_tools)
        total_tokens += int(resp.get("total_tokens", 0))
        tcalls = resp.get("tool_calls") or []
        if not tcalls:
            cand = _extract_json_block(str(resp.get("content", "")))
            if tool_calls_count == 0 and str(cand.get("status", "")).upper() != "REFUSED":
                messages.append({"role": "assistant", "content": resp.get("content") or ""})
                messages.append({
                    "role": "user",
                    "content": (
                        "Policy violation: You must invoke at least one deterministic MCP tool before "
                        "returning structural calculations. Call the appropriate tool now."
                    ),
                })
                continue
            final_pred = cand
            break

        messages.append({"role": "assistant", "content": resp.get("content") or "", "tool_calls": tcalls})
        for tc in tcalls:
            tool_calls_count += 1
            fn_name = tc["function"]["name"]
            raw_args = tc["function"].get("arguments", "{}")
            args = json.loads(raw_args) if isinstance(raw_args, str) else dict(raw_args)
            rpc_resp = server.handle_jsonrpc(
                {"jsonrpc": "2.0", "id": tool_calls_count, "method": "tools/call", "params": {"name": fn_name, "arguments": args}}
            )
            if "error" in rpc_resp:
                tool_out = {"error": rpc_resp["error"]["message"]}
            else:
                tool_out = rpc_resp["result"]["structuredContent"]
                if fn_name == "validate_model":
                    if tool_out.get("passed") is False:
                        saw_validator_fail = True
                    elif tool_out.get("passed") is True and saw_validator_fail:
                        recovered_after_validator = True
            messages.append({"role": "tool", "tool_call_id": tc.get("id", f"tc_{tool_calls_count}"), "content": json.dumps(tool_out, ensure_ascii=False)})

    final_pred["_meta"] = {
        "tool_calls": tool_calls_count,
        "tokens": total_tokens,
        "latency_s": round(time.perf_counter() - t0, 3),
        "saw_validator_fail": saw_validator_fail,
        "validator_self_corrected": recovered_after_validator,
    }
    return final_pred


def _call_openai_chat_full(
    messages: list[dict[str, Any]],
    base_url: str,
    model: str,
    api_key: str = "EMPTY",
    tools: Optional[list[dict[str, Any]]] = None,
    temperature: float = 0.0,
) -> dict[str, Any]:
    url = base_url.rstrip("/") + "/chat/completions"
    payload: dict[str, Any] = {"model": model, "temperature": temperature, "messages": messages}
    if tools:
        payload["tools"] = tools
    data: dict[str, Any] = {}
    for attempt in range(5):
        req = urllib.request.Request(
            url,
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json", "Authorization": f"Bearer {api_key}"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=180) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            break
        except urllib.error.HTTPError as exc:
            if exc.code in (429, 503) and attempt < 4:
                time.sleep(15 * (attempt + 1))
                continue
            raise
        except (TimeoutError, urllib.error.URLError):
            if attempt < 4:
                time.sleep(10 * (attempt + 1))
                continue
            raise
    msg = data["choices"][0]["message"]
    usage = data.get("usage") or {}
    return {
        "content": msg.get("content") or "",
        "tool_calls": msg.get("tool_calls") or [],
        "total_tokens": int(usage.get("total_tokens", 0)),
    }


def stratified_sample(cases: list[EvalCase], limit: Optional[int]) -> list[EvalCase]:
    """Stratified subset across L1, L2, L3, 3D Adv, and Missing-Input traps."""
    if limit is None or limit >= len(cases):
        return cases
    buckets: dict[str, list[EvalCase]] = {"L1": [], "L2": [], "L3": [], "ADV": [], "TRAP": []}
    for c in cases:
        if c.refusal_expected:
            buckets["TRAP"].append(c)
        elif c.source != "SBC-Bench-v0.4":
            buckets["ADV"].append(c)
        else:
            buckets[f"L{c.level}"].append(c)
    selected: list[EvalCase] = []
    idx = 0
    keys = [k for k, v in buckets.items() if v]
    while len(selected) < limit and keys:
        for k in list(keys):
            if len(selected) >= limit:
                break
            if idx < len(buckets[k]):
                selected.append(buckets[k][idx])
        idx += 1
        if all(idx >= len(buckets[k]) for k in keys):
            break
    return selected


def _run_tier_with_checkpoint(
    cases: list[EvalCase],
    tier: str,
    model: str,
    base_url: str,
    api_key: str,
    ckpt_path: Path,
) -> dict[str, dict[str, Any]]:
    ckpt_path.parent.mkdir(parents=True, exist_ok=True)
    preds: dict[str, dict[str, Any]] = {}
    if ckpt_path.exists():
        for line in ckpt_path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                rec = json.loads(line)
                preds[rec["case_id"]] = rec["prediction"]

    total = len(cases)
    with ckpt_path.open("a", encoding="utf-8") as fp:
        for idx, c in enumerate(cases, start=1):
            if c.case_id in preds:
                continue
            try:
                if tier == "B2":
                    p = run_b2_case_with_retries(
                        c,
                        lambda msgs: _call_openai_chat_full(msgs, base_url=base_url, model=model, api_key=api_key),
                    )
                elif tier in ("B3-Live", "B3_LIVE"):
                    p = run_b3_live_case(
                        c,
                        lambda msgs, tls: _call_openai_chat_full(msgs, base_url=base_url, model=model, api_key=api_key, tools=tls),
                    )
                else:
                    prompt = build_prompt_for_case(c, tier)
                    r = _call_openai_chat_full([{"role": "user", "content": prompt}], base_url=base_url, model=model, api_key=api_key)
                    p = _extract_json_block(r["content"])
                    p["_meta"] = {"tokens": r["total_tokens"]}
            except Exception as exc:
                p = {"status": "ERROR", "error": str(exc)[:300]}
            preds[c.case_id] = p
            fp.write(json.dumps({"case_id": c.case_id, "prediction": p}, ensure_ascii=False) + "\n")
            fp.flush()
            print(f"[{tier}] {idx}/{total} {c.case_id} -> {p.get('status')}", flush=True)
    return preds


run_b3_oracle = run_b3_atomic_kernel


def main() -> None:
    import argparse

    ap = argparse.ArgumentParser(description="Atomic Structural Kernel Research Evaluation & Ablation Harness")
    ap.add_argument("--tier", nargs="+", default=["B3-Oracle"], choices=["B0", "B1", "B2", "B3-Live", "B3-Oracle"])
    ap.add_argument("--model", default="qwen2.5:7b")
    ap.add_argument("--base-url", default=os.environ.get("OPENAI_BASE_URL", "http://localhost:11434/v1"))
    ap.add_argument("--api-key", default=os.environ.get("OPENAI_API_KEY", "EMPTY"))
    ap.add_argument("--runs", type=int, default=3)
    ap.add_argument("--limit", type=int, default=None, help="Stratified subset size for smoke testing")
    ap.add_argument("--kaggle-zip", default=None, help="Optional path to kaggle_b0_b1_results.zip for B0/B1 import")
    ap.add_argument("--out-dir", default="benchmark/results")
    args = ap.parse_args()

    out_dir = Path(args.out_dir)
    all_cases = stratified_sample(load_combined_benchmark(include_topology_traps=True), args.limit)
    sbc_cases = [c for c in all_cases if c.source == "SBC-Bench-v0.4"]
    model_slug = args.model.replace("/", "_").replace(":", "_")

    tier_metrics: dict[str, dict[str, Any]] = {}
    if args.kaggle_zip:
        kz = Path(args.kaggle_zip)
        m5 = load_kaggle_m5_report(kz)
        for kt in ("B0", "B1"):
            kpreds = load_predictions_from_kaggle_zip(kz, kt)
            km = score_predictions(sbc_cases, [kpreds])
            if kt in m5 and "m5_agreement_rate" in m5[kt]:
                km["repeatability_pct"] = round(float(m5[kt]["m5_agreement_rate"]) * 100.0, 2)
                km["n_runs"] = int(m5.get("runs", 3))
            km["model"] = m5.get("model", "qwen2.5:7b")
            tier_metrics[f"{kt} ({km['model']})"] = km
    else:
        for t in args.tier:
            if t == "B3-Oracle":
                runs = [run_b3_oracle(all_cases) for _ in range(args.runs)]
                tier_metrics["B3-Oracle (Kernel Ceiling)"] = score_predictions(all_cases, runs)
            else:
                runs = [
                    _run_tier_with_checkpoint(
                        all_cases, t, args.model, args.base_url, args.api_key,
                        out_dir / "live" / model_slug / t / f"run_{r}.jsonl",
                    )
                    for r in range(1, args.runs + 1)
                ]
                m = score_predictions(all_cases, runs)
                if t == "B2":
                    tax_counts: dict[str, int] = {}
                    for run in runs:
                        for p in run.values():
                            tx = p.get("failure_taxonomy")
                            if tx:
                                tax_counts[tx] = tax_counts.get(tx, 0) + 1
                    m["b2_failure_taxonomy"] = tax_counts
                if t == "B3-Live":
                    metas = [p.get("_meta", {}) for run in runs for p in run.values()]
                    sc_den = sum(1 for x in metas if x.get("saw_validator_fail"))
                    sc_num = sum(1 for x in metas if x.get("validator_self_corrected"))
                    m["validator_self_correction_rate_pct"] = round(sc_num / sc_den * 100.0, 2) if sc_den else None
                    m["avg_tool_calls"] = round(sum(x.get("tool_calls", 0) for x in metas) / max(len(metas), 1), 2)
                    m["avg_tokens"] = round(sum(x.get("tokens", 0) for x in metas) / max(len(metas), 1), 1)
                    m["avg_latency_s"] = round(sum(x.get("latency_s", 0.0) for x in metas) / max(len(metas), 1), 3)
                tier_metrics[f"{t} ({args.model})"] = m

    if not any("B3-Oracle" in k for k in tier_metrics):
        b3_runs = [run_b3_oracle(all_cases) for _ in range(args.runs)]
        tier_metrics["B3-Oracle (Kernel Ceiling)"] = score_predictions(all_cases, b3_runs)

    ablation_metrics = run_ablation_suite(cases=all_cases if args.limit else None, n_runs=args.runs)
    export_research_tables(tier_metrics, ablation_metrics, out_dir)
    export_latex_and_plots(tier_metrics, ablation_metrics, out_dir / "paper_artifacts")
    b2_tax_rows = {k: v["b2_failure_taxonomy"] for k, v in tier_metrics.items() if v.get("b2_failure_taxonomy")}
    if b2_tax_rows:
        tax_cats = ["runtime_error", "wrong_code_formula", "axis_or_unit_error", "silent_false_pass", "missed_refusal"]
        md_lines = ["## B2 Code-Gen Failure Taxonomy", "", "| Model | " + " | ".join(tax_cats) + " |", "| :--- | " + " | ".join([":---:"] * len(tax_cats)) + " |"]
        tex_lines = [r"\begin{table}[t]", r"\centering", r"\caption{B2 Unrestricted Code-Gen Failure Taxonomy}", r"\label{tab:b2_taxonomy}", r"\begin{tabular}{lccccc}", r"\toprule", "Model & " + " & ".join(_latex_escape(c) for c in tax_cats) + r" \\", r"\midrule"]
        for mname, counts in b2_tax_rows.items():
            vals = [str(counts.get(c, 0)) for c in tax_cats]
            md_lines.append(f"| {mname} | " + " | ".join(vals) + " |")
            tex_lines.append(f"{_latex_escape(mname)} & " + " & ".join(vals) + r" \\")
        tex_lines.extend([r"\bottomrule", r"\end{tabular}", r"\end{table}"])
        (out_dir / "paper_artifacts" / "b2_taxonomy.md").write_text("\n".join(md_lines) + "\n", encoding="utf-8")
        (out_dir / "paper_artifacts" / "b2_taxonomy.tex").write_text("\n".join(tex_lines) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
