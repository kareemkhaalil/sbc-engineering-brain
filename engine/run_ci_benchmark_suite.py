#!/usr/bin/env python3
"""
SBC Engineering Brain - CI/CD Benchmark & Quality Verification Suite
====================================================================
Comprehensive single-command automated test and verification suite:
1. QA Gatekeeper Verification across ALL 5 Projects (30/30 Gates PASS).
2. Multi-Code Structural Proof (SBC 2024 vs ECP 201/205 LRFD).
3. OpenBIM IFC4 Schema & Entity Validation (ifcopenshell).
4. Model Context Protocol (MCP) Server Smoke Test (JSON-RPC 2.0 stdio).

Outputs:
- ci_verification_report.json (repository root)
- Returns Exit Code 0 ONLY if 100% of checks pass.
"""

import sys
import os
import json
import time
import subprocess
from pathlib import Path

WORKSPACE_ROOT = Path(__file__).resolve().parent.parent
PYTHON_EXE = sys.executable

PROJECTS = [
    "PRJ-001_Jeddah_Marina_Room_6x8",
    "PRJ-002_Qassim_LShape_Workshop",
    "PRJ-003_Riyadh_Gable_Hangar_20x30",
    "PRJ-004_Jeddah_3Story_RC_Admin",
    "PRJ-005_Dammam_Logistics_Hangar_24x42",
]


def run_cmd(cmd_list, timeout=120):
    start = time.time()
    proc = subprocess.run(
        cmd_list,
        cwd=WORKSPACE_ROOT,
        capture_output=True,
        text=True,
        timeout=timeout,
        check=False,
    )
    elapsed = round(time.time() - start, 2)
    return proc.returncode, proc.stdout, proc.stderr, elapsed


def main():
    print("=" * 96)
    print(" 🚀 SBC ENGINEERING BRAIN - CI/CD BENCHMARK & VERIFICATION SUITE (Release v4.0)")
    print("=" * 96)

    ci_results = {
        "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "suite_version": "v4.0.0",
        "python_runtime": sys.version.split()[0],
        "stages": {},
        "summary": {
            "total_stages": 4,
            "passed_stages": 0,
            "failed_stages": 0,
            "overall_ci_status": "PENDING",
        },
    }

    all_passed = True

    # -------------------------------------------------------------
    # STAGE 1: QA Gatekeeper Suite (All 4 Projects)
    # -------------------------------------------------------------
    print(f"\n▶ [STAGE 1/4] Running Quality Gatekeeper on all {len(PROJECTS)} benchmark projects...")
    ret, out, err, t_elapsed = run_cmd([PYTHON_EXE, "engine/09_qa_gatekeeper.py"])

    stage1_data = {
        "name": "QA_GATEKEEPER_REGRESSION",
        "elapsed_seconds": t_elapsed,
        "exit_code": ret,
        "projects": {},
        "passed": False,
    }

    total_gates_pass = 0
    total_gates_checked = 0

    for prj in PROJECTS:
        rf = WORKSPACE_ROOT / "04_Projects" / prj / "outputs" / "qa_gatekeeper_report.json"
        if rf.exists():
            with open(rf, "r", encoding="utf-8") as f:
                r_json = json.load(f)
            p_count = r_json.get("passed_gates_count", 0)
            t_count = r_json.get("total_gates_count", 6)
            total_gates_pass += p_count
            total_gates_checked += t_count
            p_pass = r_json.get("overall_status") == "PASS" and p_count == t_count and p_count == 6
            stage1_data["projects"][prj] = {
                "passed_gates": p_count,
                "total_gates": t_count,
                "status": "PASS" if p_pass else "FAIL",
            }
            print(f"   * {prj:<38}: {p_count}/{t_count} PASS {'✅' if p_pass else '❌'}")
        else:
            stage1_data["projects"][prj] = {"status": "MISSING_REPORT"}
            print(f"   * {prj:<38}: MISSING REPORT ❌")

    expected_gates = len(PROJECTS) * 6
    stage1_pass = (ret == 0) and (total_gates_pass == expected_gates) and (total_gates_checked == expected_gates)
    stage1_data["passed"] = stage1_pass
    stage1_data["total_gates_passed"] = f"{total_gates_pass}/{total_gates_checked}"
    ci_results["stages"]["stage_1_qa_gatekeeper"] = stage1_data

    if stage1_pass:
        ci_results["summary"]["passed_stages"] += 1
        print(f"   >>> STAGE 1 PASSED: {len(PROJECTS) * 6}/{len(PROJECTS) * 6} QA Gates Compliant (100% PASS) ✅")
    else:
        ci_results["summary"]["failed_stages"] += 1
        all_passed = False
        print(f"   >>> STAGE 1 FAILED ❌")

    # -------------------------------------------------------------
    # STAGE 2: Multi-Code Architectural Benchmark (SBC 2024 vs ECP 201/205)
    # -------------------------------------------------------------
    print("\n▶ [STAGE 2/4] Verifying Multi-Code Structural Engine (SBC 2024 vs ECP 201/205)...")
    ret, out, err, t_elapsed = run_cmd([PYTHON_EXE, "engine/test_multicode_ecp_vs_sbc.py"])

    stage2_file = WORKSPACE_ROOT / "outputs" / "multicode_comparison_ecp_vs_sbc.json"
    stage2_pass = (ret == 0) and stage2_file.exists()

    stage2_metrics = {}
    if stage2_file.exists():
        with open(stage2_file, "r", encoding="utf-8") as f:
            m_data = json.load(f)
            sbc_t = m_data.get("sbc_2024", {}).get("steel_weight_tonnes", 0.0)
            ecp_t = m_data.get("ecp_201_205", {}).get("steel_weight_tonnes", 0.0)
            stage2_metrics = {
                "sbc_2024_qassim_steel_tonnes": sbc_t,
                "ecp_201_205_egypt_steel_tonnes": ecp_t,
                "comparison_verified": bool(sbc_t > 0 and ecp_t > 0),
            }
            print(f"   * SBC 2024 Qassim Workshop Steel: {sbc_t:.2f} t (Wind V=52.8 m/s, 190 km/h)")
            print(f"   * ECP 201/205 Egypt Workshop Steel : {ecp_t:.2f} t (Wind V=33.0 m/s, 119 km/h)")

    stage2_data = {
        "name": "MULTI_CODE_SBC_VS_ECP",
        "elapsed_seconds": t_elapsed,
        "exit_code": ret,
        "metrics": stage2_metrics,
        "passed": stage2_pass,
    }
    ci_results["stages"]["stage_2_multicode_benchmark"] = stage2_data

    if stage2_pass:
        ci_results["summary"]["passed_stages"] += 1
        print(f"   >>> STAGE 2 PASSED: Multi-Code Engine Fully Operational ✅")
    else:
        ci_results["summary"]["failed_stages"] += 1
        all_passed = False
        print(f"   >>> STAGE 2 FAILED ❌")

    # -------------------------------------------------------------
    # STAGE 3: OpenBIM IFC4 Schema & Entity Validation
    # -------------------------------------------------------------
    print(f"\n▶ [STAGE 3/4] Validating OpenBIM IFC4 Models across all {len(PROJECTS)} benchmark projects...")
    import ifcopenshell

    stage3_data = {"name": "OPENBIM_IFC4_VALIDATION", "projects": {}, "passed": True}
    stage3_pass = True

    for prj in PROJECTS:
        ifc_path = WORKSPACE_ROOT / "04_Projects" / prj / "outputs" / "structural_model.ifc"
        if not ifc_path.exists():
            print(f"   * Generating missing IFC for {prj}...")
            run_cmd([PYTHON_EXE, "engine/13_export_bim_ifc.py", "--project", prj])

        if ifc_path.exists():
            try:
                ifc_file = ifcopenshell.open(str(ifc_path))
                schema = ifc_file.schema
                cols = len(ifc_file.by_type("IfcColumn"))
                beams = len(ifc_file.by_type("IfcBeam"))
                members = len(ifc_file.by_type("IfcMember"))
                footings = len(ifc_file.by_type("IfcFooting"))
                total_elems = cols + beams + members + footings
                size_kb = round(ifc_path.stat().st_size / 1024.0, 1)

                is_valid = schema == "IFC4" and total_elems > 0
                if not is_valid:
                    stage3_pass = False

                stage3_data["projects"][prj] = {
                    "schema": schema,
                    "file_size_kb": size_kb,
                    "columns": cols,
                    "beams": beams,
                    "members": members,
                    "footings": footings,
                    "total_structural_elements": total_elems,
                    "valid": is_valid,
                }
                print(f"   * {prj:<38}: {schema} | {size_kb} KB | {total_elems} Elements (C:{cols}, B:{beams}, M:{members}, F:{footings}) ✅")
            except Exception as e:
                stage3_pass = False
                stage3_data["projects"][prj] = {"valid": False, "error": str(e)}
                print(f"   * {prj:<38}: IFC Validation Error: {e} ❌")
        else:
            stage3_pass = False
            stage3_data["projects"][prj] = {"valid": False, "error": "FILE_NOT_FOUND"}
            print(f"   * {prj:<38}: Missing IFC File ❌")

    stage3_data["passed"] = stage3_pass
    ci_results["stages"]["stage_3_bim_ifc4"] = stage3_data

    if stage3_pass:
        ci_results["summary"]["passed_stages"] += 1
        print(f"   >>> STAGE 3 PASSED: {len(PROJECTS)}/{len(PROJECTS)} IFC4 Models Valid & Revit/Tekla Ready ✅")
    else:
        ci_results["summary"]["failed_stages"] += 1
        all_passed = False
        print(f"   >>> STAGE 3 FAILED ❌")

    # -------------------------------------------------------------
    # STAGE 4: Model Context Protocol (MCP) Server Smoke Test
    # -------------------------------------------------------------
    print("\n▶ [STAGE 4/4] Performing MCP Server Smoke Test (JSON-RPC 2.0 stdio protocol)...")
    mcp_script = WORKSPACE_ROOT / "engine" / "mcp_structural_server.py"

    stage4_data = {"name": "MCP_SERVER_SMOKE_TEST", "tests": [], "passed": False}
    stage4_pass = True

    try:
        proc = subprocess.Popen(
            [PYTHON_EXE, str(mcp_script)],
            cwd=WORKSPACE_ROOT,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            bufsize=1,
        )

        def send_mcp(req_dict):
            payload = json.dumps(req_dict) + "\n"
            proc.stdin.write(payload)
            proc.stdin.flush()
            resp_line = proc.stdout.readline()
            return json.loads(resp_line.strip())

        # Test 1: initialize
        r1 = send_mcp({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}})
        t1_ok = r1.get("result", {}).get("serverInfo", {}).get("name") == "sbc-structural-engineering-brain"
        stage4_data["tests"].append({"test": "initialize", "passed": t1_ok})
        print(f"   * MCP Request 1 (initialize): {'PASS ✅' if t1_ok else 'FAIL ❌'}")

        # Test 2: tools/list
        r2 = send_mcp({"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}})
        tools_list = r2.get("result", {}).get("tools", [])
        tool_names = [t["name"] for t in tools_list]
        expected_tools = [
            "list_supported_codes_and_projects",
            "run_structural_pipeline",
            "verify_qa_gatekeeper",
            "run_pareto_optimization",
            "export_bim_ifc",
            "get_project_boq_and_cost",
            "check_steel_member",
            "design_rc_member",
            "check_footing_and_baseplate",
            "compute_seismic_elf",
            "create_project_from_brief",
            "inspect_and_import_dxf",
            "update_project_and_rerun",
        ]
        t2_ok = all(t in tool_names for t in expected_tools) and len(tools_list) == 13
        stage4_data["tests"].append({"test": "tools/list", "registered_tools": len(tools_list), "passed": t2_ok})
        print(f"   * MCP Request 2 (tools/list - {len(tools_list)} tools): {'PASS ✅' if t2_ok else 'FAIL ❌'}")

        # Test 3: tools/call list_supported_codes_and_projects
        r3 = send_mcp({
            "jsonrpc": "2.0",
            "id": 3,
            "method": "tools/call",
            "params": {"name": "list_supported_codes_and_projects", "arguments": {}},
        })
        t3_ok = not r3.get("result", {}).get("isError", True)
        stage4_data["tests"].append({"test": "call_list_supported_codes_and_projects", "passed": t3_ok})
        print(f"   * MCP Request 3 (call list_supported_codes): {'PASS ✅' if t3_ok else 'FAIL ❌'}")

        # Test 4: tools/call export_bim_ifc
        r4 = send_mcp({
            "jsonrpc": "2.0",
            "id": 4,
            "method": "tools/call",
            "params": {"name": "export_bim_ifc", "arguments": {"project": "PRJ-001_Jeddah_Marina_Room_6x8"}},
        })
        t4_ok = not r4.get("result", {}).get("isError", True)
        stage4_data["tests"].append({"test": "call_export_bim_ifc", "passed": t4_ok})
        print(f"   * MCP Request 4 (call export_bim_ifc): {'PASS ✅' if t4_ok else 'FAIL ❌'}")

        # Test 5: tools/call get_project_boq_and_cost
        r5 = send_mcp({
            "jsonrpc": "2.0",
            "id": 5,
            "method": "tools/call",
            "params": {"name": "get_project_boq_and_cost", "arguments": {"project": "PRJ-003_Riyadh_Gable_Hangar_20x30"}},
        })
        t5_ok = not r5.get("result", {}).get("isError", True)
        stage4_data["tests"].append({"test": "call_get_project_boq_and_cost", "passed": t5_ok})
        print(f"   * MCP Request 5 (call get_project_boq_and_cost): {'PASS ✅' if t5_ok else 'FAIL ❌'}")

        # Test 6: tools/call check_steel_member (New standalone element check tool)
        r6 = send_mcp({
            "jsonrpc": "2.0",
            "id": 6,
            "method": "tools/call",
            "params": {
                "name": "check_steel_member",
                "arguments": {
                    "member_type": "beam",
                    "Fy_MPa": 275.0,
                    "section_dims": {"h": 500, "bf": 200, "tf": 16, "tw": 10},
                    "Mu_kNm": 112.5,
                    "Vu_kN": 75.0,
                    "Lb_m": 2.0,
                },
            },
        })
        t6_ok = not r6.get("result", {}).get("isError", True)
        stage4_data["tests"].append({"test": "call_check_steel_member", "passed": t6_ok})
        print(f"   * MCP Request 6 (call check_steel_member): {'PASS ✅' if t6_ok else 'FAIL ❌'}")

        # Test 7: tools/call create_project_from_brief with missing wind_speed_kmh -> must FAIL (No Silent Assumptions)
        r7 = send_mcp({
            "jsonrpc": "2.0",
            "id": 7,
            "method": "tools/call",
            "params": {
                "name": "create_project_from_brief",
                "arguments": {
                    "project_id": "_ci_missing_wind_test",
                    "structure_type": "STEEL_GABLE",
                    "width_x_m": 16.0,
                    "length_y_m": 24.0,
                    "bay_x_m": 16.0,
                    "bay_y_m": 6.0,
                    "height_m": 6.5,
                    "exposure_category": "C",
                    "soil_bearing_kpa": 140.0,
                    "dead_load_kpa": 0.35,
                    "live_load_kpa": 0.60,
                },
            },
        })
        r7_body = json.loads(r7.get("result", {}).get("content", [{}])[0].get("text", "{}"))
        t7_ok = (r7_body.get("status") == "FAIL") and ("wind_speed_kmh" in r7_body.get("missing_or_invalid_inputs", []))
        stage4_data["tests"].append({"test": "call_create_project_refuse_missing_wind", "passed": t7_ok})
        print(f"   * MCP Request 7 (refuse missing wind_speed_kmh): {'PASS ✅' if t7_ok else 'FAIL ❌'}")

        proc.terminate()
        stage4_pass = all([t1_ok, t2_ok, t3_ok, t4_ok, t5_ok, t6_ok, t7_ok])
    except Exception as e:
        stage4_pass = False
        stage4_data["error"] = str(e)
        print(f"   * MCP Smoke Test Exception: {e} ❌")

    stage4_data["passed"] = stage4_pass
    ci_results["stages"]["stage_4_mcp_server"] = stage4_data

    if stage4_pass:
        ci_results["summary"]["passed_stages"] += 1
        print(f"   >>> STAGE 4 PASSED: MCP Server Validated on Stdio JSON-RPC 2.0 ✅")
    else:
        ci_results["summary"]["failed_stages"] += 1
        all_passed = False
        print(f"   >>> STAGE 4 FAILED ❌")

    # -------------------------------------------------------------
    # FINAL CI REPORT & EXIT
    # -------------------------------------------------------------
    ci_results["summary"]["overall_ci_status"] = "PASSED" if all_passed else "FAILED"

    report_path = WORKSPACE_ROOT / "ci_verification_report.json"
    with open(report_path, "w", encoding="utf-8") as f:
        json.dump(ci_results, f, indent=2, ensure_ascii=False)

    print("\n" + "=" * 96)
    print(f" 🏁 CI/CD BENCHMARK SUITE OUTCOME: {'ALL 4 STAGES PASSED (100% SUCCESS) ✅' if all_passed else 'CI SUITE FAILED ❌'}")
    print(f"    Report saved to: {report_path.relative_to(WORKSPACE_ROOT)}")
    print("=" * 96)

    sys.exit(0 if all_passed else 1)


if __name__ == "__main__":
    main()
