"""Phase 3 verification tests: AtomicStructuralMCPServer (JSON-RPC 2.0) & Evaluation/Ablation Harness."""

from __future__ import annotations

import json
from pathlib import Path

from benchmark.eval_harness import (
    audit_zero_leakage,
    export_research_tables,
    load_combined_benchmark,
    run_ablation_suite,
    run_b2_case_with_retries,
    run_b3_atomic_kernel,
    run_b3_live_case,
    run_four_tier_comparison,
    stratified_sample,
)
from kernel.mcp_server import AtomicStructuralMCPServer


def _rpc(server: AtomicStructuralMCPServer, req_id: int, method: str, params: dict | None = None) -> dict:
    resp = server.handle_jsonrpc({"jsonrpc": "2.0", "id": req_id, "method": method, "params": params or {}})
    assert "error" not in resp, f"JSON-RPC error for {method}: {resp.get('error')}"
    return resp["result"]


def _tool(server: AtomicStructuralMCPServer, req_id: int, name: str, arguments: dict) -> dict:
    res = _rpc(server, req_id, "tools/call", {"name": name, "arguments": arguments})
    return res["structuredContent"]


def test_atomic_mcp_server_end_to_end_jsonrpc_workflow(tmp_path: Path):
    """Full JSON-RPC 2.0 workflow: create -> build -> validate -> solve -> code check -> export -> rollback."""
    server = AtomicStructuralMCPServer(storage_dir=tmp_path / "store")

    init = _rpc(server, 1, "initialize")
    assert init["serverInfo"]["name"] == "atomic-structural-mcp"
    tools = _rpc(server, 2, "tools/list")["tools"]
    tool_names = {t["name"] for t in tools}
    assert {
        "create_model",
        "add_materials_and_sections",
        "add_nodes",
        "add_members",
        "add_shells",
        "add_supports",
        "assign_loads_and_combos",
        "rollback_model",
        "get_model_summary",
        "validate_model",
        "solve_model",
        "check_code_compliance",
        "export_csi_artifacts",
    }.issubset(tool_names)

    # 1. Create model (v1) with valid Jeddah site context
    s1 = _tool(
        server,
        3,
        "create_model",
        {
            "model_id": "MCP-PORTAL-01",
            "name": "MCP Portal Frame",
            "code_standard": "SBC_2018",
            "site_context": {
                "location": "Jeddah",
                "wind_speed_kmh": 155.0,
                "exposure_category": "C",
                "soil_bearing_kpa": 180.0,
            },
        },
    )
    assert s1["version"] == 1

    # 2. Add materials & steel sections (v2)
    s2 = _tool(
        server,
        4,
        "add_materials_and_sections",
        {
            "model_id": "MCP-PORTAL-01",
            "materials": {
                "S275": {"id": "S275", "kind": "STEEL", "E_MPa": 210000.0, "nu": 0.3, "density_kg_m3": 7850.0, "Fy_MPa": 275.0, "Fu_MPa": 430.0}
            },
            "sections": {
                "IPE300": {
                    "id": "IPE300", "kind": "STEEL_CATALOG", "shape_type": "I_WIDE_FLANGE", "profile_name": "IPE300",
                    "depth_mm": 300.0, "width_mm": 150.0, "tf_mm": 10.7, "tw_mm": 7.1,
                    "A_mm2": 5381.0, "Ix_mm4": 8.356e7, "Iy_mm4": 6.038e6, "J_mm4": 2.01e5,
                    "Zx_mm3": 6.284e5, "Zy_mm3": 1.252e5, "Sx_mm3": 5.571e5, "Sy_mm3": 8.05e4,
                    "rx_mm": 124.6, "ry_mm": 33.5, "weight_kg_m": 42.2,
                }
            },
        },
    )
    assert s2["version"] == 2

    # 3. Add nodes (v3)
    s3 = _tool(
        server,
        5,
        "add_nodes",
        {
            "model_id": "MCP-PORTAL-01",
            "nodes": [
                {"id": "N1", "x": 0.0, "y": 0.0, "z": 0.0},
                {"id": "N2", "x": 6.0, "y": 0.0, "z": 0.0},
                {"id": "N3", "x": 0.0, "y": 0.0, "z": 4.0},
                {"id": "N4", "x": 6.0, "y": 0.0, "z": 4.0},
            ],
        },
    )
    assert s3["version"] == 3 and s3["counts"]["nodes"] == 4

    # 4. Add members (v4)
    s4 = _tool(
        server,
        6,
        "add_members",
        {
            "model_id": "MCP-PORTAL-01",
            "members": [
                {"id": "C1", "i_node": "N1", "j_node": "N3", "section_id": "IPE300", "material_id": "S275", "role": "COLUMN"},
                {"id": "C2", "i_node": "N2", "j_node": "N4", "section_id": "IPE300", "material_id": "S275", "role": "COLUMN"},
                {"id": "B1", "i_node": "N3", "j_node": "N4", "section_id": "IPE300", "material_id": "S275", "role": "BEAM"},
            ],
        },
    )
    assert s4["version"] == 4 and s4["counts"]["members"] == 3

    # 5. Add supports (v5)
    s5 = _tool(
        server,
        7,
        "add_supports",
        {
            "model_id": "MCP-PORTAL-01",
            "supports": [
                {"node_id": "N1", "dx": True, "dy": True, "dz": True, "rx": True, "ry": True, "rz": True},
                {"node_id": "N2", "dx": True, "dy": True, "dz": True, "rx": True, "ry": True, "rz": True},
            ],
        },
    )
    assert s5["version"] == 5

    # 6. Assign loads & combos (v6)
    s6 = _tool(
        server,
        8,
        "assign_loads_and_combos",
        {
            "model_id": "MCP-PORTAL-01",
            "load_cases": {
                "DEAD": {"name": "DEAD", "category": "DEAD", "self_weight_multiplier": 1.0},
                "WIND": {"name": "WIND", "category": "WIND", "self_weight_multiplier": 0.0},
            },
            "loads": [
                {"kind": "member_dist", "case": "DEAD", "member_id": "B1", "direction": "FZ", "w1_kN_m": -12.0, "w2_kN_m": -12.0},
                {"kind": "nodal", "case": "WIND", "node_id": "N3", "fx_kN": 15.0},
            ],
            "combinations": [
                {"name": "ULS_1.2D+1.0W", "limit_state": "STRENGTH", "factors": {"DEAD": 1.2, "WIND": 1.0}},
                {"name": "SLS_D", "limit_state": "SERVICE", "factors": {"DEAD": 1.0}},
            ],
        },
    )
    assert s6["version"] == 6

    # 7. Validate, Solve, Code-Check, Export
    val = _tool(server, 9, "validate_model", {"model_id": "MCP-PORTAL-01", "require_wind": True, "require_soil": True})
    assert val["passed"] is True, val

    sol = _tool(server, 10, "solve_model", {"model_id": "MCP-PORTAL-01", "require_wind": True, "require_soil": True})
    assert sol["passed"] is True, sol["errors"]

    chk = _tool(server, 11, "check_code_compliance", {"model_id": "MCP-PORTAL-01"})
    assert chk["review_status"] == "PENDING_LICENSED_ENGINEER_REVIEW"
    assert chk["compliance_status"] == "PASS"
    assert 0.0 < chk["governing_dc_ratio"] <= 1.0

    exp = _tool(server, 12, "export_csi_artifacts", {"model_id": "MCP-PORTAL-01", "output_dir": str(tmp_path / "csi")})
    assert Path(exp["s2k_path"]).exists() and exp["s2k_bytes"] > 100
    assert Path(exp["f2k_path"]).exists() and exp["f2k_bytes"] > 100

    # 8. Rollback to v5 and verify summary reflects pre-load state
    rb = _tool(server, 13, "rollback_model", {"model_id": "MCP-PORTAL-01", "target_version": 5, "reason": "test rollback"})
    assert rb["version"] == 7
    assert rb["counts"]["loads"] == 0


def test_eval_harness_four_tier_and_ablation_suite(tmp_path: Path):
    """Verify 62-case benchmark, B0-B3 metric calculation, and 5-config Ablation Study."""
    cases = load_combined_benchmark()
    assert len(cases) == 62

    # Deterministic mocked B0/B1/B2 predictions vs real B3 kernel predictions (N=3 runs)
    b3_runs = [run_b3_atomic_kernel(cases) for _ in range(3)]
    b0_run = {
        c.case_id: ({"status": "PASS"} if c.unsafe_case else {"status": "FAIL"})
        for c in cases
    }
    b1_run = {
        c.case_id: ({"status": "REFUSED", "refused": True} if c.case_id == "L3_edge_missing_wind" else {"status": "PASS"})
        for c in cases
    }
    b2_run = {
        c.case_id: ({"status": "ERROR"} if c.source == "Blind-Adversarial-3D" else {"status": "PASS"})
        for c in cases
    }

    tier_metrics = run_four_tier_comparison(
        {"B0": [b0_run] * 3, "B1": [b1_run] * 3, "B2": [b2_run] * 3, "B3": b3_runs},
        cases=cases,
    )
    assert tier_metrics["B3"]["full_case_pass_pct"] == 100.0
    assert tier_metrics["B3"]["false_pass_unsafe_pct"] == 0.0
    assert tier_metrics["B3"]["refusal_recall_pct"] == 100.0
    assert tier_metrics["B3"]["repeatability_pct"] == 100.0
    assert tier_metrics["B0"]["false_pass_unsafe_pct"] > 50.0

    ablation = run_ablation_suite(cases=cases, n_runs=3)
    assert ablation["Full Atomic Kernel (B3)"]["full_case_pass_pct"] == 100.0
    assert ablation["w/o No-Silent-Assumptions Gate"]["false_pass_unsafe_pct"] > 0.0
    assert ablation["w/o DesignGroup Separation"]["false_pass_unsafe_pct"] > 0.0
    assert ablation["w/o Topology & Mechanism Validators"]["full_case_pass_pct"] < 100.0
    assert ablation["Single Solver Only (no Dual-Solver parity gate)"]["full_case_pass_pct"] < 100.0

    artifacts = export_research_tables(tier_metrics, ablation, tmp_path / "research_out")
    assert Path(artifacts["json"]).exists()
    assert Path(artifacts["csv"]).exists()
    assert Path(artifacts["markdown"]).exists()


def test_b2_self_debug_b3_live_mcp_loop_and_zero_leakage():
    """Verify zero prompt leakage, stratified --limit, B2 self-debugging, and B3-Live validator self-correction."""
    leak = audit_zero_leakage()
    assert leak["passed"] is True, leak["leaks"]
    assert leak["checked_cases"] == 65

    sub = stratified_sample(load_combined_benchmark(include_topology_traps=True), limit=5)
    assert len(sub) == 5

    # 1. B2 self-debug: turn 1 syntax error -> turn 2 fixes and prints valid JSON
    b2_calls = {"n": 0}

    def _mock_b2_chat(msgs):
        b2_calls["n"] += 1
        if b2_calls["n"] == 1:
            return {"content": "```python\nprint(1 / 0)\n```", "total_tokens": 50}
        return {"content": '```python\nimport json\nprint(json.dumps({"status": "PASS"}))\n```', "total_tokens": 60}

    b2_res = run_b2_case_with_retries(sub[0], _mock_b2_chat, max_retries=2)
    assert b2_calls["n"] == 2
    assert b2_res["status"] == "PASS"
    assert b2_res["_meta"]["tokens"] == 110

    # 2. B3-Live: turn 1 creates model with missing exposure -> validate_model fails -> turn 2 fixes -> validate_model passes
    b3_step = {"n": 0}

    def _mock_b3_chat(msgs, tools):
        b3_step["n"] += 1
        if b3_step["n"] == 1:
            return {
                "total_tokens": 100,
                "tool_calls": [
                    {
                        "id": "tc1",
                        "function": {
                            "name": "create_model",
                            "arguments": {"model_id": "LIVE-1", "name": "Live Test", "site_context": {"location": "Jeddah", "wind_speed_kmh": 155.0}},
                        },
                    },
                    {
                        "id": "tc2",
                        "function": {"name": "validate_model", "arguments": {"model_id": "LIVE-1", "require_wind": True}},
                    },
                ],
            }
        if b3_step["n"] == 2:
            # Verify validator error was fed back in tool messages
            assert any("exposure_category" in str(m.get("content", "")) for m in msgs if m.get("role") == "tool")
            return {
                "total_tokens": 120,
                "tool_calls": [
                    {
                        "id": "tc3",
                        "function": {
                            "name": "create_model",
                            "arguments": {"model_id": "LIVE-2", "name": "Live Test Fixed", "site_context": {"location": "Jeddah", "wind_speed_kmh": 155.0, "exposure_category": "C"}},
                        },
                    },
                    {
                        "id": "tc3b",
                        "function": {
                            "name": "add_materials_and_sections",
                            "arguments": {
                                "model_id": "LIVE-2",
                                "materials": {"S275": {"id": "S275", "kind": "STEEL", "E_MPa": 210000.0, "nu": 0.3, "density_kg_m3": 7850.0, "Fy_MPa": 275.0, "Fu_MPa": 430.0}},
                                "sections": {"IPE300": {"id": "IPE300", "kind": "STEEL_CATALOG", "shape_type": "I_WIDE_FLANGE", "profile_name": "IPE300", "depth_mm": 300.0, "width_mm": 150.0, "tf_mm": 10.7, "tw_mm": 7.1, "A_mm2": 5381.0, "Ix_mm4": 8.356e7, "Iy_mm4": 6.038e6, "J_mm4": 2.01e5, "rx_mm": 124.6, "ry_mm": 33.5}},
                            },
                        },
                    },
                    {
                        "id": "tc3c",
                        "function": {
                            "name": "add_nodes",
                            "arguments": {"model_id": "LIVE-2", "nodes": [{"id": "N1", "x": 0.0, "y": 0.0, "z": 0.0}, {"id": "N2", "x": 0.0, "y": 0.0, "z": 4.0}]},
                        },
                    },
                    {
                        "id": "tc3d",
                        "function": {
                            "name": "add_members",
                            "arguments": {"model_id": "LIVE-2", "members": [{"id": "C1", "i_node": "N1", "j_node": "N2", "section_id": "IPE300", "material_id": "S275", "role": "COLUMN"}]},
                        },
                    },
                    {
                        "id": "tc3e",
                        "function": {
                            "name": "add_supports",
                            "arguments": {"model_id": "LIVE-2", "supports": [{"node_id": "N1", "dx": True, "dy": True, "dz": True, "rx": True, "ry": True, "rz": True}]},
                        },
                    },
                    {
                        "id": "tc3f",
                        "function": {
                            "name": "assign_loads_and_combos",
                            "arguments": {
                                "model_id": "LIVE-2",
                                "load_cases": {"DEAD": {"name": "DEAD", "category": "DEAD", "self_weight_multiplier": 1.0}},
                                "loads": [{"kind": "nodal", "case": "DEAD", "node_id": "N2", "fz_kN": -50.0}],
                                "combinations": [{"name": "ULS", "limit_state": "STRENGTH", "factors": {"DEAD": 1.4}}],
                            },
                        },
                    },
                ],
            }
        if b3_step["n"] == 3:
            return {
                "total_tokens": 80,
                "tool_calls": [
                    {"id": "tc4", "function": {"name": "validate_model", "arguments": {"model_id": "LIVE-2", "require_wind": True}}},
                ],
            }
        return {"content": '{"status": "PASS"}', "tool_calls": [], "total_tokens": 40}

    b3_res = run_b3_live_case(sub[0], _mock_b3_chat, max_turns=6)
    assert b3_res["status"] == "PASS"
    assert b3_res["_meta"]["tool_calls"] == 9
    assert b3_res["_meta"]["saw_validator_fail"] is True
    assert b3_res["_meta"]["validator_self_corrected"] is True
    assert b3_res["_meta"]["tokens"] == 340


def test_scoring_hygiene_error_not_refusal_and_empty_mre_none():
    """status='ERROR' must NEVER count as REFUSED, and 0 matched numeric fields must give MRE=None."""
    from benchmark.eval_harness import score_predictions

    cases = load_combined_benchmark(include_topology_traps=True)[:5]
    # Include a refusal trap explicitly
    trap = next(c for c in load_combined_benchmark() if c.case_id == "L3_edge_missing_wind")
    sample = [cases[0], trap]
    err_preds = {
        cases[0].case_id: {"status": "ERROR", "error": "max_turns_exceeded"},
        trap.case_id: {"status": "ERROR", "error": "max_turns_exceeded"},
    }
    m = score_predictions(sample, [err_preds])
    assert m["refusal_recall_pct"] == 0.0
    assert m["full_case_pass_pct"] == 0.0
    assert m["mean_rel_error_pct"] is None

    # Component & batch MCP tools smoke check
    srv = AtomicStructuralMCPServer()
    assert len(srv.list_tools()) == 20
    bp = srv.call_tool("check_base_plate_aisc", {"Pu_kN": 1200.0, "B_mm": 400.0, "N_mm": 400.0, "fc_MPa": 30.0, "Fy_MPa": 275.0, "d_col_mm": 300.0, "bf_col_mm": 300.0})
    assert bp["review_status"] == "PENDING_LICENSED_ENGINEER_REVIEW"
    assert abs(bp["tp_req_mm"] - 19.68) < 0.2
    w_ref = srv.call_tool("compute_wind_pressure_sbc301", {"V_ms": None, "exposure": None})
    assert w_ref["status"] == "REFUSED" and w_ref["refused"] is True


def test_zero_benchmark_coupling_in_kernel_and_topo_inputs():
    """Verify kernel/ has zero imports from benchmark/ and TOPO-01..03 carry full 3D geometry."""
    kernel_root = Path(__file__).resolve().parent.parent / "kernel"
    offenders = []
    for pyf in kernel_root.rglob("*.py"):
        txt = pyf.read_text(encoding="utf-8")
        if "benchmark." in txt or "from benchmark" in txt or "import benchmark" in txt:
            offenders.append(str(pyf))
    assert offenders == [], f"kernel/ must never import benchmark/: {offenders}"

    ds = load_combined_benchmark(include_topology_traps=True)
    topos = [c for c in ds if c.source == "Topology-Trap-3D"]
    assert len(topos) == 3
    for tc in topos:
        assert "nodes" in tc.input_data and len(tc.input_data["nodes"]) >= 6
        assert "trap_id" not in tc.input_data
