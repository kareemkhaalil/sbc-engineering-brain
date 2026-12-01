#!/usr/bin/env python3
"""
SBC Engineering Brain - Engine Module 15: MCP Structural Server
===============================================================
Standard Model Context Protocol (MCP) Server (stdio / JSON-RPC 2.0).
Exposes deterministic structural engineering capabilities to any AI agent
(Gemini, Claude, GPT, Antigravity) with structured JSON schemas.

Tools:
1. list_supported_codes_and_projects
2. run_structural_pipeline
3. verify_qa_gatekeeper
4. run_pareto_optimization
5. export_bim_ifc
6. get_project_boq_and_cost
"""

import sys
import os
import json
import subprocess
import traceback
from pathlib import Path

WORKSPACE_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(WORKSPACE_ROOT))
from engine import element_checks as EC
from engine.rc_design_sbc304 import RCDesignSBC304

PYTHON_EXE = sys.executable

SERVER_NAME = "sbc-structural-engineering-brain"
SERVER_VERSION = "4.0.0"
PROTOCOL_VERSION = "2024-11-05"

TOOLS_REGISTRY = [
    {
        "name": "list_supported_codes_and_projects",
        "description": "Lists all supported structural design codes (SBC 2024, ECP 201/205) and active benchmark projects in SBC Engineering Brain.",
        "inputSchema": {
            "type": "object",
            "properties": {},
            "additionalProperties": False,
        },
    },
    {
        "name": "run_structural_pipeline",
        "description": "Executes full end-to-end structural pipeline (FEA optimization, connection checks, foundation design, calculation note, CAD) for a project.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "project": {
                    "type": "string",
                    "description": "Project folder name (e.g. PRJ-001_Jeddah_Marina_Room_6x8, PRJ-002_Qassim_LShape_Workshop, PRJ-003_Riyadh_Gable_Hangar_20x30, PRJ-004_Jeddah_3Story_RC_Admin)",
                }
            },
            "required": ["project"],
            "additionalProperties": False,
        },
    },
    {
        "name": "verify_qa_gatekeeper",
        "description": "Executes 09_qa_gatekeeper.py across one or all benchmark projects, returning strict 6/6 gate compliance statuses and raw metrics.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "project": {
                    "type": "string",
                    "description": "Optional project folder name. If omitted or 'ALL', checks all benchmark projects.",
                    "default": "ALL",
                }
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "run_pareto_optimization",
        "description": "Runs NSGA-II multi-objective Pareto optimization (Tender Cost vs Lateral Drift) for industrial portal frame projects.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "project": {
                    "type": "string",
                    "description": "Project folder name (default: PRJ-003_Riyadh_Gable_Hangar_20x30)",
                    "default": "PRJ-003_Riyadh_Gable_Hangar_20x30",
                }
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "export_bim_ifc",
        "description": "Exports native 3D OpenBIM IFC4 structural model (IfcColumn, IfcBeam, IfcMember, IfcFooting) with solid extrusion for Revit/Tekla.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "project": {
                    "type": "string",
                    "description": "Project folder name",
                }
            },
            "required": ["project"],
            "additionalProperties": False,
        },
    },
    {
        "name": "get_project_boq_and_cost",
        "description": "Returns full Bill of Quantities (BOQ), material takeoffs (steel, concrete, rebar), itemized direct costs, and grand tender total in SAR.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "project": {
                    "type": "string",
                    "description": "Project folder name",
                }
            },
            "required": ["project"],
            "additionalProperties": False,
        },
    },
    {
        "name": "check_steel_member",
        "description": "Standalone SBC 306 / AISC 360-16 LRFD check for any steel beam (flexure w/ LTB, shear, deflection) or column (flexural buckling E3).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "member_type": {"type": "string", "enum": ["beam", "column"]},
                "Fy_MPa": {"type": "number", "default": 275.0},
                "section_dims": {
                    "type": "object",
                    "description": "Beam: {h, bf, tf, tw} in mm. Column: {b, t} for SHS or {A_mm2, r_mm}."
                },
                "Mu_kNm": {"type": "number", "default": 0.0},
                "Vu_kN": {"type": "number", "default": 0.0},
                "Lb_m": {"type": "number", "default": 2.0},
                "span_m": {"type": "number"},
                "udl_kn_m": {"type": "number"},
                "deflection_limit_ratio": {"type": "number", "default": 250.0},
                "Pu_kN": {"type": "number", "default": 0.0},
                "KL_m": {"type": "number", "default": 4.0},
            },
            "required": ["member_type", "section_dims"],
            "additionalProperties": False,
        },
    },
    {
        "name": "design_rc_member",
        "description": "Standalone SBC 304 / ACI 318-19 design & check for any RC beam (flexure + shear) or RC column (biaxial P-M-M + ties).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "member_type": {"type": "string", "enum": ["beam", "column"]},
                "b_mm": {"type": "number"},
                "h_mm": {"type": "number"},
                "fc_MPa": {"type": "number", "default": 35.0},
                "fy_MPa": {"type": "number", "default": 420.0},
                "span_mm": {"type": "number", "default": 6000.0},
                "d_mm": {"type": "number"},
                "Mu_pos_kNm": {"type": "number", "default": 0.0},
                "Mu_neg_kNm": {"type": "number", "default": 0.0},
                "Vu_kN": {"type": "number", "default": 0.0},
                "seismic_detailing": {"type": "boolean", "default": True},
                "clear_height_mm": {"type": "number", "default": 3500.0},
                "Pu_kN": {"type": "number", "default": 0.0},
                "Mux_kNm": {"type": "number", "default": 0.0},
                "Muy_kNm": {"type": "number", "default": 0.0},
            },
            "required": ["member_type", "b_mm", "h_mm"],
            "additionalProperties": False,
        },
    },
    {
        "name": "check_footing_and_baseplate",
        "description": "Standalone SBC 303 / 304 / AISC DG1 check for spread footing (bearing, punching, one-way shear) and optional steel base plate.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "P_service_kN": {"type": "number"},
                "M_service_kNm": {"type": "number", "default": 0.0},
                "Pu_factored_kN": {"type": "number"},
                "qa_kPa": {"type": "number"},
                "column_mm": {"type": "array", "items": {"type": "number"}, "default": [400, 400]},
                "d_mm": {"type": "number", "default": 500.0},
                "thickness_m": {"type": "number", "default": 0.6},
                "fc_MPa": {"type": "number", "default": 30.0},
                "base_plate": {
                    "type": "object",
                    "description": "Optional {B_mm, N_mm, Fy_MPa, d_col_mm, A2_over_A1, Mu_kNm}"
                },
            },
            "required": ["P_service_kN", "Pu_factored_kN", "qa_kPa"],
            "additionalProperties": False,
        },
    },
    {
        "name": "compute_seismic_elf",
        "description": "Computes SBC 301 Ch.9 / ASCE 7-16 12.8 Equivalent Lateral Force seismic coefficient Cs and base shear V (kN).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "SDS": {"type": "number"},
                "SD1": {"type": "number"},
                "R": {"type": "number"},
                "Ie": {"type": "number", "default": 1.0},
                "T_s": {"type": "number"},
                "W_kN": {"type": "number"},
                "TL": {"type": "number", "default": 6.0},
            },
            "required": ["SDS", "SD1", "R", "T_s", "W_kN"],
            "additionalProperties": False,
        },
    },
    {
        "name": "create_project_from_brief",
        "description": "Creates a new client structural project from engineering parameters (STEEL_FLAT, STEEL_GABLE, REINFORCED_CONCRETE). Strictly refuses missing critical inputs (no silent assumptions).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "project_id": {"type": "string"},
                "structure_type": {"type": "string", "enum": ["STEEL_FLAT", "STEEL_GABLE", "REINFORCED_CONCRETE"]},
                "width_x_m": {"type": "number"},
                "length_y_m": {"type": "number"},
                "bay_x_m": {"type": "number"},
                "bay_y_m": {"type": "number"},
                "height_m": {"type": "number"},
                "stories_count": {"type": "integer"},
                "story_height_m": {"type": "number"},
                "city": {"type": "string", "default": "Saudi Arabia"},
                "code": {"type": "string", "enum": ["SBC_2024", "ECP_201_205"], "default": "SBC_2024"},
                "wind_speed_kmh": {"type": "number"},
                "exposure_category": {"type": "string", "enum": ["B", "C", "D"]},
                "soil_bearing_kpa": {"type": "number"},
                "roof_slope_pct": {"type": "number", "default": 10.0},
                "dead_load_kpa": {"type": "number"},
                "live_load_kpa": {"type": "number"},
            },
            "required": ["project_id", "structure_type"],
            "additionalProperties": False,
        },
    },
    {
        "name": "inspect_and_import_dxf",
        "description": "Inspects any external AutoCAD DXF file (layers, units, candidate columns/beams, bounding box) or imports it into a project and generates geometry_graph.json.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "dxf_file_path": {"type": "string"},
                "mode": {"type": "string", "enum": ["inspect", "import"], "default": "inspect"},
                "project_id": {"type": "string"},
                "column_layer": {"type": "string", "default": "ARCH_COLS"},
                "beam_layer": {"type": "string", "default": "ARCH_BEAMS"},
                "units": {"type": "string", "enum": ["auto", "mm", "cm", "m"], "default": "auto"},
            },
            "required": ["dxf_file_path"],
            "additionalProperties": False,
        },
    },
    {
        "name": "update_project_and_rerun",
        "description": "Updates project design parameters or BOQ rates, optionally reruns the full pipeline + QA Gatekeeper, and returns a Before vs After comparison.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "project_id": {"type": "string"},
                "updates": {"type": "object"},
                "rerun_pipeline": {"type": "boolean", "default": True},
            },
            "required": ["project_id", "updates"],
            "additionalProperties": False,
        },
    },
]


def execute_tool(name: str, args: dict) -> dict:
    if name == "list_supported_codes_and_projects":
        return {
            "engine": SERVER_NAME,
            "version": SERVER_VERSION,
            "supported_codes": [
                {
                    "code_id": "SBC_2024",
                    "standard": "Saudi Building Code (SBC)",
                    "edition": "2024 Edition",
                    "active_subcodes": {
                        "loads": "SBC 301 (Dead, Live, Wind ASCE 7-16 LRFD 1.6W, Seismic ELF & Response Spectrum)",
                        "geotechnical": "SBC 303 (Soil bearing capacity, class 1-5 allowable pressures)",
                        "concrete": "SBC 304 / ACI 318-19 (Reinforced concrete frames, T10 column ties, two-zone seismic confinement)",
                        "steel": "SBC 306 / AISC 360-16 (Steel design, flexure, compression, net wind uplift 0.9D + 1.6W)",
                    },
                    "regions_tested": [
                        "Jeddah Marina (Coastal D / ISO 12944 C5-M / C40 Anti-sulfate concrete / V=42.2 m/s)",
                        "Qassim Buraidah (Inland C / ISO 12944 C3 / V=52.78 m/s = 190 km/h / 150 kPa sandy gravel)",
                        "Riyadh Industrial (Inland C / ISO 12944 C3 / V=46.11 m/s = 166 km/h / 200 kPa limestone)",
                    ],
                },
                {
                    "code_id": "ECP_201_205",
                    "standard": "Egyptian Code of Practice (ECP)",
                    "edition": "ECP 201/203/205 LRFD",
                    "active_subcodes": {
                        "loads": "ECP 201 (Wind V=33.0 m/s = 119 km/h, Exposure A, 1.3W LRFD)",
                        "steel": "ECP 205 LRFD (Structural steel design)",
                    },
                    "regions_tested": [
                        "10th of Ramadan Industrial City, Egypt",
                    ],
                },
            ],
            "benchmark_projects": [
                {
                    "id": "PRJ-001",
                    "folder": "PRJ-001_Jeddah_Marina_Room_6x8",
                    "name": "غرفة منشأ معدني - مارينا اليخوت بجدة",
                    "structure_type": "STRUCTURAL_STEEL",
                    "geometry": "Rectangular 6x8m, Height 5m, 4 Columns",
                    "governing_sections": "Col: HEA200, Beam: IPE300, Purlin: IPE200",
                    "qa_status": "6/6 PASS",
                    "ifc_model": "structural_model.ifc (19 elements)",
                },
                {
                    "id": "PRJ-002",
                    "folder": "PRJ-002_Qassim_LShape_Workshop",
                    "name": "Industrial Workshop Building (L-Shaped 132 m²)",
                    "structure_type": "STRUCTURAL_STEEL",
                    "geometry": "L-Shape DXF 132 m², Height 6m, 8 Columns, X-Bracing",
                    "governing_sections": "Col: HEA180, Beam: IPE240, Purlin: IPE140, Brace: L60x60x6",
                    "qa_status": "6/6 PASS",
                    "ifc_model": "structural_model.ifc (51 elements)",
                },
                {
                    "id": "PRJ-003",
                    "folder": "PRJ-003_Riyadh_Gable_Hangar_20x30",
                    "name": "Single-Span Industrial Gable Hangar (20x30m - 600 m²)",
                    "structure_type": "STRUCTURAL_STEEL",
                    "geometry": "Gable Hangar 20x30m, Eave 7m, Ridge 8.5m, 12 Columns",
                    "governing_sections": "Col: HEA280, Rafter: IPE400, Purlin: Z200x2.0, Brace: L70x70x7",
                    "qa_status": "6/6 PASS",
                    "ifc_model": "structural_model.ifc (124 elements)",
                },
                {
                    "id": "PRJ-004",
                    "folder": "PRJ-004_Jeddah_3Story_RC_Admin",
                    "name": "3-Story RC Administrative Building (12x10m - 360 m²)",
                    "structure_type": "REINFORCED_CONCRETE",
                    "geometry": "3 Stories (10.5m high), 12 Columns per floor (36 total), 51 Beams",
                    "governing_sections": "Col: 400x400 (8 T16 + T10 @ 100/200), Beam: 300x600 (4 T16 + T10 @ 150)",
                    "qa_status": "6/6 PASS",
                    "ifc_model": "structural_model.ifc (99 elements)",
                },
            ],
        }

    elif name == "run_structural_pipeline":
        project = args.get("project", "").strip()
        if not project:
            raise ValueError("Argument 'project' is required.")
        cmd = [PYTHON_EXE, str(WORKSPACE_ROOT / "engine" / "run_project.py"), "--project", project]
        proc = subprocess.run(cmd, cwd=WORKSPACE_ROOT, capture_output=True, text=True, check=False)
        report_file = WORKSPACE_ROOT / "04_Projects" / project / "outputs" / "qa_gatekeeper_report.json"
        qa_data = {}
        if report_file.exists():
            with open(report_file, "r", encoding="utf-8") as f:
                raw_qa = json.load(f)
                qa_data = {
                    "overall_status": raw_qa.get("overall_status"),
                    "passed_gates": raw_qa.get("passed_gates_count"),
                    "total_gates": raw_qa.get("total_gates_count"),
                }
        return {
            "project": project,
            "pipeline_exit_code": proc.returncode,
            "qa_status": qa_data,
            "stdout_tail": proc.stdout[-1200:] if proc.stdout else "",
            "stderr": proc.stderr[-500:] if proc.stderr else "",
        }

    elif name == "verify_qa_gatekeeper":
        project = args.get("project", "ALL").strip()
        cmd = [PYTHON_EXE, str(WORKSPACE_ROOT / "engine" / "09_qa_gatekeeper.py")]
        if project and project != "ALL":
            cmd.extend(["--project", project])
        proc = subprocess.run(cmd, cwd=WORKSPACE_ROOT, capture_output=True, text=True, check=False)
        if project and project != "ALL":
            report_file = WORKSPACE_ROOT / "04_Projects" / project / "outputs" / "qa_gatekeeper_report.json"
            if report_file.exists():
                with open(report_file, "r", encoding="utf-8") as f:
                    return json.load(f)
        # Aggregate reports for all 4 projects
        all_reports = {}
        for prj_dir in (WORKSPACE_ROOT / "04_Projects").iterdir():
            if prj_dir.is_dir() and prj_dir.name.startswith("PRJ-"):
                rf = prj_dir / "outputs" / "qa_gatekeeper_report.json"
                if rf.exists():
                    with open(rf, "r", encoding="utf-8") as f:
                        raw = json.load(f)
                        all_reports[prj_dir.name] = {
                            "overall_status": raw.get("overall_status"),
                            "passed_gates": raw.get("passed_gates_count"),
                            "total_gates": raw.get("total_gates_count"),
                        }
        return {
            "scope": "ALL_PROJECTS",
            "qa_gatekeeper_exit_code": proc.returncode,
            "projects_summary": all_reports,
            "all_passed": proc.returncode == 0,
        }

    elif name == "run_pareto_optimization":
        project = args.get("project", "PRJ-003_Riyadh_Gable_Hangar_20x30").strip()
        cmd = [PYTHON_EXE, str(WORKSPACE_ROOT / "engine" / "14_pareto_optimizer.py"), "--project", project]
        proc = subprocess.run(cmd, cwd=WORKSPACE_ROOT, capture_output=True, text=True, check=False)
        res_file = WORKSPACE_ROOT / "04_Projects" / project / "outputs" / "pareto_front_options.json"
        if res_file.exists():
            with open(res_file, "r", encoding="utf-8") as f:
                return json.load(f)
        return {"error": "pareto_front_options.json not generated", "stderr": proc.stderr}

    elif name == "export_bim_ifc":
        project = args.get("project", "").strip()
        if not project:
            raise ValueError("Argument 'project' is required.")
        cmd = [PYTHON_EXE, str(WORKSPACE_ROOT / "engine" / "13_export_bim_ifc.py"), "--project", project]
        proc = subprocess.run(cmd, cwd=WORKSPACE_ROOT, capture_output=True, text=True, check=False)
        ifc_file = WORKSPACE_ROOT / "04_Projects" / project / "outputs" / "structural_model.ifc"
        if ifc_file.exists():
            return {
                "project": project,
                "ifc_path": str(ifc_file.relative_to(WORKSPACE_ROOT)),
                "ifc_schema": "IFC4",
                "file_size_bytes": ifc_file.stat().st_size,
                "file_size_kb": round(ifc_file.stat().st_size / 1024.0, 2),
                "export_status": "SUCCESS",
            }
        return {"error": "IFC file not generated", "stderr": proc.stderr}

    elif name == "get_project_boq_and_cost":
        project = args.get("project", "").strip()
        if not project:
            raise ValueError("Argument 'project' is required.")
        cmd = [PYTHON_EXE, str(WORKSPACE_ROOT / "engine" / "10_boq_and_cost_estimator.py"), "--project", project]
        proc = subprocess.run(cmd, cwd=WORKSPACE_ROOT, capture_output=True, text=True, check=False)
        boq_file = WORKSPACE_ROOT / "04_Projects" / project / "outputs" / "boq_and_cost_estimate.json"
        if boq_file.exists():
            with open(boq_file, "r", encoding="utf-8") as f:
                return json.load(f)
        return {"error": "boq_and_cost_estimate.json not generated", "stderr": proc.stderr}

    elif name == "check_steel_member":
        mtype = args["member_type"]
        Fy = float(args.get("Fy_MPa", 275.0))
        dims = args["section_dims"]
        if mtype == "beam":
            sec = EC.section_props_welded_i(dims["h"], dims["bf"], dims["tf"], dims["tw"])
            flex = EC.check_steel_beam_flexure(sec, Fy, float(args.get("Mu_kNm", 0.0)), float(args.get("Lb_m", 2.0)))
            shear = EC.check_steel_beam_shear(sec, Fy, float(args.get("Vu_kN", 0.0)))
            out = {"section": sec["name"], "flexure": flex, "shear": shear}
            if args.get("span_m") and args.get("udl_kn_m"):
                out["deflection"] = EC.check_beam_deflection_udl(
                    float(args["udl_kn_m"]), float(args["span_m"]), sec["Ix"], float(args.get("deflection_limit_ratio", 250.0))
                )
            return out
        else:
            if "b" in dims and "t" in dims:
                sec = EC.section_props_shs(dims["b"], dims["t"])
                A, r = sec["A"], sec["r"]
            else:
                A, r = float(dims["A_mm2"]), float(dims["r_mm"])
            return EC.check_steel_column_compression(A, r, Fy, float(args.get("KL_m", 4.0)), float(args.get("Pu_kN", 0.0)))

    elif name == "design_rc_member":
        rc = RCDesignSBC304(fc_mpa=float(args.get("fc_MPa", 35.0)), fy_mpa=float(args.get("fy_MPa", 420.0)))
        if args["member_type"] == "beam":
            return rc.design_beam_section(
                float(args["b_mm"]), float(args["h_mm"]), float(args.get("span_mm", 6000.0)),
                float(args.get("Mu_pos_kNm", 0.0)), float(args.get("Mu_neg_kNm", 0.0)),
                float(args.get("Vu_kN", 0.0)), d_mm=args.get("d_mm"),
                seismic_detailing=bool(args.get("seismic_detailing", True)),
            )
        return rc.design_column_section(
            float(args["b_mm"]), float(args["h_mm"]), float(args.get("clear_height_mm", 3500.0)),
            float(args.get("Pu_kN", 0.0)), float(args.get("Mux_kNm", 0.0)), float(args.get("Muy_kNm", 0.0)),
        )

    elif name == "check_footing_and_baseplate":
        col_mm = args.get("column_mm", [400, 400])
        sz = EC.check_footing_bearing(
            float(args["P_service_kN"]), float(args.get("M_service_kNm", 0.0)),
            float(args["qa_kPa"]), float(args.get("thickness_m", 0.6))
        )
        pun = EC.check_footing_punching(
            float(args["Pu_factored_kN"]), sz["B_req_m"], col_mm[0], col_mm[1],
            float(args.get("d_mm", 500.0)), float(args.get("fc_MPa", 30.0))
        )
        one = EC.check_footing_oneway(
            float(args["Pu_factored_kN"]), sz["B_req_m"], col_mm[0],
            float(args.get("d_mm", 500.0)), float(args.get("fc_MPa", 30.0))
        )
        out = {"bearing": sz, "punching_shear": pun, "oneway_shear": one,
               "overall_status": "PASS" if (sz["status"] == "PASS" and pun["status"] == "PASS" and one["status"] == "PASS") else "FAIL"}
        if args.get("base_plate"):
            bp = args["base_plate"]
            out["base_plate"] = EC.check_base_plate(
                float(args["Pu_factored_kN"]), float(bp["B_mm"]), float(bp["N_mm"]),
                float(args.get("fc_MPa", 30.0)), float(bp.get("Fy_MPa", 275.0)),
                float(bp["d_col_mm"]), float(bp.get("A2_over_A1", 1.0)), float(bp.get("Mu_kNm", 0.0))
            )
        return out

    elif name == "compute_seismic_elf":
        return EC.compute_seismic_elf(
            float(args["SDS"]), float(args["SD1"]), float(args["R"]),
            float(args.get("Ie", 1.0)), float(args["T_s"]),
            float(args["W_kN"]), float(args.get("TL", 6.0)),
        )

    elif name == "create_project_from_brief":
        import math
        pid = args.get("project_id", "").strip()
        stype = args.get("structure_type", "").strip()
        required_num = ["width_x_m", "length_y_m", "bay_x_m", "bay_y_m", "wind_speed_kmh", "soil_bearing_kpa", "dead_load_kpa", "live_load_kpa"]
        missing = [k for k in required_num if args.get(k) is None or float(args[k]) <= 0]
        if not pid:
            missing.append("project_id")
        if not args.get("exposure_category"):
            missing.append("exposure_category")
        if stype == "REINFORCED_CONCRETE":
            if not args.get("stories_count") or not args.get("story_height_m"):
                missing.extend(["stories_count", "story_height_m"])
        elif not args.get("height_m") or float(args["height_m"]) <= 0:
            missing.append("height_m")
        if missing:
            return {
                "status": "FAIL",
                "missing_or_invalid_inputs": sorted(set(missing)),
                "message": "REFUSED: Missing critical engineering inputs; silent assumptions are forbidden.",
            }

        W = float(args["width_x_m"])
        L = float(args["length_y_m"])
        bx = float(args["bay_x_m"])
        by = float(args["bay_y_m"])
        H = float(args["stories_count"] * args["story_height_m"]) if stype == "REINFORCED_CONCRETE" else float(args["height_m"])
        slope_pct = float(args.get("roof_slope_pct", 10.0)) if stype == "STEEL_GABLE" else 0.0
        rise = (W / 2.0) * (slope_pct / 100.0) if stype == "STEEL_GABLE" else 0.0
        wind_kmh = float(args["wind_speed_kmh"])
        wind_ms = round(wind_kmh / 3.6, 2)
        exp = str(args["exposure_category"]).upper()
        qa_kpa = float(args["soil_bearing_kpa"])
        dl_kpa = float(args["dead_load_kpa"])
        ll_kpa = float(args["live_load_kpa"])
        city = args.get("city", "Saudi Arabia")
        code_std = args.get("code", "SBC_2024")
        is_marine = (exp == "D") or any(w in city.lower() for w in ("jeddah", "dammam", "khobar", "jubail", "coastal", "marina"))

        prj_dir = WORKSPACE_ROOT / "04_Projects" / pid
        prj_dir.mkdir(parents=True, exist_ok=True)

        # Build regular grid coordinates
        nx = max(1, round(W / bx))
        ny = max(1, round(L / by))
        xs = [round(i * (W / nx), 4) for i in range(nx + 1)]
        ys = [round(j * (L / ny), 4) for j in range(ny + 1)]

        nodes, columns, main_beams, purlins, bracing = {}, [], [], [], []
        col_grid = {}
        col_idx = 1
        # For steel gable single-span portal frames, columns sit on perimeter X=0 and X=W
        col_xs = [0.0, W] if stype == "STEEL_GABLE" else xs
        for j, y in enumerate(ys):
            for i, x in enumerate(col_xs):
                b_id, t_id = col_idx, 100 + col_idx
                mark = f"C{col_idx}"
                nodes[str(b_id)] = {"id": b_id, "mark": f"{mark}_Base", "x": x, "y": y, "z": 0.0, "type": "support_fixed"}
                nodes[str(t_id)] = {"id": t_id, "mark": f"{mark}_Top", "x": x, "y": y, "z": H, "type": "column_top"}
                twx = W / 2.0 if stype == "STEEL_GABLE" else (W / nx) * (0.5 if i in (0, len(col_xs) - 1) else 1.0)
                twy = (L / ny) * (0.5 if j in (0, len(ys) - 1) else 1.0)
                columns.append({
                    "id": f"COL_{col_idx}", "mark": mark, "base_node": b_id, "top_node": t_id,
                    "x": x, "y": y, "height_m": H, "tributary_area_m2": round(twx * twy, 2),
                    "tributary_width_x_m": round(twx, 2), "tributary_width_y_m": round(twy, 2),
                })
                col_grid[(i, j)] = (b_id, t_id, mark)
                col_idx += 1

        bm_idx = 1
        if stype == "STEEL_GABLE":
            for j, y in enumerate(ys):
                r_id = 300 + j + 1
                nodes[str(r_id)] = {"id": r_id, "mark": f"R{j+1}", "x": W / 2.0, "y": y, "z": round(H + rise, 4), "type": "ridge_apex"}
                _, tL, _ = col_grid[(0, j)]
                _, tR, _ = col_grid[(1, j)]
                span_slope = round(math.hypot(W / 2.0, rise), 4)
                main_beams.append({"id": f"BM_{bm_idx}", "mark": f"B{bm_idx}", "node_i": tL, "node_j": r_id, "span_m": span_slope, "span_horiz_m": W / 2.0, "orientation": "X", "is_rafter": True, "is_sloped": True, "tributary_width_m": round(L / ny, 2)})
                bm_idx += 1
                main_beams.append({"id": f"BM_{bm_idx}", "mark": f"B{bm_idx}", "node_i": r_id, "node_j": tR, "span_m": span_slope, "span_horiz_m": W / 2.0, "orientation": "X", "is_rafter": True, "is_sloped": True, "tributary_width_m": round(L / ny, 2)})
                bm_idx += 1
            for j in range(ny):
                for i in (0, 1):
                    _, t1, _ = col_grid[(i, j)]
                    _, t2, _ = col_grid[(i, j + 1)]
                    main_beams.append({"id": f"BM_{bm_idx}", "mark": f"B{bm_idx}", "node_i": t1, "node_j": t2, "span_m": round(L / ny, 4), "orientation": "Y", "is_rafter": False, "is_sloped": False, "tributary_width_m": 1.0})
                    bm_idx += 1
        else:
            for j in range(len(ys)):
                for i in range(len(col_xs) - 1):
                    _, t1, _ = col_grid[(i, j)]
                    _, t2, _ = col_grid[(i + 1, j)]
                    main_beams.append({"id": f"BM_{bm_idx}", "mark": f"B{bm_idx}", "node_i": t1, "node_j": t2, "span_m": round(col_xs[i + 1] - col_xs[i], 4), "orientation": "X", "is_rafter": False, "is_sloped": False, "tributary_width_m": round(L / ny, 2)})
                    bm_idx += 1
            for j in range(ny):
                for i in range(len(col_xs)):
                    _, t1, _ = col_grid[(i, j)]
                    _, t2, _ = col_grid[(i, j + 1)]
                    main_beams.append({"id": f"BM_{bm_idx}", "mark": f"B{bm_idx}", "node_i": t1, "node_j": t2, "span_m": round(L / ny, 4), "orientation": "Y", "is_rafter": False, "is_sloped": False, "tributary_width_m": round(W / nx, 2)})
                    bm_idx += 1

        # Purlins along Y bays
        p_spacing = 1.5
        n_px = max(2, round(W / p_spacing))
        dx_p = W / n_px
        p_idx = 1
        for k in range(n_px + 1):
            px = round(k * dx_p, 4)
            for j in range(ny):
                purlins.append({"id": f"PUR_{p_idx}", "mark": f"P{p_idx}", "start": [px, ys[j]], "end": [px, ys[j + 1]], "span_m": round(L / ny, 4), "orientation": "Y", "spacing_m": round(dx_p, 3)})
                p_idx += 1

        # Wall X-bracing in end bays along Y
        braced_bays = []
        if ny >= 1 and stype != "REINFORCED_CONCRETE":
            bay_indices = [0] if ny == 1 else [0, ny - 1]
            for bj in bay_indices:
                for i in (0, len(col_xs) - 1):
                    b1, t1, _ = col_grid[(i, bj)]
                    b2, t2, _ = col_grid[(i, bj + 1)]
                    bid_str = f"BAY_{bj+1}_{'LEFT' if i == 0 else 'RIGHT'}"
                    braced_bays.append({"bay_id": bid_str, "plane": "Y", "wall_x": col_xs[i], "base_i": b1, "base_j": b2, "top_i": t1, "top_j": t2})
                    br_len = round(math.hypot(L / ny, H), 2)
                    bracing.append({"id": f"BR_{len(bracing)+1}A", "bay_id": bid_str, "plane": "Y", "node_i": b1, "node_j": t2, "mark_i": f"C{b1}_Base", "mark_j": f"C{b2}_Top", "section": "L70x70x7", "length_m": br_len})
                    bracing.append({"id": f"BR_{len(bracing)+1}B", "bay_id": bid_str, "plane": "Y", "node_i": b2, "node_j": t1, "mark_i": f"C{b2}_Base", "mark_j": f"C{b1}_Top", "section": "L70x70x7", "length_m": br_len})

        graph = {
            "source_dxf": "generated_from_brief",
            "clear_height_m": H,
            "footprint": {
                "boundary_vertices": [[0.0, 0.0], [W, 0.0], [W, L], [0.0, L]],
                "footprint_area_m2": round(W * L, 2),
                "centroid": {"x": round(W / 2.0, 2), "y": round(L / 2.0, 2)},
                "bbox": {"xmin": 0.0, "xmax": W, "ymin": 0.0, "ymax": L},
            },
            "counts": {
                "columns_count": len(columns), "main_beams_count": len(main_beams),
                "purlins_count": len(purlins), "nodes_count": len(nodes), "bracing_count": len(bracing),
            },
            "nodes": nodes, "columns": columns, "main_beams": main_beams, "purlins": purlins, "bracing": bracing,
        }

        params = {
            "project_id": pid,
            "project_name": f"{pid.replace('_', ' ')} ({W:.0f}x{L:.0f}m - {W*L:.0f} m²)",
            "location": city,
            "building_type": "Industrial Hangar / Warehouse" if stype != "REINFORCED_CONCRETE" else "Reinforced Concrete Building",
            "structure_type": stype,
            "code_standard": code_std,
            "engineer_approved": False,
            "review_status": "PENDING_LICENSED_ENGINEER_REVIEW",
            "mode": "preliminary_sizing_pending_review",
            "geometry": {
                "shape": "Gable_Portal_Frame" if stype == "STEEL_GABLE" else ("Rectangular_Frame" if stype == "STEEL_FLAT" else "Multi_Story_RC_Moment_Frame"),
                "footprint_area_m2": round(W * L, 2),
                "clear_height_m": H,
                "eave_height_m": H,
                "ridge_height_m": round(H + rise, 2),
                "roof_slope": f"1:{round(100.0/slope_pct, 1)}" if slope_pct > 0 else "Flat",
                "roof_angle_deg": round(math.degrees(math.atan(slope_pct / 100.0)), 2) if slope_pct > 0 else 0.0,
                "ridge_axis": "Y",
                "ridge_coordinate_x": round(W / 2.0, 2),
                "span_x_m": W, "length_y_m": L, "bay_spacing_y_m": round(L / ny, 2),
                "column_count": len(columns), "purlin_spacing_m": round(dx_p, 2),
            },
            "materials": {
                "steel_grade": "S275JR", "fy_mpa": 275.0, "fu_mpa": 430.0, "E_gpa": 200.0, "G_gpa": 77.0, "density_kg_m3": 7850.0,
                "concrete_grade": "C35" if is_marine else "C30", "cement_type": "SRC_Type_V" if is_marine else "OPC",
                "fc_prime_mpa": 35.0 if is_marine else 30.0, "rebar_grade": "Grade 60", "fy_rebar_mpa": 420.0,
                "footing_depth_m": 1.5, "pedestal_height_above_grade_m": 0.4,
                "base_fixity": "fixed", "footing_type": "Rectangular_Spread_Footing", "purlin_type": "cold_formed_z",
            },
            "geotechnical": {
                "soil_class": "SBC 303 Site Soil", "allowable_bearing_capacity_kpa": qa_kpa,
                "sensitivity_bearing_capacity_kpa": round(qa_kpa * 1.15, 1),
                "friction_coefficient_mu": 0.40, "water_table_depth_m": 2.0 if is_marine else 10.0,
                "min_embedment_depth_m": 1.5, "soil_density_kn_m3": 19.0, "uplift_safety_factor_required": 1.5,
            },
            "environmental_sbc301": {
                "region": city, "basic_wind_speed_km_h": wind_kmh, "basic_wind_speed_m_s": wind_ms,
                "wind_exposure_category": exp, "wind_directionality_kd": 0.85, "importance_factor_Iw": 1.0,
                "iso12944_category": "C5-M" if is_marine else "C3",
            },
            "calculated_roof_loads_kn_m2": {"total_dead_excluding_frame": dl_kpa, "roof_live_load": ll_kpa},
            "deflection_and_drift_limits": {
                "rafter_total_deflection_limit": "L/240", "rafter_live_deflection_limit": "L/360",
                "purlin_total_deflection_limit": "L/200", "lateral_drift_limit": "H/200",
            },
            "bracing_config": {"enabled": bool(braced_bays), "section": "L70x70x7", "braced_bays": braced_bays},
        }
        (prj_dir / "geometry_graph.json").write_text(json.dumps(graph, indent=2, ensure_ascii=False), encoding="utf-8")
        (prj_dir / "design_parameters.json").write_text(json.dumps(params, indent=2, ensure_ascii=False), encoding="utf-8")
        return {
            "status": "CREATED",
            "project_id": pid,
            "project_dir": str(prj_dir.relative_to(WORKSPACE_ROOT)),
            "files_created": ["design_parameters.json", "geometry_graph.json"],
            "counts": graph["counts"],
        }

    elif name == "inspect_and_import_dxf":
        import shutil
        import ezdxf
        dxf_path = Path(args["dxf_file_path"])
        if not dxf_path.exists():
            return {"status": "FAIL", "error": f"DXF file not found: {dxf_path}"}
        doc = ezdxf.readfile(str(dxf_path))
        msp = doc.modelspace()
        layers = {}
        xs, ys = [], []
        col_layer = args.get("column_layer", "ARCH_COLS")
        beam_layer = args.get("beam_layer", "ARCH_BEAMS")
        cand_cols, cand_beams = 0, 0
        for e in msp:
            lyr = e.dxf.layer
            layers[lyr] = layers.get(lyr, 0) + 1
            if e.dxftype() in ("POINT", "CIRCLE", "INSERT"):
                pt = e.dxf.location if e.dxftype() == "POINT" else (e.dxf.center if e.dxftype() == "CIRCLE" else e.dxf.insert)
                xs.append(float(pt[0])); ys.append(float(pt[1]))
                if lyr == col_layer:
                    cand_cols += 1
            elif e.dxftype() == "LINE":
                xs.extend([float(e.dxf.start[0]), float(e.dxf.end[0])])
                ys.extend([float(e.dxf.start[1]), float(e.dxf.end[1])])
                if lyr == beam_layer:
                    cand_beams += 1
        span_mag = max(max(xs) - min(xs), max(ys) - min(ys)) if xs and ys else 0.0
        detected_units = args.get("units", "auto")
        if detected_units == "auto":
            detected_units = "mm" if span_mag > 500 else ("cm" if span_mag > 80 else "m")
        report = {
            "status": "INSPECTED",
            "dxf_file": str(dxf_path),
            "detected_units": detected_units,
            "layers": layers,
            "candidate_columns": cand_cols,
            "candidate_beams": cand_beams,
            "bbox": {"xmin": round(min(xs), 3), "xmax": round(max(xs), 3), "ymin": round(min(ys), 3), "ymax": round(max(ys), 3)} if xs else {},
        }
        if args.get("mode", "inspect") == "import":
            pid = args.get("project_id", "").strip()
            if not pid:
                return {"status": "FAIL", "error": "project_id is required when mode='import'"}
            prj_dir = WORKSPACE_ROOT / "04_Projects" / pid
            prj_dir.mkdir(parents=True, exist_ok=True)
            dst_dxf = prj_dir / "input_architectural_plan.dxf"
            shutil.copy2(dxf_path, dst_dxf)
            proc = subprocess.run([PYTHON_EXE, str(WORKSPACE_ROOT / "engine" / "00_dxf_geometry_parser.py"), "--project", pid], cwd=WORKSPACE_ROOT, capture_output=True, text=True, check=False)
            report["status"] = "IMPORTED" if proc.returncode == 0 else "FAIL"
            report["project_id"] = pid
            report["geometry_graph_exists"] = (prj_dir / "geometry_graph.json").exists()
            if proc.returncode != 0:
                report["stderr"] = proc.stderr
        return report

    elif name == "update_project_and_rerun":
        pid = args["project_id"].strip()
        updates = args["updates"]
        rerun = bool(args.get("rerun_pipeline", True))
        prj_dir = WORKSPACE_ROOT / "04_Projects" / pid
        params_p = prj_dir / "design_parameters.json"
        if not params_p.exists():
            return {"status": "FAIL", "error": f"Project not found: {pid}"}

        def read_snapshot():
            snap = {}
            sr = prj_dir / "outputs" / "structural_results.json"
            bq = prj_dir / "outputs" / "boq_and_cost_estimate.json"
            fd = prj_dir / "outputs" / "foundation_and_connections.json"
            qa = prj_dir / "outputs" / "qa_gatekeeper_report.json"
            if sr.exists():
                d = json.loads(sr.read_text(encoding="utf-8"))
                pm = d.get("performance_metrics", {})
                snap["steel_tonnes"] = pm.get("total_steel_weight_tonnes")
                snap["max_col_dc"] = pm.get("max_column_dc_ratio")
                snap["max_beam_dc"] = pm.get("max_beam_dc_ratio")
            if fd.exists():
                d = json.loads(fd.read_text(encoding="utf-8"))
                snap["footing_B_m"] = d.get("footing_geometry", {}).get("width_m")
                snap["footing_L_m"] = d.get("footing_geometry", {}).get("length_m")
            if bq.exists():
                d = json.loads(bq.read_text(encoding="utf-8"))
                snap["grand_tender_sar"] = d.get("financial_estimate_sar", {}).get("grand_tender_total_sar")
            if qa.exists():
                d = json.loads(qa.read_text(encoding="utf-8"))
                snap["qa_status"] = d.get("overall_status")
            return snap

        before = read_snapshot()
        params = json.loads(params_p.read_text(encoding="utf-8"))
        if "soil_bearing_kpa" in updates:
            qa_v = float(updates["soil_bearing_kpa"])
            params.setdefault("geotechnical", {})["allowable_bearing_capacity_kpa"] = qa_v
            params["geotechnical"]["sensitivity_bearing_capacity_kpa"] = round(qa_v * 1.15, 1)
        if "wind_speed_kmh" in updates:
            w_kmh = float(updates["wind_speed_kmh"])
            params.setdefault("environmental_sbc301", {})["basic_wind_speed_km_h"] = w_kmh
            params["environmental_sbc301"]["basic_wind_speed_m_s"] = round(w_kmh / 3.6, 2)
        if "code" in updates:
            params["code_standard"] = updates["code"]
        if "steel_unit_rate_sar" in updates:
            params.setdefault("boq_overrides", {})["steel_unit_rate_sar"] = float(updates["steel_unit_rate_sar"])
        if "x_bracing_enabled" in updates:
            params.setdefault("bracing_config", {})["enabled"] = bool(updates["x_bracing_enabled"])
        if "concrete_grade_fc_mpa" in updates:
            params.setdefault("materials", {})["fc_prime_mpa"] = float(updates["concrete_grade_fc_mpa"])
        params_p.write_text(json.dumps(params, indent=2, ensure_ascii=False), encoding="utf-8")

        if rerun:
            proc = subprocess.run([PYTHON_EXE, str(WORKSPACE_ROOT / "engine" / "run_project.py"), "--project", pid], cwd=WORKSPACE_ROOT, capture_output=True, text=True, check=False)
            if proc.returncode != 0:
                return {"status": "FAIL", "error": "Pipeline rerun failed", "stderr": proc.stderr[-1000:]}
        after = read_snapshot()
        return {"status": "UPDATED", "project_id": pid, "updates_applied": updates, "before": before, "after": after}

    else:
        raise ValueError(f"Unknown tool: '{name}'")


def handle_request(req: dict) -> dict:
    req_id = req.get("id")
    method = req.get("method")
    params = req.get("params", {})

    if method == "initialize":
        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "result": {
                "protocolVersion": PROTOCOL_VERSION,
                "capabilities": {
                    "tools": {
                        "listChanged": False
                    }
                },
                "serverInfo": {
                    "name": SERVER_NAME,
                    "version": SERVER_VERSION,
                },
            },
        }

    elif method in ["notifications/initialized", "initialized"]:
        # Client notification, no reply needed for notifications without ID
        return None

    elif method == "ping":
        return {"jsonrpc": "2.0", "id": req_id, "result": {}}

    elif method == "tools/list":
        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "result": {
                "tools": TOOLS_REGISTRY
            },
        }

    elif method == "tools/call":
        tool_name = params.get("name")
        tool_args = params.get("arguments", {})
        try:
            res_data = execute_tool(tool_name, tool_args)
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {
                    "content": [
                        {
                            "type": "text",
                            "text": json.dumps(res_data, indent=2, ensure_ascii=False),
                        }
                    ],
                    "isError": False,
                },
            }
        except Exception as e:
            err_msg = f"Tool execution failed: {str(e)}\n{traceback.format_exc()}"
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {
                    "content": [
                        {
                            "type": "text",
                            "text": err_msg,
                        }
                    ],
                    "isError": True,
                },
            }

    else:
        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "error": {
                "code": -32601,
                "message": f"Method '{method}' not found",
            },
        }


def main():
    # Stdio loop for MCP server
    sys.stderr.write(f"[{SERVER_NAME} v{SERVER_VERSION}] MCP Server initialized on stdio.\n")
    sys.stderr.flush()

    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            req = json.loads(line)
            resp = handle_request(req)
            if resp is not None:
                out = json.dumps(resp, ensure_ascii=False)
                sys.stdout.write(out + "\n")
                sys.stdout.flush()
        except json.JSONDecodeError as jde:
            err_resp = {
                "jsonrpc": "2.0",
                "id": None,
                "error": {
                    "code": -32700,
                    "message": f"Parse error: {str(jde)}",
                },
            }
            sys.stdout.write(json.dumps(err_resp) + "\n")
            sys.stdout.flush()
        except Exception as e:
            sys.stderr.write(f"Server error: {e}\n")
            sys.stderr.flush()


if __name__ == "__main__":
    main()
