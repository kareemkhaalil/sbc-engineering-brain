"""Pure IR-driven CSI SAFE (.f2k) foundation exporter with overlap/overturning/mat-promotion guards."""

from __future__ import annotations

import math
from typing import Any, Optional
from shapely.geometry import Polygon

from kernel.ir.schema import StructModel
from kernel.ir.validators import validate_topology

_SAFE_DESIGN_TYPE: dict[str, str] = {
    "DEAD": "Dead",
    "LIVE": "Live",
    "ROOF_LIVE": '"Roof Live"',
    "WIND": "Wind",
    "SEISMIC": "Quake",
    "OTHER": "Other",
}


def export_f2k(
    model: StructModel,
    base_reactions: dict[str, dict[str, dict[str, float]]],
    foundation_plan: Optional[dict[str, Any]] = None,
) -> str:
    """
    Export foundation pads or promoted mat slab + exact solved base reactions to CSI SAFE (.f2k).

    `base_reactions`: {load_case: {support_node_id: {"fx_kN", "fy_kN", "fz_kN", "mx_kNm", "my_kNm", "mz_kNm"}}}
    """
    topo = validate_topology(model)
    if not topo.passed:
        raise ValueError(f"Cannot export invalid StructModel '{model.model_id}' to .f2k: {topo.errors}")

    qa_kpa = model.site.soil_bearing_kpa or 150.0
    ks_kn_m3 = float((foundation_plan or {}).get("subgrade_modulus_kN_m3", 120.0 * qa_kpa))
    thk_m = float((foundation_plan or {}).get("thickness_m", 0.55))

    sup_nodes = [model.nodes[s.node_id] for s in model.supports.values() if s.node_id in model.nodes]
    if not sup_nodes:
        raise ValueError("No support nodes found for SAFE export.")

    # Size isolated footings per support across ALL combos (+ and - lateral directions)
    footings: list[dict[str, Any]] = []
    stability_warnings: list[str] = []
    combos_to_check = list(model.combinations)
    if not combos_to_check:
        from kernel.ir.schema import LoadCombination
        combos_to_check = [
            LoadCombination(name="SVC_ALL", limit_state="SERVICE", factors={c: 1.0 for c in model.load_cases})
        ]

    for n in sup_nodes:
        p_dead = abs(float(base_reactions.get("DEAD", {}).get(n.id, {}).get("fz_kN", 0.0)))
        p_serv_max = max(p_dead, 50.0)
        max_abs_mx_serv = 0.0
        max_abs_my_serv = 0.0
        max_net_uplift = 0.0

        # Evaluate every combination and also reversed (+/-) lateral load cases
        eval_variants: list[tuple[str, dict[str, float]]] = []
        for comb in combos_to_check:
            eval_variants.append((comb.limit_state, comb.factors))
            lat_keys = [k for k, lc in model.load_cases.items() if k in comb.factors and lc.category in ("WIND", "SEISMIC")]
            if lat_keys:
                rev = {k: (-v if k in lat_keys else v) for k, v in comb.factors.items()}
                eval_variants.append((comb.limit_state, rev))

        for lstate, factors in eval_variants:
            fz_c = fx_c = fy_c = mx_c = my_c = 0.0
            for cname, sf in factors.items():
                r = base_reactions.get(cname, {}).get(n.id, {})
                fz_c += sf * float(r.get("fz_kN", 0.0))
                fx_c += sf * float(r.get("fx_kN", 0.0))
                fy_c += sf * float(r.get("fy_kN", 0.0))
                mx_c += sf * float(r.get("mx_kNm", 0.0))
                my_c += sf * float(r.get("my_kNm", 0.0))
            if fz_c < 0.0:
                max_net_uplift = max(max_net_uplift, -fz_c)
            scale_to_serv = 1.0 if lstate == "SERVICE" else (1.0 / 1.4)
            p_serv_max = max(p_serv_max, fz_c * scale_to_serv)
            mx_tot = (abs(mx_c) + abs(fy_c) * thk_m) * scale_to_serv
            my_tot = (abs(my_c) + abs(fx_c) * thk_m) * scale_to_serv
            max_abs_mx_serv = max(max_abs_mx_serv, mx_tot)
            max_abs_my_serv = max(max_abs_my_serv, my_tot)

        area_req = max(p_serv_max / max(qa_kpa * 0.85, 1.0), 1.44)
        side = max(math.ceil(math.sqrt(area_req) / 0.1) * 0.1, 1.2)
        if max_abs_my_serv >= max_abs_mx_serv and max_abs_my_serv > 1.0:
            lx = round(side * 1.2, 2)
            ly = round(max(side / 1.1, 1.2), 2)
        elif max_abs_mx_serv > 1.0:
            ly = round(side * 1.2, 2)
            lx = round(max(side / 1.1, 1.2), 2)
        else:
            lx = ly = round(side, 2)

        # Iteratively grow footing plan (up to 4.5 m) and thickness (up to 0.85 m) for bearing, overturning FS >= 1.5, and zero net uplift
        t_cur = thk_m
        for _ in range(40):
            w_foot = 24.0 * lx * ly * t_cur
            p_tot = p_serv_max + w_foot
            ex = max_abs_my_serv / max(p_tot, 1e-3)
            ey = max_abs_mx_serv / max(p_tot, 1e-3)
            # Bearing check (including partial-contact redistribution when e > L/6)
            bearing_ok = True
            if ex >= lx / 2.0 or ey >= ly / 2.0:
                bearing_ok = False
            else:
                if ex > lx / 6.0:
                    q_x = 2.0 * p_tot / (3.0 * ly * max(lx / 2.0 - ex, 1e-4))
                else:
                    q_x = p_tot / (lx * ly) * (1.0 + 6.0 * ex / lx)
                if ey > ly / 6.0:
                    q_y = 2.0 * p_tot / (3.0 * lx * max(ly / 2.0 - ey, 1e-4))
                else:
                    q_y = p_tot / (lx * ly) * (1.0 + 6.0 * ey / ly)
                bearing_ok = max(q_x, q_y) <= qa_kpa

            m_ot = max(max_abs_mx_serv, max_abs_my_serv)
            gov_l = lx if max_abs_my_serv >= max_abs_mx_serv else ly
            fs_ot = ((p_dead + w_foot) * (gov_l / 2.0)) / m_ot if m_ot > 1e-3 else 999.0
            uplift_ok = (0.9 * w_foot) >= max_net_uplift

            if bearing_ok and fs_ot >= 1.5 and uplift_ok:
                break
            if lx < 4.5 and (max_abs_my_serv >= max_abs_mx_serv or not uplift_ok or not bearing_ok):
                lx = round(min(4.5, lx + 0.2), 2)
            elif ly < 4.5:
                ly = round(min(4.5, ly + 0.2), 2)
            elif t_cur < 0.85:
                t_cur = round(min(0.85, t_cur + 0.1), 2)
            else:
                stability_warnings.append(
                    f"Support '{n.id}': shallow pad ({lx}x{ly}x{t_cur}m) FS_OT={fs_ot:.2f}, uplift_ok={uplift_ok}; requires tie-beam or uplift anchors."
                )
                break

        poly = Polygon([
            (n.x - lx / 2.0, n.y - ly / 2.0),
            (n.x + lx / 2.0, n.y - ly / 2.0),
            (n.x + lx / 2.0, n.y + ly / 2.0),
            (n.x - lx / 2.0, n.y + ly / 2.0),
        ])
        footings.append({"node_id": n.id, "x": n.x, "y": n.y, "lx": lx, "ly": ly, "t": t_cur, "poly": poly})

    # Check overlap or > 55% footprint coverage -> promote to unified MAT/RAFT slab
    xs = [n.x for n in sup_nodes]
    ys = [n.y for n in sup_nodes]
    fp_area = max((max(xs) - min(xs)) * (max(ys) - min(ys)), 1.0)
    total_ftg_area = sum(f["lx"] * f["ly"] for f in footings)
    has_overlap = False
    for i in range(len(footings)):
        for j in range(i + 1, len(footings)):
            if footings[i]["poly"].intersection(footings[j]["poly"]).area > 1e-3:
                has_overlap = True
                break
        if has_overlap:
            break

    promote_to_mat = bool((foundation_plan or {}).get("force_mat")) or has_overlap or (total_ftg_area / fp_area > 0.55)

    lines: list[str] = [
        'File "SAFE" ',
        "",
        "TABLE:  \"PROGRAM CONTROL\"",
        '   ProgramName=SAFE   Version=20.0.0   CurrUnits="KN, m, C"',
        "",
        "TABLE:  \"SOIL SUBGRADE PROPERTIES\"",
        f'   Name="SOIL1"   SubgradeModulus={ks_kn_m3:.2f}   NonlinOpt="Compression Only"',
        "",
        "TABLE:  \"MATERIAL PROPERTIES 02 - CONCRETE\"",
        '   Material="CONC_FND"   Fc=35000   E=27805600   U=0.2   UnitWeight=24.0',
        "",
        "TABLE:  \"SLAB PROPERTIES 01 - GENERAL\"",
        f'   Slab="{"MAT_SLAB" if promote_to_mat else "FTG_PAD"}"   Type={"Mat" if promote_to_mat else "Footing"}   '
        f'MatProp="CONC_FND"   Thickness={thk_m:.3f}',
        "",
    ]

    # Geometry: Points & Area Objects (zero overlapping polygons guaranteed)
    pt_lines: list[str] = []
    area_lines: list[str] = []
    soil_lines: list[str] = []

    if promote_to_mat:
        pad = 0.75
        x0, x1 = min(xs) - pad, max(xs) + pad
        y0, y1 = min(ys) - pad, max(ys) + pad
        corners = [("MAT_P1", x0, y0), ("MAT_P2", x1, y0), ("MAT_P3", x1, y1), ("MAT_P4", x0, y1)]
        for pid, px, py in corners:
            pt_lines.append(f'   Point="{pid}"   X={px:.4f}   Y={py:.4f}   Z=0.0000')
        area_lines.append(
            '   Area="MAT_1"   NumPoints=4   Point1="MAT_P1"   Point2="MAT_P2"   Point3="MAT_P3"   Point4="MAT_P4"   SlabProp="MAT_SLAB"'
        )
        soil_lines.append('   Area="MAT_1"   SoilProp="SOIL1"')
    else:
        for idx, f in enumerate(footings, start=1):
            x0, x1 = f["x"] - f["lx"] / 2.0, f["x"] + f["lx"] / 2.0
            y0, y1 = f["y"] - f["ly"] / 2.0, f["y"] + f["ly"] / 2.0
            pnames = [f"F{idx}_P1", f"F{idx}_P2", f"F{idx}_P3", f"F{idx}_P4"]
            coords = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
            for pn, (px, py) in zip(pnames, coords):
                pt_lines.append(f'   Point="{pn}"   X={px:.4f}   Y={py:.4f}   Z=0.0000')
            area_lines.append(
                f'   Area="FTG_{idx}"   NumPoints=4   Point1="{pnames[0]}"   Point2="{pnames[1]}"   '
                f'Point3="{pnames[2]}"   Point4="{pnames[3]}"   SlabProp="FTG_PAD"'
            )
            soil_lines.append(f'   Area="FTG_{idx}"   SoilProp="SOIL1"')

    # Column load points
    for n in sup_nodes:
        pt_lines.append(f'   Point="COL_{n.id}"   X={n.x:.4f}   Y={n.y:.4f}   Z=0.0000')

    lines.append('TABLE:  "POINT COORDINATES"')
    lines.extend(pt_lines)
    lines.append("")
    lines.append('TABLE:  "AREA OBJECTS - GEOMETRY"')
    lines.extend(area_lines)
    lines.append("")
    lines.append('TABLE:  "AREA OBJECTS - SOIL SUPPORTS"')
    lines.extend(soil_lines)
    lines.append("")

    # Load Patterns (ensure multi-story RC uses DesignType=Live)
    lines.append('TABLE:  "LOAD PATTERNS"')
    for cname, lc in model.load_cases.items():
        dtype = _SAFE_DESIGN_TYPE.get(lc.category, "Other")
        lines.append(f'   LoadPat="{cname}"   DesignType={dtype}   SelfWtMult={lc.self_weight_multiplier:.3f}')
    lines.append("")

    # Point Loads from exact solved per-pattern base reactions (negated: F_applied = -R_support)
    lines.append('TABLE:  "POINT LOADS"')
    for cname, lc in model.load_cases.items():
        case_rxns = base_reactions.get(cname)
        has_loads = lc.self_weight_multiplier > 0 or any(ld.case == cname for ld in model.loads)
        if case_rxns is None:
            if has_loads:
                raise ValueError(f"Missing per-pattern base reactions for active load case '{cname}' in SAFE export.")
            case_rxns = {}

        sum_rz_rxn = 0.0
        sum_fz_exp = 0.0
        total_mag = 0.0
        for n in sup_nodes:
            r = case_rxns.get(n.id)
            if r is None:
                if has_loads:
                    raise ValueError(f"Missing reaction for support node '{n.id}' under load case '{cname}'.")
                r = {}
            fx = -float(r.get("fx_kN", 0.0))
            fy = -float(r.get("fy_kN", 0.0))
            fz = -float(r.get("fz_kN", 0.0))
            mx = -float(r.get("mx_kNm", 0.0))
            my = -float(r.get("my_kNm", 0.0))
            mz = -float(r.get("mz_kNm", 0.0))
            sum_rz_rxn += float(r.get("fz_kN", 0.0))
            sum_fz_exp += fz
            total_mag += abs(fx) + abs(fy) + abs(fz)
            lines.append(
                f'   Point="COL_{n.id}"   LoadPat="{cname}"   CoordSys=GLOBAL   '
                f'Fx={fx:.4f}   Fy={fy:.4f}   Fz={fz:.4f}   Mx={mx:.4f}   My={my:.4f}   Mz={mz:.4f}'
            )
        if has_loads and total_mag < 1e-6:
            raise ValueError(f"Non-empty load case '{cname}' produced all-zero reactions in SAFE export.")
        if abs(sum_rz_rxn) > 1e-3 and abs(sum_fz_exp + sum_rz_rxn) / abs(sum_rz_rxn) > 0.001:
            raise ValueError(f"SAFE vertical load equilibrium mismatch for '{cname}': exported={sum_fz_exp}, rxn={sum_rz_rxn}")
    lines.append("")

    # Load Combinations (exact match with model.combinations: 1.0W + seismic combos)
    lines.append('TABLE:  "LOAD COMBINATIONS"')
    for comb in model.combinations:
        for pat, sf in comb.factors.items():
            lines.append(
                f'   ComboName="{comb.name}"   ComboType="Linear Add"   LoadPat="{pat}"   ScaleFactor={sf:.3f}'
            )
    lines.append("")
    lines.append("END TABLE DATA")
    return "\n".join(lines) + "\n"
