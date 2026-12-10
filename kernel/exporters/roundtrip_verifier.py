"""Deterministic CSI SAP2000 (.s2k) and CSI SAFE (.f2k) Round-Trip Syntax & Re-Solve Verifier."""

from __future__ import annotations

import re
from typing import Any

from shapely.geometry import Polygon

from kernel.ir.schema import (
    AreaLoad,
    LoadCase,
    LoadCombination,
    MaterialSpec,
    Member1D,
    MemberDistributedLoad,
    NodalLoad,
    Node3D,
    SectionSpec,
    Shell2D,
    StructModel,
    SupportSpec,
)
from kernel.ir.validators import validate_topology
from kernel.solver.dual_solver import run_dual_solver

_KV_RE = re.compile(r'([A-Za-z0-9_]+)=("[^"]*"|\S+)')


def _parse_tables(text: str) -> dict[str, list[dict[str, str]]]:
    tables: dict[str, list[dict[str, str]]] = {}
    cur: str | None = None
    for raw in text.splitlines():
        line = raw.strip()
        if not line:
            continue
        if line.startswith("TABLE:"):
            m = re.search(r'"([^"]+)"', line)
            cur = m.group(1) if m else line
            tables.setdefault(cur, [])
            continue
        if cur is not None:
            row = {k: v.strip('"') for k, v in _KV_RE.findall(line)}
            if row:
                tables[cur].append(row)
    return tables


def verify_s2k_roundtrip(s2k_text: str, original_model: StructModel) -> dict[str, Any]:
    """Parse an exported .s2k file, audit CSI syntax, reconstruct StructModel, re-solve, and verify <=0.1% parity."""
    errors: list[str] = []
    tables = _parse_tables(s2k_text)

    # 1. Syntax & Schema checks
    if "DesignType=Roof Live" in s2k_text:
        errors.append("Unquoted multi-word DesignType=Roof Live found in .s2k.")

    for row in tables.get("FRAME SECTION PROPERTIES 01 - GENERAL", []):
        if row.get("Shape") == "Rectangular" and ("tf" in row or "tw" in row):
            errors.append(f"Rectangular section '{row.get('SectionName')}' contains invalid tf/tw attributes.")
        if float(row.get("TorsConst", "0")) <= 0.0:
            errors.append(f"Section '{row.get('SectionName')}' has non-positive TorsConst.")

    # Check duplicate (JointI, JointJ) frames
    seen_pairs: set[tuple[str, str]] = set()
    for row in tables.get("CONNECTIVITY - FRAME", []):
        ji, jj = row["JointI"], row["JointJ"]
        pair = (ji, jj) if ji < jj else (jj, ji)
        if pair in seen_pairs:
            errors.append(f"Duplicate frame '{row['Frame']}' sharing endpoints {pair}.")
        seen_pairs.add(pair)

    # Check Load Case DesignTypes match Load Pattern DesignTypes
    pat_types = {r["LoadPat"]: r.get("DesignType", "") for r in tables.get("LOAD PATTERN DEFINITIONS", [])}
    for row in tables.get("LOAD CASE DEFINITIONS", []):
        cname = row.get("Case", "")
        if cname in pat_types and row.get("DesignType") != pat_types[cname]:
            errors.append(f"Load case '{cname}' DesignType='{row.get('DesignType')}' != pattern '{pat_types[cname]}'.")

    # 2. Reconstruct StructModel directly from parsed .s2k tables
    nodes = {
        r["Joint"]: Node3D(id=r["Joint"], x=float(r["XorR"]), y=float(r["Y"]), z=float(r["Z"]))
        for r in tables.get("JOINT COORDINATES", [])
    }
    supports = {
        r["Joint"]: SupportSpec(
            node_id=r["Joint"],
            dx=r.get("U1") == "Yes", dy=r.get("U2") == "Yes", dz=r.get("U3") == "Yes",
            rx=r.get("R1") == "Yes", ry=r.get("R2") == "Yes", rz=r.get("R3") == "Yes",
        )
        for r in tables.get("JOINT RESTRAINT ASSIGNMENTS", [])
    }
    materials: dict[str, MaterialSpec] = {}
    for r in tables.get("MATERIAL PROPERTIES 02 - BASIC MECHANICAL PROPERTIES", []):
        mid = r["Material"]
        orig_m = original_model.materials.get(mid)
        materials[mid] = MaterialSpec(
            id=mid,
            kind=orig_m.kind if orig_m else "STEEL",
            E_MPa=float(r["E1"]) / 1000.0,
            G_MPa=float(r["G12"]) / 1000.0,
            nu=float(r["U12"]),
            density_kg_m3=float(r["UnitMass"]) * 1000.0,
            Fy_MPa=orig_m.Fy_MPa if orig_m else None,
            fc_MPa=orig_m.fc_MPa if orig_m else None,
        )
    sections: dict[str, SectionSpec] = {}
    for r in tables.get("FRAME SECTION PROPERTIES 01 - GENERAL", []):
        sid = r["SectionName"]
        orig_s = original_model.sections.get(sid)
        sections[sid] = SectionSpec(
            id=sid,
            kind=orig_s.kind if orig_s else "STEEL_CATALOG",
            shape_type=orig_s.shape_type if orig_s else None,
            depth_mm=float(r["t3"]) * 1000.0,
            width_mm=float(r["t2"]) * 1000.0,
            A_mm2=float(r["Area"]) * 1e6,
            Ix_mm4=float(r["I33"]) * 1e12,
            Iy_mm4=float(r["I22"]) * 1e12,
            J_mm4=float(r["TorsConst"]) * 1e12,
            modifiers_strength=orig_s.modifiers_strength if orig_s else None,
            modifiers_service=orig_s.modifiers_service if orig_s else None,
        ) if orig_s else SectionSpec(
            id=sid, kind="STEEL_CATALOG", depth_mm=float(r["t3"]) * 1000.0, width_mm=float(r["t2"]) * 1000.0,
            A_mm2=float(r["Area"]) * 1e6, Ix_mm4=float(r["I33"]) * 1e12, Iy_mm4=float(r["I22"]) * 1e12, J_mm4=float(r["TorsConst"]) * 1e12,
        )

    sec_assign = {r["Frame"]: r["AnalSect"] for r in tables.get("FRAME SECTION ASSIGNMENTS", [])}
    members: dict[str, Member1D] = {}
    for r in tables.get("CONNECTIVITY - FRAME", []):
        fid = r["Frame"]
        orig_mem = original_model.members.get(fid)
        members[fid] = Member1D(
            id=fid, i_node=r["JointI"], j_node=r["JointJ"],
            section_id=sec_assign[fid],
            material_id=orig_mem.material_id if orig_mem else next(iter(materials)),
            role=orig_mem.role if orig_mem else "GENERIC",
            releases=orig_mem.releases if orig_mem else None,
            beta_angle_deg=orig_mem.beta_angle_deg if orig_mem else 0.0,
        ) if orig_mem else Member1D(id=fid, i_node=r["JointI"], j_node=r["JointJ"], section_id=sec_assign[fid], material_id=next(iter(materials)))

    shells: dict[str, Shell2D] = {}
    for r in tables.get("CONNECTIVITY - AREA", []):
        aid = r["Area"]
        orig_sh = original_model.shells.get(aid)
        if orig_sh:
            shells[aid] = Shell2D(
                id=aid, node_ids=[r["Joint1"], r["Joint2"], r["Joint3"], r["Joint4"]],
                thickness_m=orig_sh.thickness_m, material_id=orig_sh.material_id,
                role=orig_sh.role, modifiers_strength=orig_sh.modifiers_strength,
            )

    cat_map = {"Dead": "DEAD", "Live": "LIVE", "Roof Live": "ROOF_LIVE", "Wind": "WIND", "Quake": "SEISMIC", "Other": "OTHER"}
    load_cases = {
        r["LoadPat"]: LoadCase(
            name=r["LoadPat"],
            category=cat_map.get(r.get("DesignType", "Other"), "OTHER"),  # type: ignore[arg-type]
            self_weight_multiplier=float(r.get("SelfWtMult", "0")),
        )
        for r in tables.get("LOAD PATTERN DEFINITIONS", [])
    }

    loads: list[Any] = []
    for r in tables.get("JOINT LOADS - FORCE", []):
        loads.append(NodalLoad(
            case=r["LoadPat"], node_id=r["Joint"],
            fx_kN=float(r.get("F1", 0)), fy_kN=float(r.get("F2", 0)), fz_kN=float(r.get("F3", 0)),
            mx_kNm=float(r.get("M1", 0)), my_kNm=float(r.get("M2", 0)), mz_kNm=float(r.get("M3", 0)),
        ))
    dir_map = {"X": "FX", "Y": "FY", "Z": "FZ", "Gravity": "FZ"}
    for r in tables.get("FRAME LOADS - DISTRIBUTED", []):
        d_raw = r.get("Dir", "Z")
        val = float(r["FOverLA"])
        if d_raw == "Gravity":
            val = -val
        loads.append(MemberDistributedLoad(
            case=r["LoadPat"], member_id=r["Frame"], direction=dir_map.get(d_raw, "FZ"),  # type: ignore[arg-type]
            w1_kN_m=val, w2_kN_m=val,
        ))
    for r in tables.get("AREA LOADS - UNIFORM", []):
        d_raw = r.get("Dir", "Gravity")
        val = float(r["UnifLoad"])
        if d_raw == "Gravity":
            val = -val
        loads.append(AreaLoad(case=r["LoadPat"], shell_id=r["Area"], pressure_kPa=val, direction=dir_map.get(d_raw, "FZ")))  # type: ignore[arg-type]

    rebuilt = StructModel(
        model_id=f"{original_model.model_id}_RT",
        name=f"{original_model.name} (Round-Trip)",
        code_standard=original_model.code_standard,
        site=original_model.site,
        materials=materials, sections=sections, nodes=nodes, members=members,
        shells=shells, supports=supports, load_cases=load_cases, loads=loads,
        combinations=[LoadCombination(name="RT_DEAD", limit_state="SERVICE", factors={"DEAD": 1.0})],
    )
    topo = validate_topology(rebuilt)
    if not topo.passed:
        errors.extend(topo.errors)

    orig_dead = original_model.model_copy(update={"combinations": [LoadCombination(name="RT_DEAD", limit_state="SERVICE", factors={"DEAD": 1.0})]})
    res_orig = run_dual_solver(orig_dead, require_wind=False, require_soil=False)
    res_rt = run_dual_solver(rebuilt, require_wind=False, require_soil=False)
    if not res_rt.passed:
        errors.extend(res_rt.errors)

    fz_orig = sum(r["fz_kN"] for r in res_orig.base_reactions["RT_DEAD"].values())
    fz_rt = sum(r["fz_kN"] for r in res_rt.base_reactions["RT_DEAD"].values())
    rxn_diff_pct = abs(fz_orig - fz_rt) / max(abs(fz_orig), 1.0) * 100.0
    if rxn_diff_pct > 0.1:
        errors.append(f"Round-trip DEAD vertical reaction mismatch: {rxn_diff_pct:.4f}% (> 0.1%).")

    max_d_orig = max((abs(d["dz_mm"]) for d in res_orig.nodal_displacements["RT_DEAD"].values()), default=0.0)
    max_d_rt = max((abs(d["dz_mm"]) for d in res_rt.nodal_displacements["RT_DEAD"].values()), default=0.0)
    disp_diff_pct = abs(max_d_orig - max_d_rt) / max(max_d_orig, 1e-3) * 100.0
    if disp_diff_pct > 0.1:
        errors.append(f"Round-trip DEAD max displacement mismatch: {disp_diff_pct:.4f}% (> 0.1%).")

    return {
        "model_id": original_model.model_id,
        "passed": len(errors) == 0,
        "errors": errors,
        "nodes_count": len(nodes),
        "members_count": len(members),
        "shells_count": len(shells),
        "dead_fz_orig_kN": round(fz_orig, 2),
        "dead_fz_rt_kN": round(fz_rt, 2),
        "rxn_diff_pct": round(rxn_diff_pct, 4),
        "disp_diff_pct": round(disp_diff_pct, 4),
    }


def verify_f2k_integrity(
    f2k_text: str,
    original_model: StructModel,
    pattern_reactions: dict[str, dict[str, dict[str, float]]],
) -> dict[str, Any]:
    """Audit exported CSI SAFE .f2k syntax, zero polygon overlaps, and <=0.1% point-load reaction equilibrium."""
    errors: list[str] = []
    tables = _parse_tables(f2k_text)

    if "DesignType=Roof Live" in f2k_text:
        errors.append("Unquoted multi-word DesignType=Roof Live found in .f2k.")

    pts = {
        r["Point"]: (float(r.get("X", r.get("GlobalX", 0.0))), float(r.get("Y", r.get("GlobalY", 0.0))))
        for r in tables.get("POINT COORDINATES", [])
    }
    polys: list[tuple[str, Polygon]] = []
    area_rows = tables.get("AREA OBJECTS - GEOMETRY") or tables.get("AREA OBJECTS", [])
    for r in area_rows:
        corners = [pts[r[k]] for k in ("Point1", "Point2", "Point3", "Point4") if k in r and r[k] in pts]
        if len(corners) >= 3:
            polys.append((r["Area"], Polygon(corners)))

    for i in range(len(polys)):
        for j in range(i + 1, len(polys)):
            ov = polys[i][1].intersection(polys[j][1]).area
            if ov > 1e-2:
                errors.append(f"Overlapping SAFE foundation areas '{polys[i][0]}' & '{polys[j][0]}' ({ov:.3f} m²).")

    # Compare sum of exported POINT LOADS Fz vs -sum(pattern_reactions Fz) per active load pattern
    exported_fz: dict[str, float] = {}
    for r in tables.get("POINT LOADS", []):
        pat = r["LoadPat"]
        exported_fz[pat] = exported_fz.get(pat, 0.0) + float(r.get("Fz", 0.0))

    pattern_diffs: dict[str, float] = {}
    for pat, rxn_map in pattern_reactions.items():
        if pat not in original_model.load_cases:
            continue
        expected_fz = -sum(float(v.get("fz_kN", 0.0)) for v in rxn_map.values())
        if abs(expected_fz) < 1e-2:
            continue
        got_fz = exported_fz.get(pat, 0.0)
        diff_pct = abs(expected_fz - got_fz) / abs(expected_fz) * 100.0
        pattern_diffs[pat] = round(diff_pct, 4)
        if diff_pct > 0.1:
            errors.append(f".f2k '{pat}' sum(Fz) mismatch: got {got_fz:.2f} vs expected {expected_fz:.2f} ({diff_pct:.3f}%).")

    return {
        "model_id": original_model.model_id,
        "passed": len(errors) == 0,
        "errors": errors,
        "footing_or_mat_areas": len(polys),
        "exported_dead_fz_kN": round(exported_fz.get("DEAD", 0.0), 2),
        "pattern_diffs_pct": pattern_diffs,
    }
