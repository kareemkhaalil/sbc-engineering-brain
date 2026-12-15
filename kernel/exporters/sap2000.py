"""Pure IR-driven CSI SAP2000 (.s2k) text file exporter."""

from __future__ import annotations

from kernel.ir.schema import (
    AreaLoad,
    MemberDistributedLoad,
    MemberPointLoad,
    NodalLoad,
    SectionSpec,
    StructModel,
)
from kernel.ir.validators import validate_topology

_SAP_SHAPE_MAP: dict[str, str] = {
    "I_WIDE_FLANGE": "I/Wide Flange",
    "SHS": "Box/Tube",
    "RHS": "Box/Tube",
    "PIPE": "Pipe",
    "ANGLE": "Angle",
    "CHANNEL": "Channel",
    "Z_PURLIN": "Cold Formed Z",
    "RECT": "Rectangular",
    "CIRC": "Circle",
    "CUSTOM": "General",
}

_SAP_DESIGN_TYPE: dict[str, str] = {
    "DEAD": "Dead",
    "LIVE": "Live",
    "ROOF_LIVE": '"Roof Live"',
    "WIND": "Wind",
    "SEISMIC": "Quake",
    "OTHER": "Other",
}


def _sap_shape(sec: SectionSpec) -> str:
    if sec.shape_type and sec.shape_type in _SAP_SHAPE_MAP:
        return _SAP_SHAPE_MAP[sec.shape_type]
    if sec.kind == "RC_RECT":
        return "Rectangular"
    if sec.kind == "RC_CIRC":
        return "Circle"
    return "General"


def export_s2k(model: StructModel) -> str:
    """Export a validated StructModel IR to a complete SAP2000 (.s2k) text model."""
    topo = validate_topology(model)
    if not topo.passed:
        raise ValueError(f"Cannot export invalid StructModel '{model.model_id}' to .s2k: {topo.errors}")

    lines: list[str] = [
        'File "SAP2000" ',
        "",
        "TABLE:  \"PROGRAM CONTROL\"",
        '   ProgramName=SAP2000   Version=24.0.0   CurrUnits="KN, m, C"',
        "",
        "TABLE:  \"COORDINATE SYSTEMS\"",
        "   Name=GLOBAL   Type=Cartesian   X=0   Y=0   Z=0   AboutZ=0   AboutY=0   AboutX=0",
        "",
    ]

    # 1. Joint Coordinates
    lines.append('TABLE:  "JOINT COORDINATES"')
    for nid, n in model.nodes.items():
        lines.append(
            f'   Joint="{nid}"   CoordSys=GLOBAL   CoordType=Cartesian   XorR={n.x:.4f}   Y={n.y:.4f}   Z={n.z:.4f}'
        )
    lines.append("")

    # 2. Joint Restraints
    lines.append('TABLE:  "JOINT RESTRAINT ASSIGNMENTS"')
    for sup in model.supports.values():
        lines.append(
            f'   Joint="{sup.node_id}"   U1={ "Yes" if sup.dx else "No" }   U2={ "Yes" if sup.dy else "No" }   '
            f'U3={ "Yes" if sup.dz else "No" }   R1={ "Yes" if sup.rx else "No" }   '
            f'R2={ "Yes" if sup.ry else "No" }   R3={ "Yes" if sup.rz else "No" }'
        )
    lines.append("")

    # 3. Materials
    lines.append('TABLE:  "MATERIAL PROPERTIES 02 - BASIC MECHANICAL PROPERTIES"')
    for mid, mat in model.materials.items():
        e_kpa = mat.E_MPa * 1000.0
        g_kpa = (mat.G_MPa * 1000.0) if mat.G_MPa else (e_kpa / (2.0 * (1.0 + mat.nu)))
        unit_wt = mat.density_kg_m3 * 9.80665 / 1000.0
        lines.append(
            f'   Material="{mid}"   UnitWeight={unit_wt:.4f}   UnitMass={mat.density_kg_m3 / 1000.0:.4f}   '
            f'E1={e_kpa:.1f}   G12={g_kpa:.1f}   U12={mat.nu:.3f}   A1=1.17E-05'
        )
    lines.append("")

    # 4. Frame Sections
    lines.append('TABLE:  "FRAME SECTION PROPERTIES 01 - GENERAL"')
    default_mat = next(iter(model.materials.keys()), "STEEL")
    for sid, sec in model.sections.items():
        shape = _sap_shape(sec)
        t3 = (sec.depth_mm or 300.0) / 1000.0
        t2 = (sec.width_mm or 200.0) / 1000.0
        tf = (sec.tf_mm or 10.0) / 1000.0
        tw = (sec.tw_mm or 8.0) / 1000.0
        area = (sec.A_mm2 * 1e-6) if sec.A_mm2 else (t3 * t2)
        i33 = (sec.Ix_mm4 * 1e-12) if sec.Ix_mm4 else (t2 * t3 ** 3 / 12.0)
        i22 = (sec.Iy_mm4 * 1e-12) if sec.Iy_mm4 else (t3 * t2 ** 3 / 12.0)
        if sec.J_mm4:
            j_val = sec.J_mm4 * 1e-12
        elif shape == "Rectangular":
            a_side, b_side = max(t3, t2), min(t3, t2)
            j_val = a_side * (b_side ** 3) * (1.0 / 3.0 - 0.21 * (b_side / a_side) * (1.0 - (b_side ** 4) / (12.0 * (a_side ** 4))))
        else:
            j_val = max(min(i33, i22) * 0.05, 1e-8)
        flange_web = "" if shape == "Rectangular" else f"   tf={tf:.4f}   tw={tw:.4f}"
        lines.append(
            f'   SectionName="{sid}"   Material="{default_mat}"   Shape="{shape}"   '
            f't3={t3:.4f}   t2={t2:.4f}{flange_web}   '
            f'Area={area:.6e}   TorsConst={j_val:.6e}   I33={i33:.6e}   I22={i22:.6e}'
        )
    lines.append("")

    # 5. Frame Connectivity & Assignments
    lines.append('TABLE:  "CONNECTIVITY - FRAME"')
    for mid, m in model.members.items():
        lines.append(f'   Frame="{mid}"   JointI="{m.i_node}"   JointJ="{m.j_node}"   IsCurved=No')
    lines.append("")

    lines.append('TABLE:  "FRAME SECTION ASSIGNMENTS"')
    for mid, m in model.members.items():
        lines.append(f'   Frame="{mid}"   AnalSect="{m.section_id}"   MatProp="{m.material_id}"')
    lines.append("")

    # Frame property modifiers (for RC cracked sections or AISC Ch. C)
    mod_rows: list[str] = []
    for mid, m in model.members.items():
        sec = model.sections[m.section_id]
        ms = sec.modifiers_strength
        if any(f != 1.0 for f in (ms.A_factor, ms.Ix_factor, ms.Iy_factor, ms.J_factor)):
            mod_rows.append(
                f'   Frame="{mid}"   AMod={ms.A_factor:.3f}   A2Mod=1   A3Mod=1   '
                f'JMod={ms.J_factor:.3f}   I22Mod={ms.Iy_factor:.3f}   I33Mod={ms.Ix_factor:.3f}   MMod=1   WMod=1'
            )
    if mod_rows:
        lines.append('TABLE:  "FRAME PROPERTY MODIFIERS"')
        lines.extend(mod_rows)
        lines.append("")

    # Frame releases
    rel_rows: list[str] = []
    for mid, m in model.members.items():
        r = m.releases
        if any((r.start_my, r.start_mz, r.end_my, r.end_mz, r.start_tx, r.end_tx)):
            rel_rows.append(
                f'   Frame="{mid}"   PI=No   V2I=No   V3I=No   TI={ "Yes" if r.start_tx else "No" }   '
                f'M2I={ "Yes" if r.start_my else "No" }   M3I={ "Yes" if r.start_mz else "No" }   '
                f'PJ=No   V2J=No   V3J=No   TJ={ "Yes" if r.end_tx else "No" }   '
                f'M2J={ "Yes" if r.end_my else "No" }   M3J={ "Yes" if r.end_mz else "No" }'
            )
    if rel_rows:
        lines.append('TABLE:  "FRAME RELEASE ASSIGNMENTS 1 - GENERAL"')
        lines.extend(rel_rows)
        lines.append("")

    # 6. Area Shells (for RC slabs / walls / plates)
    if model.shells:
        lines.append('TABLE:  "AREA SECTION PROPERTIES"')
        seen_area_secs: set[str] = set()
        for sh in model.shells.values():
            asec = f"AREA_{sh.role}_{int(round(sh.thickness_m * 1000))}"
            if asec not in seen_area_secs:
                seen_area_secs.add(asec)
                lines.append(
                    f'   Section="{asec}"   MatProp="{sh.material_id}"   Type=Shell   ShellType=ShellThin   '
                    f'Thickness={sh.thickness_m:.4f}   BendThick={sh.thickness_m:.4f}'
                )
        lines.append("")

        lines.append('TABLE:  "CONNECTIVITY - AREA"')
        for sid, sh in model.shells.items():
            n_str = "   ".join(f'Joint{i+1}="{nid}"' for i, nid in enumerate(sh.node_ids))
            lines.append(f'   Area="{sid}"   NumJoints={len(sh.node_ids)}   {n_str}')
        lines.append("")

        lines.append('TABLE:  "AREA SECTION ASSIGNMENTS"')
        for sid, sh in model.shells.items():
            asec = f"AREA_{sh.role}_{int(round(sh.thickness_m * 1000))}"
            lines.append(f'   Area="{sid}"   Section="{asec}"   MatProp="{sh.material_id}"')
        lines.append("")

        area_mod_rows: list[str] = []
        for sid, sh in model.shells.items():
            ms = sh.modifiers_strength
            if ms.Ix_factor != 1.0 or ms.Iy_factor != 1.0 or ms.A_factor != 1.0:
                m12 = min(ms.Ix_factor, ms.Iy_factor)
                area_mod_rows.append(
                    f'   Area="{sid}"   f11Mod={ms.A_factor:.3f}   f22Mod={ms.A_factor:.3f}   f12Mod={ms.A_factor:.3f}   '
                    f'f23Mod=1   f13Mod=1   m11Mod={ms.Ix_factor:.3f}   m22Mod={ms.Iy_factor:.3f}   m12Mod={m12:.3f}   '
                    f'MMod=1   WMod=1'
                )
        if area_mod_rows:
            lines.append('TABLE:  "AREA PROPERTY MODIFIERS"')
            lines.extend(area_mod_rows)
            lines.append("")

    # 7. Load Pattern & Load Case Definitions (strictly using SelfWtMult)
    lines.append('TABLE:  "LOAD PATTERN DEFINITIONS"')
    for cname, lc in model.load_cases.items():
        dtype = _SAP_DESIGN_TYPE.get(lc.category, "Other")
        lines.append(f'   LoadPat="{cname}"   DesignType={dtype}   SelfWtMult={lc.self_weight_multiplier:.3f}')
    lines.append("")

    lines.append('TABLE:  "LOAD CASE DEFINITIONS"')
    for cname, lc in model.load_cases.items():
        dtype = _SAP_DESIGN_TYPE.get(lc.category, "Other")
        lines.append(
            f'   Case="{cname}"   Type=LinStatic   InitialCond=Zero   DesTypeOpt="Prog Det"   DesignType={dtype}   RunCase=Yes'
        )
    lines.append("")

    lines.append('TABLE:  "CASE - STATIC 1 - LOAD ASSIGNMENTS"')
    for cname in model.load_cases:
        lines.append(f'   Case="{cname}"   LoadType="Load pattern"   LoadName="{cname}"   LoadSF=1')
    lines.append("")

    # 8. Loads (Joint, Frame, Area)
    nodal_loads = [ld for ld in model.loads if isinstance(ld, NodalLoad)]
    if nodal_loads:
        lines.append('TABLE:  "JOINT LOADS - FORCE"')
        for ld in nodal_loads:
            lines.append(
                f'   Joint="{ld.node_id}"   LoadPat="{ld.case}"   CoordSys=GLOBAL   '
                f'F1={ld.fx_kN:.4f}   F2={ld.fy_kN:.4f}   F3={ld.fz_kN:.4f}   '
                f'M1={ld.mx_kNm:.4f}   M2={ld.my_kNm:.4f}   M3={ld.mz_kNm:.4f}'
            )
        lines.append("")

    dist_loads = [ld for ld in model.loads if isinstance(ld, MemberDistributedLoad)]
    if dist_loads:
        lines.append('TABLE:  "FRAME LOADS - DISTRIBUTED"')
        for ld in dist_loads:
            w2 = ld.w2_kN_m if ld.w2_kN_m is not None else ld.w1_kN_m
            dir_map = {"FX": "X", "FY": "Y", "FZ": "Z"}
            sdir = dir_map.get(ld.direction.upper(), "Z")
            lines.append(
                f'   Frame="{ld.member_id}"   LoadPat="{ld.case}"   CoordSys=GLOBAL   Type=Force   Dir={sdir}   '
                f'DistType=RelDist   RelDistA={ld.x1_ratio:.4f}   RelDistB={ld.x2_ratio:.4f}   FOverLA={ld.w1_kN_m:.4f}   FOverLB={w2:.4f}'
            )
        lines.append("")

    pt_loads = [ld for ld in model.loads if isinstance(ld, MemberPointLoad)]
    if pt_loads:
        lines.append('TABLE:  "FRAME LOADS - POINT"')
        for ld in pt_loads:
            dir_map = {"FX": "X", "FY": "Y", "FZ": "Z"}
            sdir = dir_map.get(ld.direction.upper(), "Z")
            lines.append(
                f'   Frame="{ld.member_id}"   LoadPat="{ld.case}"   CoordSys=GLOBAL   Type=Force   Dir={sdir}   '
                f'DistType=RelDist   RelDist={ld.x_ratio:.4f}   Force={ld.p_kN:.4f}'
            )
        lines.append("")

    area_loads = [ld for ld in model.loads if isinstance(ld, AreaLoad)]
    if area_loads:
        lines.append('TABLE:  "AREA LOADS - UNIFORM"')
        for ld in area_loads:
            sdir = "Local 3" if ld.direction == "LOCAL_Z" else ld.direction.upper().replace("F", "")
            lines.append(
                f'   Area="{ld.shell_id}"   LoadPat="{ld.case}"   CoordSys=GLOBAL   Dir={sdir}   UnifLoad={ld.pressure_kPa:.4f}'
            )
        lines.append("")

    # 9. Load Combinations (directly from model.combinations, e.g., SBC 301-18 with 1.0W)
    lines.append('TABLE:  "COMBINATION DEFINITIONS"')
    for comb in model.combinations:
        for pat, sf in comb.factors.items():
            lines.append(
                f'   ComboName="{comb.name}"   ComboType="Linear Add"   CaseType="Linear Static"   CaseName="{pat}"   ScaleFactor={sf:.3f}'
            )
    lines.append("")
    lines.append("END TABLE DATA")
    return "\n".join(lines) + "\n"
