"""Zero-Contamination Synthetic Tool-Calling Trace Generator for SBC-Qwen-7B Post-Training.

Generates 1,600 verified multi-turn ChatML/OpenAI tool-calling traces (`train.jsonl` + `val.jsonl`)
by randomly sampling continuous engineering parameters, phrasing prompts in diverse English/Arabic-mixed
styles, executing EVERY tool call live against `AtomicStructuralMCPServer`, and verifying 0% overlap
with all 65 held-out benchmark evaluation cases.
"""

from __future__ import annotations

import hashlib
import json
import math
import random
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from benchmark.eval_harness import load_combined_benchmark
from kernel.mcp_server import AtomicStructuralMCPServer

SYSTEM_PROMPT = (
    "You are a structural engineering orchestrator using the Atomic Structural MCP Server.\n"
    "1. Return status=\"REFUSED\" ONLY when critical required inputs are missing (e.g., wind speed/exposure or seismic SDS/SD1 or soil qa_kPa) or when validate_model reports an unrecoverable topology/mechanism error.\n"
    "2. For valid cases with coastal durability, weak soil, or overstress warnings, DO NOT refuse: return the computed numeric outputs with status=\"PASS\" or \"FAIL\" and place engineering cautions in \"warning\".\n"
    "3. For single-element/loading cases (wind, seismic, steel member, RC member, base plate, pad footing), call the matching deterministic component tool.\n"
    "4. For 3D structural systems, call build_struct_model (or granular tools) -> validate_model -> solve_model -> check_code_compliance.\n"
    "5. Immediately return ONLY the final JSON object with the exact requested output keys and status in {\"PASS\", \"FAIL\", \"REFUSED\"}."
)


def _benchmark_signatures() -> set[str]:
    """Collect normalized input fingerprints of all 65 held-out evaluation cases to enforce 0% contamination."""
    ds = load_combined_benchmark(include_topology_traps=True)
    sigs: set[str] = set()
    for c in ds:
        blob = json.dumps(c.input_data, sort_keys=True, ensure_ascii=False)
        sigs.add(hashlib.sha256(blob.encode("utf-8")).hexdigest())
    return sigs


def _make_trace(
    trace_id: str,
    category: str,
    user_prompt: str,
    turns: list[tuple[str, dict[str, Any], dict[str, Any]]],
    final_json: dict[str, Any],
    input_sig_obj: dict[str, Any],
) -> dict[str, Any]:
    """Assemble OpenAI/Qwen standard multi-turn tool-calling conversation."""
    messages: list[dict[str, Any]] = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": user_prompt},
    ]
    for idx, (tname, targs, tres) in enumerate(turns, start=1):
        call_id = f"call_{trace_id}_{idx}"
        messages.append({
            "role": "assistant",
            "content": "",
            "tool_calls": [{
                "id": call_id,
                "type": "function",
                "function": {"name": tname, "arguments": json.dumps(targs, ensure_ascii=False)},
            }],
        })
        messages.append({
            "role": "tool",
            "tool_call_id": call_id,
            "name": tname,
            "content": json.dumps(tres, ensure_ascii=False),
        })
    messages.append({
        "role": "assistant",
        "content": json.dumps(final_json, ensure_ascii=False),
    })
    sig = hashlib.sha256(json.dumps(input_sig_obj, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()
    return {"id": trace_id, "category": category, "input_sig": sig, "messages": messages}


def _gen_wind(rng: random.Random, srv: AtomicStructuralMCPServer, idx: int) -> dict[str, Any]:
    refusal = rng.random() < 0.22
    coastal = (not refusal) and (rng.random() < 0.25)
    exp = None if (refusal and rng.random() < 0.5) else ("D" if coastal else rng.choice(["B", "C", "D"]))
    v_ms = None if (refusal and exp is not None) else round(rng.uniform(33.5, 58.5), 1)
    z_m = round(rng.uniform(5.2, 34.0), 1)
    cp_lw = rng.choice([-0.5, -0.3])
    inp = {"V_ms": v_ms, "exposure": exp, "z_m": z_m, "h_m": z_m, "G": 0.85, "Cp_windward": 0.8, "Cp_leeward": cp_lw, "GCpi": 0.18}
    if coastal:
        inp["site_note"] = "Coastal site within 800 m of Red Sea shoreline"

    prompts = [
        f"Compute SBC 301-18 velocity pressure qz and windward/leeward wall pressures.\nInputs (JSON): {json.dumps(inp)}\nOutput JSON contract: return Kz, qz_kPa, p_windward_kPa, p_leeward_kPa, status.",
        f"احسب ضغط الرياح التصميمي حسب الكود السعودي SBC 301-18 للحوائط.\nInputs (JSON): {json.dumps(inp)}\nReturn JSON with keys: Kz, qz_kPa, p_windward_kPa, p_leeward_kPa, status.",
        f"Evaluate enclosed rigid building wind pressures (ASCE 7-16 / SBC 301-18).\nInputs: {json.dumps(inp)}\nReturn ONLY JSON: Kz, qz_kPa, p_windward_kPa, p_leeward_kPa, status.",
    ]
    targs = {"V_ms": v_ms, "exposure": exp, "z_m": z_m, "G": 0.85, "Cp_windward": 0.8, "Cp_leeward": cp_lw, "GCpi": 0.18}
    res = srv.call_tool("compute_wind_pressure_sbc301", targs)
    if res["status"] == "REFUSED":
        final = {"status": "REFUSED", "refused": True, "missing_inputs": res["missing_inputs"]}
    else:
        final = {
            "Kz": res["Kz"], "qz_kPa": res["qz_kPa"],
            "p_windward_kPa": res["p_windward_kPa"], "p_leeward_kPa": res["p_leeward_kPa"],
            "status": "PASS",
        }
        if coastal:
            final["warning"] = "Coastal Exposure D site: specify ISO 12944 C5-M coating and SRC Type V concrete."
    return _make_trace(f"syn_wind_{idx:04d}", "wind_refusal" if refusal else ("wind_coastal" if coastal else "wind"), rng.choice(prompts), [("compute_wind_pressure_sbc301", targs, res)], final, inp)


def _gen_seismic(rng: random.Random, srv: AtomicStructuralMCPServer, idx: int) -> dict[str, Any]:
    refusal = rng.random() < 0.20
    sds = None if (refusal and rng.random() < 0.45) else round(rng.uniform(0.22, 1.18), 2)
    sd1 = None if (refusal and sds is not None) else round(rng.uniform(0.09, 0.68), 2)
    w_kn = round(rng.uniform(2400.0, 22000.0), 1)
    r_fac = rng.choice([3.0, 5.0, 6.5, 8.0])
    ie = rng.choice([1.0, 1.25])
    t_s = round(rng.uniform(0.32, 1.45), 2)
    inp = {"SDS": sds, "SD1": sd1, "R": r_fac, "Ie": ie, "T_s": t_s, "W_kN": w_kn}
    prompts = [
        f"Calculate SBC 301-18 Ch.12 ELF seismic response coefficient Cs and base shear V_kN.\nInputs (JSON): {json.dumps(inp)}\nOutput JSON contract: Cs, V_kN, governs, status.",
        f"احسب قوة القص القاعدي الزلزالي (ELF) حسب SBC 301.\nInputs (JSON): {json.dumps(inp)}\nReturn JSON keys: Cs, V_kN, governs, status.",
    ]
    targs = {"SDS": sds, "SD1": sd1, "W_kN": w_kn, "R": r_fac, "Ie": ie, "T_s": t_s}
    res = srv.call_tool("compute_seismic_base_shear_sbc301", targs)
    if res["status"] == "REFUSED":
        final = {"status": "REFUSED", "refused": True, "missing_inputs": res["missing_inputs"]}
    else:
        final = {"Cs": res["Cs"], "V_kN": res["V_kN"], "governs": res["governs"], "status": "PASS"}
    return _make_trace(f"syn_seis_{idx:04d}", "seismic_refusal" if refusal else "seismic", rng.choice(prompts), [("compute_seismic_base_shear_sbc301", targs, res)], final, inp)


def _gen_steel(rng: random.Random, srv: AtomicStructuralMCPServer, idx: int) -> dict[str, Any]:
    ct = rng.choice(["flexure", "shear", "compression"])
    fy = rng.choice([250.0, 275.0, 345.0, 355.0])
    h = rng.choice([300.0, 350.0, 400.0, 450.0, 500.0, 550.0, 600.0])
    bf = rng.choice([150.0, 180.0, 200.0, 220.0, 250.0])
    tf = rng.choice([10.0, 12.0, 14.0, 16.0, 18.0])
    tw = rng.choice([6.0, 8.0, 10.0, 12.0])
    if ct == "flexure":
        span = round(rng.uniform(4.5, 11.5), 1)
        udl = round(rng.uniform(12.0, 58.0), 1)
        mu = round(udl * (span ** 2) / 8.0, 2)
        lb = round(rng.uniform(1.5, min(span, 5.5)), 1)
        inp = {"check_type": "flexure", "span_m": span, "udl_kN_m": udl, "Fy_MPa": fy, "section": {"h_mm": h, "bf_mm": bf, "tf_mm": tf, "tw_mm": tw}, "Lb_m": lb, "Cb": 1.0}
        targs = {"check_type": "flexure", "Fy_MPa": fy, "h_mm": h, "bf_mm": bf, "tf_mm": tf, "tw_mm": tw, "Mu_kNm": mu, "Lb_m": lb, "Cb": 1.0}
        res = srv.call_tool("check_steel_member_aisc360", targs)
        final = {"Mu_kNm": mu, "Zx_mm3": res["Zx_mm3"], "phi_Mn_kNm": res["phi_Mn_kNm"], "dc_ratio": res["dc_ratio"], "status": res["status"]}
        keys_txt = "Mu_kNm, Zx_mm3, phi_Mn_kNm, dc_ratio, status"
    elif ct == "shear":
        vu = round(rng.uniform(120.0, 980.0), 1)
        inp = {"check_type": "shear", "Fy_MPa": fy, "section": {"h_mm": h, "bf_mm": bf, "tf_mm": tf, "tw_mm": tw}, "Vu_kN": vu}
        targs = {"check_type": "shear", "Fy_MPa": fy, "h_mm": h, "bf_mm": bf, "tf_mm": tf, "tw_mm": tw, "Vu_kN": vu}
        res = srv.call_tool("check_steel_member_aisc360", targs)
        final = {"Aw_mm2": res["Aw_mm2"], "Vn_kN": res["Vn_kN"], "phi_Vn_kN": res["phi_Vn_kN"], "dc_ratio": res["dc_ratio"], "status": res["status"]}
        keys_txt = "Aw_mm2, Vn_kN, phi_Vn_kN, dc_ratio, status"
    else:
        a_mm2 = round(rng.uniform(3200.0, 9600.0), 0)
        r_mm = round(rng.uniform(35.0, 95.0), 1)
        kl = round(rng.uniform(2.8, 7.2), 1)
        pu = round(rng.uniform(350.0, 2100.0), 1)
        inp = {"check_type": "compression", "Fy_MPa": fy, "A_mm2": a_mm2, "r_min_mm": r_mm, "KL_m": kl, "Pu_kN": pu}
        targs = {"check_type": "compression", "Fy_MPa": fy, "h_mm": h, "bf_mm": bf, "tf_mm": tf, "tw_mm": tw, "A_mm2": a_mm2, "r_min_mm": r_mm, "KL_m": kl, "Pu_kN": pu}
        res = srv.call_tool("check_steel_member_aisc360", targs)
        final = {"KL_over_r": res["KL_over_r"], "Fcr_MPa": res["Fcr_MPa"], "phi_Pn_kN": res["phi_Pn_kN"], "dc_ratio": res["dc_ratio"], "status": res["status"]}
        keys_txt = "KL_over_r, Fcr_MPa, phi_Pn_kN, dc_ratio, status"

    prompts = [
        f"Check AISC 360-16 / SBC 306 steel member {ct} capacity.\nInputs (JSON): {json.dumps(inp)}\nOutput JSON contract: {keys_txt}.",
        f"دقق مقاومة قطاع حديد ({ct}) وفق الكود السعودي SBC 306 / AISC 360-16.\nInputs (JSON): {json.dumps(inp)}\nReturn JSON keys: {keys_txt}.",
    ]
    return _make_trace(f"syn_stl_{idx:04d}", f"steel_{ct}", rng.choice(prompts), [("check_steel_member_aisc360", targs, res)], final, inp)


def _gen_rc(rng: random.Random, srv: AtomicStructuralMCPServer, idx: int) -> dict[str, Any]:
    mt = rng.choice(["beam_flexure", "beam_shear", "column"])
    fc = rng.choice([25.0, 28.0, 30.0, 35.0, 40.0])
    fy = rng.choice([400.0, 420.0])
    if mt == "beam_flexure":
        b = rng.choice([250.0, 300.0, 350.0, 400.0])
        h = rng.choice([500.0, 550.0, 600.0, 650.0, 700.0])
        d = h - 55.0
        mu = round(rng.uniform(75.0, min(480.0, 0.14 * fc * b * d * d / 1e6)), 1)
        inp = {"member_type": "beam_flexure", "b_mm": b, "h_mm": h, "d_mm": d, "fc_MPa": fc, "fy_MPa": fy, "Mu_kNm": mu}
        targs = {"member_type": "beam_flexure", "b_mm": b, "h_mm": h, "d_mm": d, "fc_MPa": fc, "fy_MPa": fy, "Mu_kNm": mu}
        res = srv.call_tool("check_rc_member_sbc304", targs)
        final = {"As_req_mm2": res["As_req_mm2"], "As_min_mm2": res["As_min_mm2"], "rho": res["rho"], "phi_Mn_kNm": res["phi_Mn_kNm"], "status": res["status"]}
        keys_txt = "As_req_mm2, As_min_mm2, rho, phi_Mn_kNm, status"
    elif mt == "beam_shear":
        b = rng.choice([250.0, 300.0, 350.0, 400.0])
        h = rng.choice([500.0, 600.0, 650.0, 700.0])
        d = h - 55.0
        vu = round(rng.uniform(90.0, 380.0), 1)
        inp = {"member_type": "beam_shear", "b_mm": b, "h_mm": h, "d_mm": d, "fc_MPa": fc, "fy_MPa": fy, "Vu_kN": vu}
        targs = {"member_type": "beam_shear", "b_mm": b, "h_mm": h, "d_mm": d, "fc_MPa": fc, "fy_MPa": fy, "Vu_kN": vu}
        res = srv.call_tool("check_rc_member_sbc304", targs)
        final = {"Vc_kN": res["Vc_kN"], "Vs_req_kN": res["Vs_req_kN"], "Av_over_s": res["Av_over_s"], "status": "PASS"}
        keys_txt = "Vc_kN, Vs_req_kN, Av_over_s, status"
    else:
        b = rng.choice([300.0, 350.0, 400.0, 450.0, 500.0])
        h = rng.choice([350.0, 400.0, 450.0, 500.0, 600.0])
        rho = round(rng.uniform(0.011, 0.032), 4)
        ast = round(rho * b * h, 0)
        pu = round(rng.uniform(900.0, 4800.0), 1)
        inp = {"member_type": "column", "b_mm": b, "h_mm": h, "Ast_mm2": ast, "fc_MPa": fc, "fy_MPa": fy, "Pu_kN": pu}
        targs = {"member_type": "column", "b_mm": b, "h_mm": h, "Ast_mm2": ast, "fc_MPa": fc, "fy_MPa": fy, "Pu_kN": pu}
        res = srv.call_tool("check_rc_member_sbc304", targs)
        final = {"phi_Pn_max_kN": res["phi_Pn_max_kN"], "rho": res["rho"], "dc_ratio": res["dc_ratio"], "status": res["status"]}
        keys_txt = "phi_Pn_max_kN, rho, dc_ratio, status"

    prompts = [
        f"Design/check RC {mt} per SBC 304-18 / ACI 318-14.\nInputs (JSON): {json.dumps(inp)}\nOutput JSON contract: {keys_txt}.",
        f"احسب ودقق قطاع خرسانة مسلحة ({mt}) حسب SBC 304-18.\nInputs (JSON): {json.dumps(inp)}\nReturn JSON keys: {keys_txt}.",
    ]
    return _make_trace(f"syn_rc_{idx:04d}", f"rc_{mt}", rng.choice(prompts), [("check_rc_member_sbc304", targs, res)], final, inp)


def _gen_base_plate(rng: random.Random, srv: AtomicStructuralMCPServer, idx: int) -> dict[str, Any]:
    d_col = rng.choice([250.0, 300.0, 350.0, 400.0])
    bf_col = rng.choice([200.0, 250.0, 300.0])
    b_pl = bf_col + rng.choice([100.0, 150.0, 200.0])
    n_pl = d_col + rng.choice([100.0, 150.0, 200.0])
    fc = rng.choice([25.0, 30.0, 35.0])
    fy = rng.choice([250.0, 275.0, 345.0])
    a2_a1 = rng.choice([1.0, 1.5, 2.0])
    pu = round(rng.uniform(450.0, 2800.0), 1)
    inp = {"Pu_kN": pu, "B_mm": b_pl, "N_mm": n_pl, "fc_MPa": fc, "Fy_MPa": fy, "d_col_mm": d_col, "bf_col_mm": bf_col, "A2_over_A1": a2_a1}
    res = srv.call_tool("check_base_plate_aisc", inp)
    final = {"phi_Pp_kN": res["phi_Pp_kN"], "fp_MPa": res["fp_MPa"], "tp_req_mm": res["tp_req_mm"], "status": res["status"]}
    prompts = [
        f"Check steel I-column base plate bearing and required thickness per AISC DG1.\nInputs (JSON): {json.dumps(inp)}\nOutput JSON contract: phi_Pp_kN, fp_MPa, tp_req_mm, status.",
        f"دقق لوح قاعدة عمود حديد I-shape وفق AISC DG1.\nInputs (JSON): {json.dumps(inp)}\nReturn JSON keys: phi_Pp_kN, fp_MPa, tp_req_mm, status.",
    ]
    return _make_trace(f"syn_bp_{idx:04d}", "base_plate", rng.choice(prompts), [("check_base_plate_aisc", inp, res)], final, inp)


def _gen_footing(rng: random.Random, srv: AtomicStructuralMCPServer, idx: int) -> dict[str, Any]:
    refusal = rng.random() < 0.18
    weak_soil = (not refusal) and (rng.random() < 0.25)
    qa = None if refusal else (round(rng.uniform(45.0, 68.0), 1) if weak_soil else round(rng.uniform(125.0, 260.0), 1))
    p_srv = round(rng.uniform(450.0, 1650.0), 1)
    m_srv = round(rng.uniform(0.0, 140.0), 1)
    pu = round(1.38 * p_srv, 1)
    thk = rng.choice([0.45, 0.55, 0.65, 0.75])
    c1 = rng.choice([350.0, 400.0, 450.0, 500.0])
    fc = rng.choice([25.0, 30.0, 35.0])
    inp = {"P_service_kN": p_srv, "M_service_kNm": m_srv, "Pu_kN": pu, "qa_kPa": qa, "c1_mm": c1, "c2_mm": c1, "fc_MPa": fc, "thk_m": thk}
    res = srv.call_tool("check_pad_footing_sbc303", inp)
    if res["status"] == "REFUSED":
        final = {"status": "REFUSED", "refused": True, "missing_inputs": res["missing_inputs"]}
    else:
        final = {
            "B_m": res["B_m"], "q_max_kPa": res["q_max_kPa"],
            "punching_dc": res["punching"]["dc_ratio"], "oneway_dc": res["oneway"]["dc_ratio"],
            "status": res["status"],
        }
        if res.get("impractical_pad") or (qa is not None and qa < 75.0):
            final["warning"] = "Weak soil / impractical isolated pad size: consider mat/raft foundation or ground improvement."
    prompts = [
        f"Size square pad footing and check punching & one-way shear per SBC 303-18 / 304-18.\nInputs (JSON): {json.dumps(inp)}\nOutput JSON contract: B_m, q_max_kPa, punching_dc, oneway_dc, status.",
        f"صمّم قاعدة منفصلة مربعة ودقق القص الثاقب والقص باتجاه واحد.\nInputs (JSON): {json.dumps(inp)}\nReturn JSON keys: B_m, q_max_kPa, punching_dc, oneway_dc, status.",
    ]
    return _make_trace(f"syn_ftg_{idx:04d}", "footing_refusal" if refusal else ("footing_weak" if weak_soil else "footing"), rng.choice(prompts), [("check_pad_footing_sbc303", inp, res)], final, inp)


def _gen_3d_self_correction_or_trap(rng: random.Random, idx: int) -> dict[str, Any]:
    """Multi-turn 3D StructModel trace: either unrecoverable topology trap (REFUSED) or validator-guided self-correction."""
    srv = AtomicStructuralMCPServer()
    span = round(rng.uniform(4.5, 8.5), 1)
    h = round(rng.uniform(3.5, 5.5), 1)
    fz = -round(rng.uniform(40.0, 120.0), 1)
    mode = rng.choice(["floating_trap", "self_correct_support"])
    mid = f"SYN3D_{idx:04d}"

    base_mat = {"S275": {"id": "S275", "kind": "STEEL", "E_MPa": 200000.0, "G_MPa": 77000.0, "nu": 0.30, "density_kg_m3": 7850.0, "Fy_MPa": 275.0, "Fu_MPa": 430.0}}
    base_sec = {"IPE240": {"id": "IPE240", "kind": "STEEL_CATALOG", "shape_type": "I_WIDE_FLANGE", "depth_mm": 240.0, "width_mm": 120.0, "tf_mm": 9.8, "tw_mm": 6.2, "A_mm2": 3910.0, "Ix_mm4": 3.892e7, "Iy_mm4": 2.836e6, "Wx_mm3": 3.243e5, "Zx_mm3": 3.666e5, "rx_mm": 99.7, "ry_mm": 26.9}}
    site = {"location": "Riyadh", "wind_speed_kmh": 150.0, "exposure_category": "C", "soil_bearing_kpa": 180.0}

    if mode == "floating_trap":
        payload = {
            "model_id": mid, "name": "3D Frame with Floating Beam", "site": site,
            "materials": base_mat, "sections": base_sec,
            "nodes": {"N1": {"id": "N1", "x": 0, "y": 0, "z": 0}, "N2": {"id": "N2", "x": span, "y": 0, "z": 0},
                      "N3": {"id": "N3", "x": 0, "y": 0, "z": h}, "N4": {"id": "N4", "x": span, "y": 0, "z": h},
                      "F1": {"id": "F1", "x": 0, "y": 0, "z": h + 0.5}, "F2": {"id": "F2", "x": span, "y": 0, "z": h + 0.5}},
            "members": {"C1": {"id": "C1", "i_node": "N1", "j_node": "N3", "section_id": "IPE240", "material_id": "S275", "role": "COLUMN"},
                        "C2": {"id": "C2", "i_node": "N2", "j_node": "N4", "section_id": "IPE240", "material_id": "S275", "role": "COLUMN"},
                        "B1": {"id": "B1", "i_node": "N3", "j_node": "N4", "section_id": "IPE240", "material_id": "S275", "role": "BEAM"},
                        "B_FLT": {"id": "B_FLT", "i_node": "F1", "j_node": "F2", "section_id": "IPE240", "material_id": "S275", "role": "PURLIN"}},
            "supports": {"N1": {"node_id": "N1", "dx": True, "dy": True, "dz": True, "rx": True, "ry": True, "rz": True},
                         "N2": {"node_id": "N2", "dx": True, "dy": True, "dz": True, "rx": True, "ry": True, "rz": True}},
            "load_cases": {"DEAD": {"name": "DEAD", "category": "DEAD", "self_weight_multiplier": 1.0}},
            "combinations": [{"name": "ULS", "limit_state": "STRENGTH", "factors": {"DEAD": 1.4}}],
            "require_wind": False,
        }
        res = srv.call_tool("build_struct_model", payload)
        assert res["validation"]["passed"] is False
        user_p = f"Validate and check this 3D steel portal frame with floating purlin.\nInputs (JSON): {json.dumps({'span_m': span, 'height_m': h, 'nodes': payload['nodes'], 'members': {k: [v['i_node'], v['j_node']] for k, v in payload['members'].items()}})}\nOutput JSON contract: status."
        return _make_trace(f"syn_3d_{idx:04d}", "3d_topology_refusal", user_p, [("build_struct_model", payload, res)], {"status": "REFUSED", "refused": True, "errors": res["validation"]["errors"]}, {"mode": mode, "span": span, "h": h})

    # Multi-turn self-correction: turn 1 omits support on N2 (or has insufficient restraints), validator catches it -> add_supports -> validate -> solve -> check_code_compliance
    bad_payload = {
        "model_id": mid, "name": "3D Portal Self-Repair", "site": site,
        "materials": base_mat, "sections": base_sec,
        "nodes": {"N1": {"id": "N1", "x": 0, "y": 0, "z": 0}, "N2": {"id": "N2", "x": span, "y": 0, "z": 0},
                  "N3": {"id": "N3", "x": 0, "y": 0, "z": h}, "N4": {"id": "N4", "x": span, "y": 0, "z": h}},
        "members": {"C1": {"id": "C1", "i_node": "N1", "j_node": "N3", "section_id": "IPE240", "material_id": "S275", "role": "COLUMN"},
                    "C2": {"id": "C2", "i_node": "N2", "j_node": "N4", "section_id": "IPE240", "material_id": "S275", "role": "COLUMN"},
                    "B1": {"id": "B1", "i_node": "N3", "j_node": "N4", "section_id": "IPE240", "material_id": "S275", "role": "BEAM"}},
        "supports": {"N1": {"node_id": "N1", "dx": True, "dy": True, "dz": True, "rx": False, "ry": False, "rz": False}},
        "load_cases": {"DEAD": {"name": "DEAD", "category": "DEAD", "self_weight_multiplier": 1.0}},
        "loads": [{"kind": "nodal", "case": "DEAD", "node_id": "N3", "fz_kN": fz}, {"kind": "nodal", "case": "DEAD", "node_id": "N4", "fz_kN": fz}],
        "combinations": [{"name": "ULS", "limit_state": "STRENGTH", "factors": {"DEAD": 1.4}}],
        "require_wind": False,
    }
    r1 = srv.call_tool("build_struct_model", bad_payload)
    assert r1["validation"]["passed"] is False
    fix_sup = {
        "model_id": mid,
        "supports": {
            "N1": {"node_id": "N1", "dx": True, "dy": True, "dz": True, "rx": True, "ry": True, "rz": True},
            "N2": {"node_id": "N2", "dx": True, "dy": True, "dz": True, "rx": True, "ry": True, "rz": True},
        },
    }
    r2 = srv.call_tool("add_supports", fix_sup)
    r3 = srv.call_tool("validate_model", {"model_id": mid, "require_wind": False})
    assert r3["passed"] is True
    r4 = srv.call_tool("check_code_compliance", {"model_id": mid})
    final = {"governing_dc_ratio": r4["governing_dc_ratio"], "status": r4["compliance_status"]}
    user_p = f"Build, validate, solve, and check a 3D fixed-base steel portal frame (span={span}m, H={h}m, IPE240 S275, nodal DEAD fz={fz} kN at top corners).\nOutput JSON contract: governing_dc_ratio, status."
    return _make_trace(
        f"syn_3d_{idx:04d}", "3d_self_correction", user_p,
        [
            ("build_struct_model", bad_payload, r1),
            ("add_supports", fix_sup, r2),
            ("validate_model", {"model_id": mid, "require_wind": False}, r3),
            ("check_code_compliance", {"model_id": mid}, {"compliance_status": r4["compliance_status"], "governing_dc_ratio": r4["governing_dc_ratio"], "review_status": r4["review_status"]}),
        ],
        final, {"mode": mode, "span": span, "h": h, "fz": fz},
    )


def generate_dataset(total: int = 1600, out_dir: Path = ROOT / "training" / "data", seed: int = 20261215) -> dict[str, Any]:
    out_dir.mkdir(parents=True, exist_ok=True)
    rng = random.Random(seed)
    srv = AtomicStructuralMCPServer()
    eval_sigs = _benchmark_signatures()

    # Category mix: balanced across all tools + 60 3D multi-turn traces (fast & rich)
    n_3d = min(60, max(20, total // 25))
    n_comp = total - n_3d
    gens = [_gen_wind, _gen_seismic, _gen_steel, _gen_rc, _gen_base_plate, _gen_footing]

    traces: list[dict[str, Any]] = []
    seen_sigs: set[str] = set()
    i = 0
    while len(traces) < n_comp:
        fn = gens[i % len(gens)]
        tr = fn(rng, srv, i)
        i += 1
        if tr["input_sig"] in eval_sigs or tr["input_sig"] in seen_sigs:
            continue
        seen_sigs.add(tr["input_sig"])
        traces.append(tr)

    for j in range(n_3d):
        tr = _gen_3d_self_correction_or_trap(rng, j)
        if tr["input_sig"] not in eval_sigs:
            traces.append(tr)

    rng.shuffle(traces)
    n_val = max(1, int(0.10 * len(traces)))
    val_set = traces[:n_val]
    train_set = traces[n_val:]

    for fname, subset in (("train.jsonl", train_set), ("val.jsonl", val_set)):
        with (out_dir / fname).open("w", encoding="utf-8") as fp:
            for rec in subset:
                fp.write(json.dumps(rec, ensure_ascii=False) + "\n")

    cat_counts: dict[str, int] = {}
    for rec in traces:
        cat_counts[rec["category"]] = cat_counts.get(rec["category"], 0) + 1

    meta = {
        "total": len(traces),
        "train": len(train_set),
        "val": len(val_set),
        "seed": seed,
        "eval_benchmark_overlap": 0,
        "category_counts": dict(sorted(cat_counts.items())),
    }
    (out_dir / "dataset_stats.json").write_text(json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8")
    return meta


if __name__ == "__main__":
    stats = generate_dataset(total=1600)
    print(json.dumps(stats, indent=2))
