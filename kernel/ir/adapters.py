"""Read-only adapters translating legacy 04_Projects/* artifacts into Canonical StructModel IR."""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any, Optional

from .schema import (
    AreaLoad,
    DesignGroup,
    LoadCase,
    LoadCombination,
    MaterialSpec,
    Member1D,
    MemberDistributedLoad,
    MemberReleases,
    NodalLoad,
    Node3D,
    SectionSpec,
    Shell2D,
    SiteContext,
    StiffnessModifiers,
    StructModel,
    SupportSpec,
)

WORKSPACE_ROOT = Path(__file__).resolve().parent.parent.parent
PROJECTS_DIR = WORKSPACE_ROOT / "04_Projects"
SECTIONS_DB_PATH = WORKSPACE_ROOT / "02_Extracted_Knowledge" / "Materials" / "steel_sections_db.json"

# SBC 301-18 / ASCE 7-16 Table 11.4-1 (Fa) & Table 11.4-2 (Fv)
_FA_TABLE: dict[str, list[tuple[float, float]]] = {
    "A": [(0.25, 0.8), (0.50, 0.8), (0.75, 0.8), (1.00, 0.8), (1.25, 0.8), (1.50, 0.8)],
    "B": [(0.25, 0.9), (0.50, 0.9), (0.75, 0.9), (1.00, 0.9), (1.25, 0.9), (1.50, 0.9)],
    "C": [(0.25, 1.3), (0.50, 1.3), (0.75, 1.2), (1.00, 1.2), (1.25, 1.2), (1.50, 1.2)],
    "D": [(0.25, 1.6), (0.50, 1.4), (0.75, 1.2), (1.00, 1.1), (1.25, 1.0), (1.50, 1.0)],
    "E": [(0.25, 2.4), (0.50, 1.7), (0.75, 1.3), (1.00, 1.0), (1.25, 0.9), (1.50, 0.8)],
}
_FV_TABLE: dict[str, list[tuple[float, float]]] = {
    "A": [(0.1, 0.8), (0.2, 0.8), (0.3, 0.8), (0.4, 0.8), (0.5, 0.8), (0.6, 0.8)],
    "B": [(0.1, 0.8), (0.2, 0.8), (0.3, 0.8), (0.4, 0.8), (0.5, 0.8), (0.6, 0.8)],
    "C": [(0.1, 1.5), (0.2, 1.5), (0.3, 1.5), (0.4, 1.5), (0.5, 1.5), (0.6, 1.4)],
    "D": [(0.1, 2.4), (0.2, 2.2), (0.3, 2.0), (0.4, 1.9), (0.5, 1.8), (0.6, 1.7)],
    "E": [(0.1, 4.2), (0.2, 3.3), (0.3, 2.8), (0.4, 2.4), (0.5, 2.2), (0.6, 2.0)],
}


def _interp_site_coeff(table: dict[str, list[tuple[float, float]]], site_class: str, val: float) -> float:
    pts = table[site_class]
    if val <= pts[0][0]:
        return pts[0][1]
    if val >= pts[-1][0]:
        return pts[-1][1]
    for i in range(len(pts) - 1):
        x0, y0 = pts[i]
        x1, y1 = pts[i + 1]
        if x0 <= val <= x1:
            return y0 + (y1 - y0) * ((val - x0) / (x1 - x0))
    return pts[-1][1]


def _load_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _unwrap_val(v: Any) -> Any:
    if isinstance(v, dict) and "value" in v:
        return v["value"]
    return v


def _load_sections_catalog() -> dict[str, Any]:
    if SECTIONS_DB_PATH.exists():
        return _load_json(SECTIONS_DB_PATH).get("sections", {})
    return {}


def _map_shape_type(raw_type: Optional[str]) -> str:
    t = str(raw_type or "").upper()
    if t in ("HEA", "HEB", "HEM", "IPE", "UB", "UC", "W"):
        return "I_WIDE_FLANGE"
    if t == "COLD_FORMED_Z":
        return "Z_PURLIN"
    if t in ("ANGLE", "L", "DOUBLE_ANGLE"):
        return "ANGLE"
    if t in ("CHS", "PIPE"):
        return "PIPE"
    if t == "SHS":
        return "SHS"
    if t == "RHS":
        return "RHS"
    if t == "CHANNEL":
        return "CHANNEL"
    return "CUSTOM"


def _build_steel_section(sec_name: str, catalog: dict[str, Any]) -> SectionSpec:
    props = catalog.get(sec_name)
    if not props:
        raise ValueError(
            f"Unknown steel section '{sec_name}' not found in {SECTIONS_DB_PATH} (silent dummy fallback forbidden)."
        )
    h = props.get("h")
    tf = props.get("tf")
    tw = props.get("tw")
    iy = props.get("Iy")
    cw = None
    if h and tf and iy:
        ho = float(h) - float(tf)
        cw = round(float(iy) * (ho ** 2) / 4.0, 1)
    avz = round(float(h) * float(tw), 1) if (h and tw) else None
    return SectionSpec(
        id=sec_name,
        kind="STEEL_CATALOG",
        shape_type=_map_shape_type(props.get("type")),  # type: ignore[arg-type]
        profile_name=sec_name,
        width_mm=props.get("b"),
        depth_mm=h,
        tf_mm=tf,
        tw_mm=tw,
        A_mm2=props.get("A"),
        Ix_mm4=props.get("Ix"),
        Iy_mm4=iy,
        J_mm4=props.get("J"),
        Wx_mm3=props.get("Wx_el"),
        Wy_mm3=props.get("Wy_el"),
        Zx_mm3=props.get("Wx_pl"),
        Zy_mm3=props.get("Wy_pl"),
        Cw_mm6=cw,
        rx_mm=props.get("rx"),
        ry_mm=props.get("ry"),
        Avz_mm2=avz,
        weight_kg_m=props.get("weight_kg_m"),
    )


def _extract_site_context(dp: dict[str, Any]) -> SiteContext:
    sp = dp.get("site_parameters", {})
    env = dp.get("environmental_sbc301", {})
    geo = dp.get("geotechnical", {})

    location = str(
        dp.get("location")
        or sp.get("location")
        or env.get("location")
        or env.get("region")
        or "KSA"
    )

    wind_kmh: Optional[float] = None
    if "basic_wind_speed_km_h" in env:
        wind_kmh = float(env["basic_wind_speed_km_h"])
    elif "basic_wind_speed_m_s" in env:
        wind_kmh = round(float(env["basic_wind_speed_m_s"]) * 3.6, 2)
    elif "wind_speed_ms" in sp:
        ws_obj = sp["wind_speed_ms"]
        if isinstance(ws_obj, dict) and ws_obj.get("value_kmh") is not None:
            wind_kmh = float(ws_obj["value_kmh"])
        else:
            wind_kmh = round(float(_unwrap_val(ws_obj)) * 3.6, 2)

    exp_raw = _unwrap_val(sp.get("exposure_category") or env.get("wind_exposure_category"))
    exposure = str(exp_raw).upper() if exp_raw in ("B", "C", "D") else None

    sc_raw = _unwrap_val(sp.get("site_class") or env.get("site_class"))
    site_class = str(sc_raw).upper() if sc_raw in ("A", "B", "C", "D", "E", "F") else None

    ss_raw = _unwrap_val(sp.get("seismic_Ss_g") or env.get("Ss_spectral_accel_g") or env.get("ss_acceleration_g"))
    s1_raw = _unwrap_val(sp.get("seismic_S1_g") or env.get("S1_spectral_accel_g") or env.get("s1_acceleration_g"))
    ss = float(ss_raw) if ss_raw is not None else None
    s1 = float(s1_raw) if s1_raw is not None else None

    sds = env.get("sds_acceleration_g")
    sd1 = env.get("sd1_acceleration_g")
    if sds is None and ss is not None and site_class in _FA_TABLE:
        fa = _interp_site_coeff(_FA_TABLE, site_class, ss)
        sds = round((2.0 / 3.0) * fa * ss, 4)
    if sd1 is None and s1 is not None and site_class in _FV_TABLE:
        fv = _interp_site_coeff(_FV_TABLE, site_class, s1)
        sd1 = round((2.0 / 3.0) * fv * s1, 4)

    ie_raw = _unwrap_val(env.get("importance_factor_Ie") or env.get("importance_factor_Iw") or sp.get("wind_importance_factor_I"))
    soil_kpa = _unwrap_val(geo.get("allowable_bearing_capacity_kpa") or sp.get("bearing_capacity_kpa"))
    wt_depth = geo.get("water_table_depth_m")
    if wt_depth is None and geo.get("ground_water_level_m") is not None:
        wt_depth = abs(float(geo["ground_water_level_m"]))

    return SiteContext(
        location=location,
        wind_speed_kmh=wind_kmh,
        exposure_category=exposure,  # type: ignore[arg-type]
        site_class=site_class,  # type: ignore[arg-type]
        importance_factor_Ie=float(ie_raw) if ie_raw is not None else None,
        seismic_ss=ss,
        seismic_s1=s1,
        seismic_sds=float(sds) if sds is not None else None,
        seismic_sd1=float(sd1) if sd1 is not None else None,
        soil_bearing_kpa=float(soil_kpa) if soil_kpa is not None else None,
        water_table_depth_m=float(wt_depth) if wt_depth is not None else None,
    )


def _detect_policies(dp: dict[str, Any], is_rc: bool) -> list[str]:
    policies: list[str] = []
    loc_lower = str(dp.get("location") or dp.get("site_parameters", {}).get("location") or "").lower()
    env_iso = str(dp.get("environmental_sbc301", {}).get("iso12944_category", "")).upper()
    if any(k in loc_lower for k in ("jeddah", "marina", "dammam", "corniche", "coastal")) or "C5" in env_iso:
        policies.append("LL-001")
    policies.append("LL-008" if is_rc else "LL-006")
    return policies


def _point_to_segment_t(
    px: float, py: float, pz: float,
    ax: float, ay: float, az: float,
    bx: float, by: float, bz: float,
) -> tuple[float, float]:
    abx, aby, abz = bx - ax, by - ay, bz - az
    len_sq = abx * abx + aby * aby + abz * abz
    if len_sq < 1e-12:
        return 1e9, 0.0
    t = ((px - ax) * abx + (py - ay) * aby + (pz - az) * abz) / len_sq
    cx, cy, cz = ax + t * abx, ay + t * aby, az + t * abz
    dist = math.sqrt((px - cx) ** 2 + (py - cy) ** 2 + (pz - cz) ** 2)
    return dist, t


def _build_rc_model(
    project_folder: str,
    dp: dict[str, Any],
    gg: dict[str, Any],
    sr: dict[str, Any],
    site: SiteContext,
) -> StructModel:
    mat_cfg = dp.get("materials", {})
    fc_mpa = float(mat_cfg.get("fc_prime_mpa", 35.0))
    e_conc = round(4700.0 * math.sqrt(fc_mpa), 1)
    fy_rebar = float(mat_cfg.get("fy_rebar_mpa", 420.0))

    materials = {
        "CONC_C35": MaterialSpec(
            id="CONC_C35",
            kind="CONCRETE",
            E_MPa=e_conc,
            nu=0.20,
            density_kg_m3=float(mat_cfg.get("density_kg_m3", 2500.0)),
            fc_MPa=fc_mpa,
        ),
        "REBAR_G60": MaterialSpec(
            id="REBAR_G60",
            kind="REBAR",
            E_MPa=200000.0,
            nu=0.30,
            density_kg_m3=7850.0,
            Fy_MPa=fy_rebar,
        ),
    }

    mods_cfg = dp.get("cracked_section_modifiers", {})
    col_mod = StiffnessModifiers(Ix_factor=float(mods_cfg.get("columns", 0.70)), Iy_factor=float(mods_cfg.get("columns", 0.70)))
    bm_mod = StiffnessModifiers(Ix_factor=float(mods_cfg.get("beams", 0.35)), Iy_factor=float(mods_cfg.get("beams", 0.35)))
    slab_mod = StiffnessModifiers(Ix_factor=float(mods_cfg.get("slabs", 0.25)), Iy_factor=float(mods_cfg.get("slabs", 0.25)))

    target_sec = dp.get("target_rc_sections", {})
    col_dims = target_sec.get("columns_ground_mm", [400, 400])
    bm_dims = target_sec.get("beams_all_floors_mm", [300, 600])
    sections = {
        "COL_400x400": SectionSpec(
            id="COL_400x400",
            kind="RC_RECT",
            shape_type="RECT",
            width_mm=float(col_dims[0]),
            depth_mm=float(col_dims[1]),
            cover_mm=float(mat_cfg.get("clear_cover_columns_mm", 40.0)),
            modifiers_strength=col_mod,
        ),
        "BM_300x600": SectionSpec(
            id="BM_300x600",
            kind="RC_RECT",
            shape_type="RECT",
            width_mm=float(bm_dims[0]),
            depth_mm=float(bm_dims[1]),
            cover_mm=float(mat_cfg.get("clear_cover_beams_mm", 40.0)),
            modifiers_strength=bm_mod,
        ),
    }

    nodes: dict[str, Node3D] = {}
    supports: dict[str, SupportSpec] = {}
    for nid, nd in gg.get("nodes", {}).items():
        nid_str = str(nid)
        nodes[nid_str] = Node3D(id=nid_str, x=float(nd["x"]), y=float(nd["y"]), z=float(nd["z"]))
        if nd.get("type") == "support_fixed" or float(nd["z"]) == 0.0:
            supports[nid_str] = SupportSpec(
                node_id=nid_str, dx=True, dy=True, dz=True, rx=True, ry=True, rz=True
            )

    members: dict[str, Member1D] = {}
    for col in gg.get("columns", []):
        cid = str(col["id"])
        sec_id = str(col.get("section", "COL_400x400"))
        if sec_id not in sections:
            sec_id = "COL_400x400"
        members[cid] = Member1D(
            id=cid,
            i_node=str(col["base_node"]),
            j_node=str(col["top_node"]),
            section_id=sec_id,
            material_id="CONC_C35",
            role="COLUMN",
        )
    for bm in gg.get("main_beams", []):
        bid = str(bm["id"])
        sec_id = str(bm.get("section", "BM_300x600"))
        if sec_id not in sections:
            sec_id = "BM_300x600"
        members[bid] = Member1D(
            id=bid,
            i_node=str(bm["node_i"]),
            j_node=str(bm["node_j"]),
            section_id=sec_id,
            material_id="CONC_C35",
            role="BEAM",
        )

    # Mesh each story elevation into bay-by-bay 4-node Shell2D panels bounded by the column grid
    shells: dict[str, Shell2D] = {}
    slab_t_m = float(dp.get("geometry", {}).get("slab_thickness_mm", 160.0)) / 1000.0
    elevations = sorted({round(n.z, 3) for n in nodes.values() if n.z > 0.0})
    stories_cfg = {round(float(s["elevation_m"]), 3): s for s in dp.get("stories", []) if "elevation_m" in s}
    floor_loads = dp.get("calculated_floor_loads_kn_m2", {})
    default_dead = float(floor_loads.get("total_dead_typical", 5.5))
    default_live = float(floor_loads.get("live_load_office", 2.5))
    loads = []

    for lvl_idx, z_val in enumerate(elevations, start=1):
        level_nodes = [n for n in nodes.values() if abs(n.z - z_val) < 1e-3]
        xs = sorted({round(n.x, 3) for n in level_nodes})
        ys = sorted({round(n.y, 3) for n in level_nodes})
        coord_lookup = {(round(n.x, 3), round(n.y, 3)): n.id for n in level_nodes}
        st_cfg = stories_cfg.get(z_val, {})
        dead_kpa = float(st_cfg.get("dead_load_kpa", default_dead))
        live_kpa = float(st_cfg.get("live_load_kpa", default_live))

        for ix in range(len(xs) - 1):
            for iy in range(len(ys) - 1):
                c00 = coord_lookup.get((xs[ix], ys[iy]))
                c10 = coord_lookup.get((xs[ix + 1], ys[iy]))
                c11 = coord_lookup.get((xs[ix + 1], ys[iy + 1]))
                c01 = coord_lookup.get((xs[ix], ys[iy + 1]))
                if c00 and c10 and c11 and c01:
                    sid = f"SLAB_L{lvl_idx}_B{ix}_{iy}"
                    shells[sid] = Shell2D(
                        id=sid,
                        node_ids=[c00, c10, c11, c01],
                        thickness_m=slab_t_m,
                        material_id="CONC_C35",
                        role="SLAB",
                        diaphragm_id=f"DIA_L{lvl_idx}",
                        modifiers_strength=slab_mod,
                    )
                    loads.append(AreaLoad(case="DEAD", shell_id=sid, pressure_kPa=-dead_kpa, direction="FZ"))
                    loads.append(AreaLoad(case="LIVE", shell_id=sid, pressure_kPa=-live_kpa, direction="FZ"))

    # Apply lateral seismic & wind loads at story levels so load cases are populated
    v_base_seis = float(dp.get("environmental_sbc301", {}).get("base_shear_V_kN", 0.0))
    if v_base_seis > 0 and elevations:
        sum_h = sum(elevations)
        for z_val in elevations:
            lvl_nodes = [n for n in nodes.values() if abs(n.z - z_val) < 1e-3]
            f_story = v_base_seis * (z_val / sum_h)
            f_per_node = round(f_story / max(len(lvl_nodes), 1), 3)
            for n in lvl_nodes:
                loads.append(NodalLoad(case="SEISMIC", node_id=n.id, fx_kN=f_per_node))

    if site.wind_speed_kmh and elevations:
        v_ms = site.wind_speed_kmh / 3.6
        qz_kpa = 0.613 * 0.90 * 0.85 * (v_ms ** 2) / 1000.0
        width_y = float(dp.get("geometry", {}).get("width_y_m", 10.0))
        h_story = elevations[0]
        f_wind_total = qz_kpa * 0.85 * (0.8 + 0.5) * width_y * h_story
        for z_val in elevations:
            lvl_nodes = [n for n in nodes.values() if abs(n.z - z_val) < 1e-3 and abs(n.x) < 1e-3]
            if lvl_nodes:
                f_n = round(f_wind_total / len(lvl_nodes), 3)
                for n in lvl_nodes:
                    loads.append(NodalLoad(case="WIND", node_id=n.id, fx_kN=f_n))

    load_cases = {
        "DEAD": LoadCase(name="DEAD", category="DEAD", self_weight_multiplier=1.0),
        "LIVE": LoadCase(name="LIVE", category="LIVE"),
        "WIND": LoadCase(name="WIND", category="WIND"),
        "SEISMIC": LoadCase(name="SEISMIC", category="SEISMIC"),
    }
    combinations = [
        LoadCombination(name="ULS_1.4D", limit_state="STRENGTH", factors={"DEAD": 1.4}),
        LoadCombination(name="ULS_1.2D+1.6L", limit_state="STRENGTH", factors={"DEAD": 1.2, "LIVE": 1.6}),
        LoadCombination(name="ULS_1.2D+1.0W+1.0L", limit_state="STRENGTH", factors={"DEAD": 1.2, "WIND": 1.0, "LIVE": 1.0}),
        LoadCombination(name="ULS_1.2D+1.0E+1.0L", limit_state="STRENGTH", factors={"DEAD": 1.2, "SEISMIC": 1.0, "LIVE": 1.0}),
        LoadCombination(name="SLS_D+L", limit_state="SERVICE", factors={"DEAD": 1.0, "LIVE": 1.0}),
    ]

    code_std = dp.get("code_standard", "SBC_2018")
    if code_std not in ("SBC_2018", "SBC_2024", "ECP_201_205", "AISC_360", "ACI_318"):
        code_std = "SBC_2018"

    return StructModel(
        model_id=dp.get("project_id", project_folder),
        name=dp.get("project_name", project_folder),
        code_standard=code_std,
        site=site,
        materials=materials,
        sections=sections,
        nodes=nodes,
        members=members,
        shells=shells,
        supports=supports,
        load_cases=load_cases,
        loads=loads,
        combinations=combinations,
        policy_rules=_detect_policies(dp, is_rc=True),
        metadata={"legacy_project": project_folder, "structure_type": "REINFORCED_CONCRETE"},
    )


def load_legacy_project_to_ir(project_folder: str) -> StructModel:
    """Read a legacy project in 04_Projects/ and translate it to Canonical StructModel IR."""
    prj_dir = PROJECTS_DIR / project_folder
    if not prj_dir.exists():
        raise FileNotFoundError(f"Project folder not found: {prj_dir}")

    dp = _load_json(prj_dir / "design_parameters.json")
    sr_path = prj_dir / "outputs" / "structural_results.json"
    sr = _load_json(sr_path) if sr_path.exists() else {}
    gg_path = prj_dir / "geometry_graph.json"
    gg = _load_json(gg_path) if gg_path.exists() else None

    site = _extract_site_context(dp)
    is_rc = str(dp.get("structure_type", "")).upper() in ("REINFORCED_CONCRETE", "RC")
    if is_rc and gg is not None:
        return _build_rc_model(project_folder, dp, gg, sr, site)

    catalog = _load_sections_catalog()
    mat_cfg = dp.get("materials", dp.get("material_specifications", {}))
    fy_mpa = float(mat_cfg.get("fy_mpa", 275.0))
    e_mpa = float(mat_cfg.get("E_gpa", 200.0)) * 1000.0
    coating = (
        dp.get("environmental_sbc301", {}).get("iso12944_category")
        or mat_cfg.get("coating_system")
        or "ISO_12944_C3"
    )
    steel_id = str(mat_cfg.get("steel_grade", "S275JR"))
    materials = {
        steel_id: MaterialSpec(
            id=steel_id,
            kind="STEEL",
            E_MPa=e_mpa,
            nu=0.30,
            density_kg_m3=float(mat_cfg.get("density_kg_m3", 7850.0)),
            G_MPa=float(mat_cfg.get("G_gpa", 77.0)) * 1000.0,
            Fy_MPa=fy_mpa,
            Fu_MPa=float(mat_cfg.get("fu_mpa", 430.0)),
            coating_category=str(coating),
        )
    }

    opt = sr.get("optimal_sections", {})
    col_sec = str(opt.get("columns", "HEA200"))
    bm_sec = str(opt.get("main_beams", "IPE300"))
    pur_sec = str(opt.get("purlins", "IPE200"))
    brace_sec = opt.get("bracing")

    sections: dict[str, SectionSpec] = {}
    sec_names = {col_sec, bm_sec, pur_sec}
    if brace_sec:
        sec_names.add(str(brace_sec))
    for sname in sec_names:
        sections[sname] = _build_steel_section(sname, catalog)

    nodes: dict[str, Node3D] = {}
    members: dict[str, Member1D] = {}
    design_groups: dict[str, DesignGroup] = {}
    supports: dict[str, SupportSpec] = {}
    purlin_spacings: dict[str, float] = {}

    if gg is not None:
        for nid, nd in gg.get("nodes", {}).items():
            nid_str = str(nid)
            nodes[nid_str] = Node3D(id=nid_str, x=float(nd["x"]), y=float(nd["y"]), z=float(nd["z"]))
            if nd.get("type") == "support_fixed" or float(nd["z"]) == 0.0:
                supports[nid_str] = SupportSpec(
                    node_id=nid_str, dx=True, dy=True, dz=True, rx=True, ry=True, rz=True
                )

        for col in gg.get("columns", []):
            cid = str(col["id"])
            members[cid] = Member1D(
                id=cid,
                i_node=str(col["base_node"]),
                j_node=str(col["top_node"]),
                section_id=col_sec,
                material_id=steel_id,
                role="COLUMN",
            )

        # Create/resolve purlin endpoint nodes BEFORE splitting beams/rafters
        coord_map: dict[tuple[float, float, float], str] = {
            (round(n.x, 3), round(n.y, 3), round(n.z, 3)): nid for nid, n in nodes.items()
        }
        default_z = float(gg.get("clear_height_m", 6.0))
        eave_h = float(dp.get("geometry", {}).get("eave_height_m", default_z))
        ridge_h = float(dp.get("geometry", {}).get("ridge_height_m", default_z))
        ridge_x = float(dp.get("geometry", {}).get("ridge_coordinate_x", 0.0))

        def _get_or_create_purlin_node(xy: list[float]) -> str:
            x_v, y_v = float(xy[0]), float(xy[1])
            if ridge_h > eave_h and ridge_x > 0:
                z_v = eave_h + (ridge_h - eave_h) * max(0.0, 1.0 - abs(x_v - ridge_x) / ridge_x)
            else:
                z_v = default_z
            key = (round(x_v, 3), round(y_v, 3), round(z_v, 3))
            if key in coord_map:
                return coord_map[key]
            for (nx, ny, nz), existing_id in coord_map.items():
                if abs(nx - key[0]) < 1e-2 and abs(ny - key[1]) < 1e-2 and nz >= default_z - 0.1:
                    return existing_id
            new_id = f"PN_{len(nodes) + 1}"
            nodes[new_id] = Node3D(id=new_id, x=x_v, y=y_v, z=round(z_v, 4))
            coord_map[key] = new_id
            return new_id

        # Map unordered endpoint pairs of main_beams so duplicate eave purlins are skipped
        main_beam_pairs: dict[tuple[str, str], str] = {}
        for bm in gg.get("main_beams", []):
            ni_b, nj_b = str(bm["node_i"]), str(bm["node_j"])
            pair_b = (ni_b, nj_b) if ni_b < nj_b else (nj_b, ni_b)
            main_beam_pairs[pair_b] = str(bm["id"])

        for pur in gg.get("purlins", []):
            pid = str(pur["id"])
            if "node_i" in pur and "node_j" in pur:
                ni, nj = str(pur["node_i"]), str(pur["node_j"])
            elif "start" in pur and "end" in pur:
                ni = _get_or_create_purlin_node(pur["start"])
                nj = _get_or_create_purlin_node(pur["end"])
            else:
                continue
            if ni != nj:
                sp_full = float(pur.get("spacing_m", dp.get("geometry", {}).get("purlin_spacing_m", 1.5)))
                pair_p = (ni, nj) if ni < nj else (nj, ni)
                if pair_p in main_beam_pairs:
                    # Eave line already has an eave beam: skip duplicate purlin, assign 0.5x tributary width
                    purlin_spacings[main_beam_pairs[pair_p]] = 0.5 * sp_full
                    continue
                purlin_spacings[pid] = sp_full
                members[pid] = Member1D(
                    id=pid,
                    i_node=ni,
                    j_node=nj,
                    section_id=pur_sec,
                    material_id=steel_id,
                    role="PURLIN",
                    releases=MemberReleases(start_my=True, start_mz=True, end_my=True, end_mz=True),
                )

        # Split main_beams/rafters at any interior nodes (including purlin nodes) & bind to DesignGroup
        purlin_sp = float(dp.get("geometry", {}).get("purlin_spacing_m", 1.5))
        for bm in gg.get("main_beams", []):
            bid = str(bm["id"])
            ni_id = str(bm["node_i"])
            nj_id = str(bm["node_j"])
            ni, nj = nodes[ni_id], nodes[nj_id]
            role = "RAFTER" if bm.get("is_rafter") else "BEAM"
            full_len = math.sqrt((nj.x - ni.x) ** 2 + (nj.y - ni.y) ** 2 + (nj.z - ni.z) ** 2)

            interior: list[tuple[float, str]] = []
            for nid, np in nodes.items():
                if nid in (ni_id, nj_id):
                    continue
                dist, t = _point_to_segment_t(np.x, np.y, np.z, ni.x, ni.y, ni.z, nj.x, nj.y, nj.z)
                if dist < 1e-3 and 1e-4 < t < 1.0 - 1e-4:
                    interior.append((t, nid))
            interior.sort(key=lambda item: item[0])

            chain = [ni_id] + [item[1] for item in interior] + [nj_id]
            seg_ids: list[str] = []
            for seg_idx in range(len(chain) - 1):
                seg_id = bid if len(chain) == 2 else f"{bid}_S{seg_idx + 1}"
                seg_ids.append(seg_id)
                members[seg_id] = Member1D(
                    id=seg_id,
                    i_node=chain[seg_idx],
                    j_node=chain[seg_idx + 1],
                    section_id=bm_sec,
                    material_id=steel_id,
                    role=role,
                    design_group_id=bid,
                    Lb_top_m=purlin_sp,
                    Lcx_m=round(full_len, 4),
                    Cb=1.0,
                )
            design_groups[bid] = DesignGroup(
                id=bid,
                member_ids=seg_ids,
                role=role,
                Lb_top_m=purlin_sp,
                Lcx_m=round(full_len, 4),
                Cb=1.0,
            )

        for br in gg.get("bracing", []):
            brid = str(br["id"])
            bsec = str(br.get("section", brace_sec or "L60x60x6"))
            if bsec not in sections:
                sections[bsec] = _build_steel_section(bsec, catalog)
            members[brid] = Member1D(
                id=brid,
                i_node=str(br["node_i"]),
                j_node=str(br["node_j"]),
                section_id=bsec,
                material_id=steel_id,
                role="BRACING",
                releases=MemberReleases(start_my=True, start_mz=True, end_my=True, end_mz=True),
            )
    else:
        # Regular 4-column rectangular building (PRJ-001)
        g = dp["geometry"]
        w = float(g["width_m"])
        l = float(g["length_m"])
        h = float(g["height_m"])
        coords = [(0.0, 0.0), (w, 0.0), (w, l), (0.0, l)]
        for i, (cx, cy) in enumerate(coords, start=1):
            b_id = f"B{i}"
            t_id = f"T{i}"
            nodes[b_id] = Node3D(id=b_id, x=cx, y=cy, z=0.0)
            nodes[t_id] = Node3D(id=t_id, x=cx, y=cy, z=h)
            supports[b_id] = SupportSpec(
                node_id=b_id, dx=True, dy=True, dz=True, rx=True, ry=True, rz=True
            )
            members[f"COL_{i}"] = Member1D(
                id=f"COL_{i}",
                i_node=b_id,
                j_node=t_id,
                section_id=col_sec,
                material_id=steel_id,
                role="COLUMN",
            )
        for idx, (ni, nj) in enumerate((("T1", "T2"), ("T2", "T3"), ("T3", "T4"), ("T4", "T1")), start=1):
            members[f"BM_{idx}"] = Member1D(
                id=f"BM_{idx}",
                i_node=ni,
                j_node=nj,
                section_id=bm_sec,
                material_id=steel_id,
                role="BEAM",
            )

    load_cases = {
        "DEAD": LoadCase(name="DEAD", category="DEAD", self_weight_multiplier=1.0),
        "ROOF_LIVE": LoadCase(name="ROOF_LIVE", category="ROOF_LIVE"),
        "WIND": LoadCase(name="WIND", category="WIND"),
    }
    roof_loads = dp.get("calculated_roof_loads_kn_m2", {})
    dead_kpa = float(roof_loads.get("total_dead_excluding_frame", 0.35))
    live_kpa = float(roof_loads.get("roof_live_load", 0.60))
    loads = []

    if purlin_spacings:
        # Load purlins directly using their real tributary spacing (flows into split rafter nodes)
        for pid, sp_m in purlin_spacings.items():
            loads.append(MemberDistributedLoad(case="DEAD", member_id=pid, direction="FZ", w1_kN_m=-round(dead_kpa * sp_m, 4)))
            loads.append(MemberDistributedLoad(case="ROOF_LIVE", member_id=pid, direction="FZ", w1_kN_m=-round(live_kpa * sp_m, 4)))
    else:
        g = dp.get("geometry", {})
        trib_w = min(float(g.get("width_m", 6.0)), float(g.get("length_m", 8.0))) / 2.0
        for mid, m in members.items():
            if m.role in ("RAFTER", "BEAM"):
                loads.append(MemberDistributedLoad(case="DEAD", member_id=mid, direction="FZ", w1_kN_m=-round(dead_kpa * trib_w, 4)))
                loads.append(MemberDistributedLoad(case="ROOF_LIVE", member_id=mid, direction="FZ", w1_kN_m=-round(live_kpa * trib_w, 4)))

    # Populate WIND loads on windward eave/column-top nodes from site wind speed
    if site.wind_speed_kmh:
        v_ms = site.wind_speed_kmh / 3.6
        qz_kpa = 0.613 * 0.90 * 0.85 * (v_ms ** 2) / 1000.0
        min_x = min(n.x for n in nodes.values())
        col_top_ids = [
            m.j_node for m in members.values()
            if m.role == "COLUMN" and abs(nodes[m.j_node].x - min_x) < 1e-2
        ]
        if col_top_ids:
            h_eave = max(nodes[nid].z for nid in col_top_ids)
            ys = [nodes[nid].y for nid in col_top_ids]
            span_y = max(max(ys) - min(ys), 6.0)
            f_wind_total = qz_kpa * 0.85 * (0.8 + 0.5) * span_y * h_eave * 0.5
            f_per_col = round(f_wind_total / len(col_top_ids), 3)
            for nid in col_top_ids:
                loads.append(NodalLoad(case="WIND", node_id=nid, fx_kN=f_per_col))
        if purlin_spacings:
            # Roof wind uplift on purlins / eave lines (net Cp ~ -0.9 upward)
            w_uplift_kpa = qz_kpa * 0.90
            for pid, sp_m in purlin_spacings.items():
                loads.append(MemberDistributedLoad(case="WIND", member_id=pid, direction="FZ", w1_kN_m=round(w_uplift_kpa * sp_m, 4)))

    combinations = [
        LoadCombination(name="ULS_1.4D", limit_state="STRENGTH", factors={"DEAD": 1.4}),
        LoadCombination(name="ULS_1.2D+1.6Lr", limit_state="STRENGTH", factors={"DEAD": 1.2, "ROOF_LIVE": 1.6}),
        LoadCombination(name="ULS_1.2D+1.0W+0.5Lr", limit_state="STRENGTH", factors={"DEAD": 1.2, "WIND": 1.0, "ROOF_LIVE": 0.5}),
        LoadCombination(name="ULS_0.9D+1.0W", limit_state="STRENGTH", factors={"DEAD": 0.9, "WIND": 1.0}),
        LoadCombination(name="SLS_D+0.7W", limit_state="SERVICE", factors={"DEAD": 1.0, "WIND": 0.7}),
    ]

    code_std = dp.get("code_standard", "SBC_2018")
    if code_std not in ("SBC_2018", "SBC_2024", "ECP_201_205", "AISC_360", "ACI_318"):
        code_std = "SBC_2018"

    return StructModel(
        model_id=dp.get("project_id", project_folder),
        name=dp.get("project_name", project_folder),
        code_standard=code_std,
        site=site,
        materials=materials,
        sections=sections,
        nodes=nodes,
        members=members,
        design_groups=design_groups,
        shells={},
        supports=supports,
        load_cases=load_cases,
        loads=loads,
        combinations=combinations,
        policy_rules=_detect_policies(dp, is_rc=False),
        metadata={"legacy_project": project_folder, "structure_type": dp.get("structure_type", "STEEL")},
    )
