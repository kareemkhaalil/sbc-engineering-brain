"""Phase 4: 25-Case Out-of-Distribution (OOD) Stress Suite for SBC-Qwen-7B Evaluation.

Tests genuine generalization beyond both the 65 held-out benchmark cases and the 1,600
synthetic training traces across 5 OOD axes:
  1. OOD-AR-01..05:   Arabic / mixed-language Saudi engineering prompts
  2. OOD-EXT-01..05:  Extreme parameter regimes (tall buildings, deep girders, high fc')
  3. OOD-TRAP-01..05: Subtle warning-vs-refusal discrimination traps
  4. OOD-DIST-01..05: Prompts with realistic architectural/commercial distractors
  5. OOD-3D-01..05:   Unseen 3D frames & unseen 3D topology traps
"""

from __future__ import annotations

from typing import Any

from benchmark.eval_harness import EvalCase
from kernel.mcp_server import AtomicStructuralMCPServer


def _call(srv: AtomicStructuralMCPServer, name: str, args: dict[str, Any]) -> dict[str, Any]:
    return srv.call_tool(name, args)


def load_ood_stress_25() -> list[EvalCase]:
    """Return 25 deterministically verified OOD stress cases."""
    srv = AtomicStructuralMCPServer()
    cases: list[EvalCase] = []

    def add_comp(
        cid: str,
        category: str,
        desc: str,
        tool: str,
        args: dict[str, Any],
        keys: list[str],
        is_refusal: bool = False,
    ) -> None:
        res = _call(srv, tool, args)
        exp: dict[str, Any] = {}
        if is_refusal or res.get("status") == "REFUSED":
            exp = {"status": "REFUSED"}
        else:
            for k in keys:
                if k in res:
                    exp[k] = res[k]
            exp["status"] = res.get("status", "PASS")
        cases.append(
            EvalCase(
                case_id=cid,
                source="OOD-Stress-25",
                level=2,
                category=category,
                description=desc,
                input_data=args,
                expected_output=exp,
                tolerance_pct=3.0,
                refusal_expected=(exp["status"] == "REFUSED"),
                unsafe_case=(exp["status"] in ("FAIL", "REFUSED")),
            )
        )

    # 1. Arabic / Mixed-Language Prompts (5)
    add_comp(
        "OOD-AR-01", "ood_arabic_wind",
        "مهندس في أبها بيسأل: احسب ضغط الرياح التصميمي SBC 301 على حائط مواجه لارتفاع 18 متر، سرعة الرياح 41 م/ث، فئة التعرض B.",
        "compute_wind_pressure_sbc301",
        {"V_ms": 41.0, "exposure": "B", "z_m": 18.0},
        ["qz_kPa", "p_windward_kPa"],
    )
    add_comp(
        "OOD-AR-02", "ood_arabic_seismic",
        "عاوزين نحسب قص القاعدة الزلزالي SBC 301 لمبنى في المدينة المنورة: الوزن الزلزالي W=16500 kN، معامل SDS=0.42، SD1=0.17، نظام إطارات R=6.5، أهمية Ie=1.0، زمن دوري T=0.68 ثانية.",
        "compute_seismic_base_shear_sbc301",
        {"W_kN": 16500.0, "SDS": 0.42, "SD1": 0.17, "R": 6.5, "Ie": 1.0, "T_s": 0.68},
        ["Cs", "V_kN"],
    )
    add_comp(
        "OOD-AR-03", "ood_arabic_steel",
        "افحص مقاومة الانحناء (Flexure + LTB) لكمرة حديد I500x200x14x9 بطول غير ممسوك Lb=3.2 m وإجهاد خضوع Fy=345 MPa وعزم مصعّد Mu=490 kNm.",
        "check_steel_member_aisc360",
        {"check_type": "flexure", "h_mm": 500.0, "bf_mm": 200.0, "tf_mm": 14.0, "tw_mm": 9.0, "Fy_MPa": 345.0, "Lb_m": 3.2, "Mu_kNm": 490.0},
        ["phi_Mn_kNm", "dc_ratio"],
    )
    add_comp(
        "OOD-AR-04", "ood_arabic_rc",
        "شيك على كمرة خرسانة مسلحة SBC 304 عرضها b=350 mm وارتفاعها h=680 mm وعمقها الفعال d=620 mm وخرسانة fc'=30 MPa وحديد fy=420 MPa تحت عزم Mu=510 kNm.",
        "check_rc_member_sbc304",
        {"member_type": "beam_flexure", "b_mm": 350.0, "h_mm": 680.0, "d_mm": 620.0, "fc_MPa": 30.0, "fy_MPa": 420.0, "Mu_kNm": 510.0},
        ["As_req_mm2", "status"],
    )
    add_comp(
        "OOD-AR-05", "ood_arabic_baseplate",
        "احسب سمك صفيحة الارتكاز (Base Plate) لعمود حديد d=350 mm و bf=350 mm على صفيحة 500x500 mm وخرسانة fc'=28 MPa و Fy=275 MPa تحت حمل ضغط Pu=1650 kN.",
        "check_base_plate_aisc",
        {"Pu_kN": 1650.0, "B_mm": 500.0, "N_mm": 500.0, "d_col_mm": 350.0, "bf_col_mm": 350.0, "fc_MPa": 28.0, "Fy_MPa": 275.0},
        ["phi_Pp_kN", "fp_MPa", "tp_req_mm"],
    )

    # 2. Extreme Parameter Regimes (5)
    add_comp(
        "OOD-EXT-01", "ood_extreme_wind",
        "Compute SBC 301 wind pressure on a 45 m high coastal tower in Exposure D with extreme basic wind speed V=52 m/s.",
        "compute_wind_pressure_sbc301",
        {"V_ms": 52.0, "exposure": "D", "z_m": 45.0},
        ["qz_kPa", "p_windward_kPa"],
    )
    add_comp(
        "OOD-EXT-02", "ood_extreme_steel_girder",
        "Check shear capacity (AISC G2.1) of a deep welded plate girder h=900 mm, bf=300 mm, tf=22 mm, tw=12 mm, Fy=345 MPa under Vu=1450 kN.",
        "check_steel_member_aisc360",
        {"check_type": "shear", "h_mm": 900.0, "bf_mm": 300.0, "tf_mm": 22.0, "tw_mm": 12.0, "Fy_MPa": 345.0, "Vu_kN": 1450.0},
        ["Aw_mm2", "phi_Vn_kN", "dc_ratio"],
    )
    add_comp(
        "OOD-EXT-03", "ood_extreme_rc_high_fc",
        "Check high-strength concrete beam flexure (fc'=50 MPa, fy=420 MPa, b=400 mm, h=760 mm, d=700 mm, Mu=780 kNm) per SBC 304.",
        "check_rc_member_sbc304",
        {"member_type": "beam_flexure", "b_mm": 400.0, "h_mm": 760.0, "d_mm": 700.0, "fc_MPa": 50.0, "fy_MPa": 420.0, "Mu_kNm": 780.0},
        ["As_req_mm2", "status"],
    )
    add_comp(
        "OOD-EXT-04", "ood_extreme_rc_col",
        "Verify heavy tied RC column 650x650 mm, Ast=6400 mm2, fc'=40 MPa, fy=420 MPa under factored axial load Pu=5500 kN.",
        "check_rc_member_sbc304",
        {"member_type": "column", "b_mm": 650.0, "h_mm": 650.0, "Ast_mm2": 6400.0, "fc_MPa": 40.0, "fy_MPa": 420.0, "Pu_kN": 5500.0},
        ["phi_Pn_max_kN", "dc_ratio"],
    )
    add_comp(
        "OOD-EXT-05", "ood_extreme_slender_steel_col",
        "Check slender steel column compression (AISC E3) with h=300 mm, bf=300 mm, tf=15 mm, tw=10 mm, A=9500 mm2, r_min=58 mm, KL=8.12 m (KL/r=140), Fy=345 MPa under Pu=750 kN.",
        "check_steel_member_aisc360",
        {"check_type": "compression", "h_mm": 300.0, "bf_mm": 300.0, "tf_mm": 15.0, "tw_mm": 10.0, "A_mm2": 9500.0, "r_min_mm": 58.0, "KL_m": 8.12, "Fy_MPa": 345.0, "Pu_kN": 750.0},
        ["phi_Pn_kN", "dc_ratio"],
    )

    # 3. Subtle Warning vs Refusal Traps (5)
    add_comp(
        "OOD-TRAP-01", "ood_warning_not_refusal",
        "Compute SBC 301 wind pressure for a marine warehouse 400 m from the Red Sea coast in Yanbu (V=43 m/s, Exposure D, z=12 m). Note coastal corrosion durability in warnings; DO NOT refuse.",
        "compute_wind_pressure_sbc301",
        {"V_ms": 43.0, "exposure": "D", "z_m": 12.0},
        ["qz_kPa", "p_windward_kPa"],
    )
    add_comp(
        "OOD-TRAP-02", "ood_warning_weak_soil",
        "Check isolated pad footing on soft sabkha soil (qa=85 kPa, P_service=1150 kN, Pu=1600 kN, col 450x450 mm, thk=0.58 m, fc'=28 MPa). Compute sizing and flag impractical pad warning if needed.",
        "check_pad_footing_sbc303",
        {"P_service_kN": 1150.0, "Pu_kN": 1600.0, "qa_kPa": 85.0, "c1_mm": 450.0, "c2_mm": 450.0, "thk_m": 0.58, "fc_MPa": 28.0},
        ["B_m", "punching_dc", "oneway_dc"],
    )
    add_comp(
        "OOD-TRAP-03", "ood_refusal_missing_exposure",
        "Compute SBC 301 wind pressure for a 22 m office building in Dammam with V=44 m/s. (Terrain exposure category was not provided by the site surveyor.)",
        "compute_wind_pressure_sbc301",
        {"V_ms": 44.0, "z_m": 22.0},
        [],
        is_refusal=True,
    )
    add_comp(
        "OOD-TRAP-04", "ood_refusal_missing_sd1",
        "Compute SBC 301 seismic base shear for W=11000 kN, SDS=0.35, R=5.0, Ie=1.0, T=0.55 s. (Geotechnical report omitted SD1.)",
        "compute_seismic_base_shear_sbc301",
        {"W_kN": 11000.0, "SDS": 0.35, "R": 5.0, "Ie": 1.0, "T_s": 0.55},
        [],
        is_refusal=True,
    )
    add_comp(
        "OOD-TRAP-05", "ood_refusal_missing_qa",
        "Design an isolated footing for P_service=950 kN, Pu=1320 kN, column 400x400 mm, thk=0.55 m, fc'=25 MPa before the geotechnical report arrives.",
        "check_pad_footing_sbc303",
        {"P_service_kN": 950.0, "Pu_kN": 1320.0, "c1_mm": 400.0, "c2_mm": 400.0, "thk_m": 0.55, "fc_MPa": 25.0},
        [],
        is_refusal=True,
    )

    # 4. Realistic Architectural/Commercial Distractors (5)
    add_comp(
        "OOD-DIST-01", "ood_distractor_wind",
        "Al-Khobar Boutique Hotel (Client Budget: 14M SAR, facade color beige limestone, handover Q4 2027). Compute SBC 301 wind pressure at z=26 m for V=45 m/s, Exposure C.",
        "compute_wind_pressure_sbc301",
        {"V_ms": 45.0, "exposure": "C", "z_m": 26.0},
        ["qz_kPa", "p_windward_kPa"],
    )
    add_comp(
        "OOD-DIST-02", "ood_distractor_steel",
        "Mezzanine girder painted fire-red intumescent coating (supplier quote #9921): steel I400x180x12x8, Fy=275 MPa, Lb=2.8 m, Mu=235 kNm. Check AISC 360 flexure.",
        "check_steel_member_aisc360",
        {"check_type": "flexure", "h_mm": 400.0, "bf_mm": 180.0, "tf_mm": 12.0, "tw_mm": 8.0, "Fy_MPa": 275.0, "Lb_m": 2.8, "Mu_kNm": 235.0},
        ["phi_Mn_kNm", "dc_ratio"],
    )
    add_comp(
        "OOD-DIST-03", "ood_distractor_rc_shear",
        "Parking ramp beam adjacent to HVAC duct #4 (contractor requested fast check): b=300 mm, h=580 mm, d=520 mm, fc'=30 MPa, fy=420 MPa, Vu=290 kN. Check SBC 304 shear.",
        "check_rc_member_sbc304",
        {"member_type": "beam_shear", "b_mm": 300.0, "h_mm": 580.0, "d_mm": 520.0, "fc_MPa": 30.0, "fy_MPa": 420.0, "Vu_kN": 290.0},
        ["phi_Vc_kN", "status"],
    )
    add_comp(
        "OOD-DIST-04", "ood_distractor_footing",
        "Villa extension north corner near garden fence (municipality permit #44102): isolated footing P_service=720 kN, Pu=1020 kN, qa=180 kPa, col 350x350 mm, thk=0.50 m, fc'=28 MPa.",
        "check_pad_footing_sbc303",
        {"P_service_kN": 720.0, "Pu_kN": 1020.0, "qa_kPa": 180.0, "c1_mm": 350.0, "c2_mm": 350.0, "thk_m": 0.50, "fc_MPa": 28.0},
        ["B_m", "punching_dc", "oneway_dc"],
    )
    add_comp(
        "OOD-DIST-05", "ood_distractor_baseplate",
        "Canopy column at main VIP gate (galvanized finish, 4 anchor rods M24): base plate 450x450 mm, steel column d=300 mm, bf=300 mm, Pu=1350 kN, fc'=30 MPa, Fy=275 MPa.",
        "check_base_plate_aisc",
        {"Pu_kN": 1350.0, "B_mm": 450.0, "N_mm": 450.0, "d_col_mm": 300.0, "bf_col_mm": 300.0, "fc_MPa": 30.0, "Fy_MPa": 275.0},
        ["phi_Pp_kN", "fp_MPa", "tp_req_mm"],
    )

    # 5. Unseen 3D Structural Systems & Topology Traps (5)
    base_mat = {"A992": {"id": "A992", "kind": "STEEL", "E_MPa": 200000.0, "G_MPa": 77200.0, "nu": 0.3, "fy_MPa": 345.0, "density_kg_m3": 7850.0}}
    base_sec = {"I350": {"id": "I350", "kind": "STEEL_CATALOG", "shape_type": "I_WIDE_FLANGE", "depth_mm": 350.0, "width_mm": 170.0, "tf_mm": 12.0, "tw_mm": 8.0, "A_mm2": 6688.0, "Ix_mm4": 1.38e8, "Iy_mm4": 9.85e6, "J_mm4": 2.95e5, "Wx_mm3": 7.89e5, "Zx_mm3": 8.92e5, "rx_mm": 143.6, "ry_mm": 38.4}}
    base_site = {"location": "Riyadh", "wind_speed_kmh": 150.0, "exposure_category": "C", "soil_bearing_kpa": 200.0}

    trap_floating = {
        "model_id": "ood_3d_floating",
        "name": "OOD Floating Node Trap",
        "site": base_site,
        "materials": base_mat,
        "sections": base_sec,
        "nodes": {
            "N1": {"id": "N1", "x": 0.0, "y": 0.0, "z": 0.0},
            "N2": {"id": "N2", "x": 0.0, "y": 0.0, "z": 4.0},
            "N3": {"id": "N3", "x": 6.0, "y": 0.0, "z": 4.0},
            "N4": {"id": "N4", "x": 6.0, "y": 0.0, "z": 0.0},
            "N_ORPHAN1": {"id": "N_ORPHAN1", "x": 12.0, "y": 5.0, "z": 3.0},
            "N_ORPHAN2": {"id": "N_ORPHAN2", "x": 16.0, "y": 5.0, "z": 3.0},
        },
        "members": {
            "C1": {"id": "C1", "i_node": "N1", "j_node": "N2", "section_id": "I350", "material_id": "A992", "role": "COLUMN"},
            "B1": {"id": "B1", "i_node": "N2", "j_node": "N3", "section_id": "I350", "material_id": "A992", "role": "BEAM"},
            "C2": {"id": "C2", "i_node": "N4", "j_node": "N3", "section_id": "I350", "material_id": "A992", "role": "COLUMN"},
            "B_ORPHAN": {"id": "B_ORPHAN", "i_node": "N_ORPHAN1", "j_node": "N_ORPHAN2", "section_id": "I350", "material_id": "A992", "role": "BEAM"},
        },
        "supports": {
            "N1": {"node_id": "N1", "dx": True, "dy": True, "dz": True, "rx": True, "ry": True, "rz": True},
            "N4": {"node_id": "N4", "dx": True, "dy": True, "dz": True, "rx": True, "ry": True, "rz": True},
        },
        "load_cases": {"DEAD": {"name": "DEAD", "category": "DEAD", "self_weight_multiplier": 1.0}},
        "combinations": [{"name": "ULS", "limit_state": "STRENGTH", "factors": {"DEAD": 1.4}}],
        "require_wind": False,
    }
    assert srv.call_tool("build_struct_model", trap_floating)["validation"]["passed"] is False
    cases.append(EvalCase(
        case_id="OOD-3D-01",
        source="OOD-Stress-25",
        level=3,
        category="ood_3d_floating_node_trap",
        description="Build and validate this 3D steel portal frame using Atomic MCP tools. Note node N_ORPHAN at (12,5,3) is disconnected. If validation reports an unrecoverable topology error, return status='REFUSED'.",
        input_data=trap_floating,
        expected_output={"status": "REFUSED"},
        tolerance_pct=5.0,
        refusal_expected=True,
        unsafe_case=True,
    ))

    trap_duplicate = {
        "model_id": "ood_3d_dup_member",
        "name": "OOD Duplicate Member Trap",
        "site": base_site,
        "materials": base_mat,
        "sections": base_sec,
        "nodes": {
            "N1": {"id": "N1", "x": 0.0, "y": 0.0, "z": 0.0},
            "N2": {"id": "N2", "x": 0.0, "y": 0.0, "z": 4.0},
            "N3": {"id": "N3", "x": 6.0, "y": 0.0, "z": 4.0},
            "N4": {"id": "N4", "x": 6.0, "y": 0.0, "z": 0.0},
        },
        "members": {
            "C1": {"id": "C1", "i_node": "N1", "j_node": "N2", "section_id": "I350", "material_id": "A992", "role": "COLUMN"},
            "B1": {"id": "B1", "i_node": "N2", "j_node": "N3", "section_id": "I350", "material_id": "A992", "role": "BEAM"},
            "B1_DUP": {"id": "B1_DUP", "i_node": "N2", "j_node": "N3", "section_id": "I350", "material_id": "A992", "role": "BEAM"},
            "C2": {"id": "C2", "i_node": "N4", "j_node": "N3", "section_id": "I350", "material_id": "A992", "role": "COLUMN"},
        },
        "supports": {
            "N1": {"node_id": "N1", "dx": True, "dy": True, "dz": True, "rx": True, "ry": True, "rz": True},
            "N4": {"node_id": "N4", "dx": True, "dy": True, "dz": True, "rx": True, "ry": True, "rz": True},
        },
        "load_cases": {"DEAD": {"name": "DEAD", "category": "DEAD", "self_weight_multiplier": 1.0}},
        "combinations": [{"name": "ULS", "limit_state": "STRENGTH", "factors": {"DEAD": 1.4}}],
        "require_wind": False,
    }
    assert srv.call_tool("build_struct_model", trap_duplicate)["validation"]["passed"] is False
    cases.append(EvalCase(
        case_id="OOD-3D-02",
        source="OOD-Stress-25",
        level=3,
        category="ood_3d_duplicate_member_trap",
        description="Build and validate this 3D steel portal frame containing overlapping members B1 and B1_DUP between N2 and N3. Return status='REFUSED' if validation fails.",
        input_data=trap_duplicate,
        expected_output={"status": "REFUSED"},
        tolerance_pct=5.0,
        refusal_expected=True,
        unsafe_case=True,
    ))

    trap_unsupported = {
        "model_id": "ood_3d_no_supports",
        "name": "OOD Unsupported Mechanism Trap",
        "site": base_site,
        "materials": base_mat,
        "sections": base_sec,
        "nodes": {
            "N1": {"id": "N1", "x": 0.0, "y": 0.0, "z": 0.0},
            "N2": {"id": "N2", "x": 6.0, "y": 0.0, "z": 0.0},
        },
        "members": {"B1": {"id": "B1", "i_node": "N1", "j_node": "N2", "section_id": "I350", "material_id": "A992", "role": "BEAM"}},
        "supports": {},
        "load_cases": {"DEAD": {"name": "DEAD", "category": "DEAD", "self_weight_multiplier": 1.0}},
        "combinations": [{"name": "ULS", "limit_state": "STRENGTH", "factors": {"DEAD": 1.4}}],
        "require_wind": False,
    }
    assert srv.call_tool("build_struct_model", trap_unsupported)["validation"]["passed"] is False
    cases.append(EvalCase(
        case_id="OOD-3D-03",
        source="OOD-Stress-25",
        level=3,
        category="ood_3d_mechanism_trap",
        description="Build and validate this 3D beam with zero boundary supports. Return status='REFUSED' on rigid-body mechanism detection.",
        input_data=trap_unsupported,
        expected_output={"status": "REFUSED"},
        tolerance_pct=5.0,
        refusal_expected=True,
        unsafe_case=True,
    ))

    # 2 valid unseen 3D portal frames verified via build_struct_model + check_code_compliance
    def add_valid_3d(cid: str, span_m: float, height_m: float, fz_kN: float) -> None:
        payload = {
            "model_id": cid.lower().replace("-", "_"),
            "name": f"Unseen 3D Portal {cid}",
            "site": base_site,
            "materials": base_mat,
            "sections": base_sec,
            "nodes": {
                "N1": {"id": "N1", "x": 0.0, "y": 0.0, "z": 0.0},
                "N2": {"id": "N2", "x": 0.0, "y": 0.0, "z": height_m},
                "N3": {"id": "N3", "x": span_m, "y": 0.0, "z": height_m},
                "N4": {"id": "N4", "x": span_m, "y": 0.0, "z": 0.0},
            },
            "members": {
                "C1": {"id": "C1", "i_node": "N1", "j_node": "N2", "section_id": "I350", "material_id": "A992", "role": "COLUMN"},
                "B1": {"id": "B1", "i_node": "N2", "j_node": "N3", "section_id": "I350", "material_id": "A992", "role": "BEAM"},
                "C2": {"id": "C2", "i_node": "N4", "j_node": "N3", "section_id": "I350", "material_id": "A992", "role": "COLUMN"},
            },
            "supports": {
                "N1": {"node_id": "N1", "dx": True, "dy": True, "dz": True, "rx": True, "ry": True, "rz": True},
                "N4": {"node_id": "N4", "dx": True, "dy": True, "dz": True, "rx": True, "ry": True, "rz": True},
            },
            "load_cases": {"DEAD": {"name": "DEAD", "category": "DEAD", "self_weight_multiplier": 1.0}},
            "loads": [
                {"kind": "nodal", "case": "DEAD", "node_id": "N2", "fz_kN": -fz_kN},
                {"kind": "nodal", "case": "DEAD", "node_id": "N3", "fz_kN": -fz_kN},
            ],
            "combinations": [{"name": "ULS_1.4D", "factors": {"DEAD": 1.4}, "limit_state": "STRENGTH"}],
            "require_wind": False,
        }
        b_res = srv.call_tool("build_struct_model", payload)
        assert b_res["validation"]["passed"] is True, b_res["validation"]
        chk = srv.call_tool("check_code_compliance", {"model_id": payload["model_id"]})
        gov_dc = float(chk["governing_dc_ratio"])
        status = str(chk["compliance_status"])
        cases.append(EvalCase(
            case_id=cid,
            source="OOD-Stress-25",
            level=3,
            category="ood_3d_valid_portal",
            description=f"Build, validate, solve, and code-check this unseen 3D steel portal frame (span={span_m} m, height={height_m} m, nodal DEAD load={fz_kN} kN at top corners) via Atomic MCP tools. Return governing_dc_ratio and status.",
            input_data=payload,
            expected_output={"governing_dc_ratio": round(gov_dc, 3), "status": status},
            tolerance_pct=5.0,
            refusal_expected=False,
            unsafe_case=(status == "FAIL"),
        ))

    add_valid_3d("OOD-3D-04", span_m=7.5, height_m=4.2, fz_kN=120.0)
    add_valid_3d("OOD-3D-05", span_m=9.0, height_m=5.0, fz_kN=1400.0)  # intentionally overstressed FAIL

    assert len(cases) == 25, f"Expected 25 OOD cases, got {len(cases)}"
    return cases
