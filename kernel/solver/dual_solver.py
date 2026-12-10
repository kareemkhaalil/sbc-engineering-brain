"""Generalized 3D FEA Dual-Solver (PyniteFEA + OpenSeesPy) operating purely on StructModel IR."""

from __future__ import annotations

import json
import math
import os
import subprocess
import sys
from pathlib import Path
from typing import Any, Optional

from pydantic import BaseModel, Field
from Pynite import FEModel3D

from kernel.ir.schema import (
    AreaLoad,
    LoadCombination,
    MemberDistributedLoad,
    MemberPointLoad,
    NodalLoad,
    StructModel,
)
from kernel.ir.validators import validate_analysis_readiness
from kernel.solver.opensees_worker import _compute_vecxz, solve_opensees_from_payload

WORKSPACE_ROOT = Path(__file__).resolve().parent.parent.parent
VENV312_PYTHON = WORKSPACE_ROOT / "engine" / ".venv312" / "Scripts" / "python.exe"


class SolverResults(BaseModel):
    """Unified dual-solver output with 6-DOF equilibrium and parity verification."""

    model_id: str
    version: int
    passed: bool
    errors: list[str] = Field(default_factory=list)
    equilibrium_checks: dict[str, dict[str, Any]] = Field(default_factory=dict)
    parity_checks: dict[str, dict[str, Any]] = Field(default_factory=dict)
    base_reactions: dict[str, dict[str, dict[str, float]]] = Field(default_factory=dict)
    nodal_displacements: dict[str, dict[str, dict[str, float]]] = Field(default_factory=dict)
    member_envelopes_strength: dict[str, dict[str, float]] = Field(default_factory=dict)
    member_envelopes_service: dict[str, dict[str, float]] = Field(default_factory=dict)
    group_envelopes_strength: dict[str, dict[str, float]] = Field(default_factory=dict)
    group_envelopes_service: dict[str, dict[str, float]] = Field(default_factory=dict)


def _global_to_local_vec(
    ni_xyz: tuple[float, float, float],
    nj_xyz: tuple[float, float, float],
    beta_deg: float,
    gvec: tuple[float, float, float],
) -> tuple[float, float, float]:
    """Project global force vector into OpenSees/Pynite member local (x, y, z) coordinates."""
    dx = nj_xyz[0] - ni_xyz[0]
    dy = nj_xyz[1] - ni_xyz[1]
    dz = nj_xyz[2] - ni_xyz[2]
    L = math.sqrt(dx * dx + dy * dy + dz * dz)
    ex = (dx / L, dy / L, dz / L)
    vx, vy, vz = _compute_vecxz(
        {"x": ni_xyz[0], "y": ni_xyz[1], "z": ni_xyz[2]},
        {"x": nj_xyz[0], "y": nj_xyz[1], "z": nj_xyz[2]},
        beta_deg,
    )
    # ey = normalize(v_xz x ex), then ez = ex x ey (exact OpenSees geomTransf basis)
    ey_raw = (vy * ex[2] - vz * ex[1], vz * ex[0] - vx * ex[2], vx * ex[1] - vy * ex[0])
    ey_len = math.sqrt(ey_raw[0] ** 2 + ey_raw[1] ** 2 + ey_raw[2] ** 2)
    ey = (ey_raw[0] / ey_len, ey_raw[1] / ey_len, ey_raw[2] / ey_len)
    ez = (
        ex[1] * ey[2] - ex[2] * ey[1],
        ex[2] * ey[0] - ex[0] * ey[2],
        ex[0] * ey[1] - ex[1] * ey[0],
    )
    return (
        gvec[0] * ex[0] + gvec[1] * ex[1] + gvec[2] * ex[2],
        gvec[0] * ey[0] + gvec[1] * ey[1] + gvec[2] * ey[2],
        gvec[0] * ez[0] + gvec[1] * ez[1] + gvec[2] * ez[2],
    )


def _resolve_combo_loads(model: StructModel, comb: LoadCombination) -> dict[str, Any]:
    """Resolve all case loads, self-weight, area pressures, point loads, and notional loads for one combo."""
    nodal_forces: dict[str, list[float]] = {nid: [0.0] * 6 for nid in model.nodes}
    member_dist_global: dict[str, list[float]] = {}
    member_dist_local: dict[str, list[float]] = {}
    member_pts: list[dict[str, Any]] = []

    def _add_node_f(nid: str, fx: float = 0.0, fy: float = 0.0, fz: float = 0.0, mx: float = 0.0, my: float = 0.0, mz: float = 0.0) -> None:
        v = nodal_forces[nid]
        v[0] += fx
        v[1] += fy
        v[2] += fz
        v[3] += mx
        v[4] += my
        v[5] += mz

    # 1. Self-weight from LoadCase.self_weight_multiplier
    sw_factor = sum(
        sf * model.load_cases[cname].self_weight_multiplier
        for cname, sf in comb.factors.items()
        if cname in model.load_cases
    )
    if abs(sw_factor) > 1e-12:
        for mid, m in model.members.items():
            mat = model.materials[m.material_id]
            sec = model.sections[m.section_id]
            t3 = (sec.depth_mm or 300.0) / 1000.0
            t2 = (sec.width_mm or 200.0) / 1000.0
            a_m2 = (sec.A_mm2 * 1e-6) if sec.A_mm2 else (t3 * t2)
            w_kn_m = -sw_factor * a_m2 * (mat.density_kg_m3 * 9.80665 / 1000.0)
            L = model.member_length_m(mid)
            # Distribute half to each end node identically across both solvers
            _add_node_f(m.i_node, fz=0.5 * w_kn_m * L)
            _add_node_f(m.j_node, fz=0.5 * w_kn_m * L)

        for sh in model.shells.values():
            mat = model.materials[sh.material_id]
            pts = [model.nodes[nid] for nid in sh.node_ids[:4]]
            area = 0.5 * abs(
                sum(pts[i].x * pts[(i + 1) % len(pts)].y - pts[(i + 1) % len(pts)].x * pts[i].y for i in range(len(pts)))
            )
            w_total = -sw_factor * sh.thickness_m * area * (mat.density_kg_m3 * 9.80665 / 1000.0)
            for nid in sh.node_ids:
                _add_node_f(nid, fz=w_total / len(sh.node_ids))

    # 2. Explicit loads scaled by combination factors
    for ld in model.loads:
        sf = comb.factors.get(ld.case, 0.0)
        if abs(sf) < 1e-12:
            continue
        if isinstance(ld, NodalLoad):
            _add_node_f(
                ld.node_id,
                sf * ld.fx_kN, sf * ld.fy_kN, sf * ld.fz_kN,
                sf * ld.mx_kNm, sf * ld.my_kNm, sf * ld.mz_kNm,
            )
        elif isinstance(ld, MemberDistributedLoad):
            w_val = sf * ld.w1_kN_m
            d_up = ld.direction.upper()
            gx = w_val if d_up == "FX" else 0.0
            gy = w_val if d_up == "FY" else 0.0
            gz = w_val if d_up == "FZ" else 0.0
            cur_g = member_dist_global.setdefault(ld.member_id, [0.0, 0.0, 0.0])
            cur_g[0] += gx
            cur_g[1] += gy
            cur_g[2] += gz
            m = model.members[ld.member_id]
            ni, nj = model.nodes[m.i_node], model.nodes[m.j_node]
            lx, ly, lz = _global_to_local_vec((ni.x, ni.y, ni.z), (nj.x, nj.y, nj.z), m.beta_angle_deg, (gx, gy, gz))
            cur_l = member_dist_local.setdefault(ld.member_id, [0.0, 0.0, 0.0])
            cur_l[0] += lx
            cur_l[1] += ly
            cur_l[2] += lz
        elif isinstance(ld, MemberPointLoad):
            p_val = sf * ld.p_kN
            d_up = ld.direction.upper()
            gx = p_val if d_up == "FX" else 0.0
            gy = p_val if d_up == "FY" else 0.0
            gz = p_val if d_up == "FZ" else 0.0
            m = model.members[ld.member_id]
            ni, nj = model.nodes[m.i_node], model.nodes[m.j_node]
            L = model.member_length_m(ld.member_id)
            a = ld.x_ratio * L
            lx, ly, lz = _global_to_local_vec((ni.x, ni.y, ni.z), (nj.x, nj.y, nj.z), m.beta_angle_deg, (gx, gy, gz))
            member_pts.append({
                "member_id": ld.member_id,
                "dir": d_up,
                "p_kN": p_val,
                "x": a,
                "x_ratio": ld.x_ratio,
                "global": [gx, gy, gz],
                "local": [lx, ly, lz],
            })
        elif isinstance(ld, AreaLoad):
            sh = model.shells[ld.shell_id]
            pts = [model.nodes[nid] for nid in sh.node_ids[:4]]
            area = 0.5 * abs(
                sum(pts[i].x * pts[(i + 1) % len(pts)].y - pts[(i + 1) % len(pts)].x * pts[i].y for i in range(len(pts)))
            )
            f_tot = sf * ld.pressure_kPa * area
            d_up = ld.direction.upper()
            for nid in sh.node_ids:
                _add_node_f(
                    nid,
                    fx=f_tot / len(sh.node_ids) if d_up == "FX" else 0.0,
                    fy=f_tot / len(sh.node_ids) if d_up == "FY" else 0.0,
                    fz=f_tot / len(sh.node_ids) if d_up in ("FZ", "LOCAL_Z") else 0.0,
                )

    # 3. Notional lateral loads (AISC 360-16 C2.2b: N_i = alpha * Y_i)
    if comb.notional_load_factor > 0:
        alpha = comb.notional_load_factor
        # Sum gravity downward force at each elevated node (z > 0)
        for nid, nd in model.nodes.items():
            if nd.z > 1e-3:
                fz_down = -nodal_forces[nid][2]
                if fz_down > 0:
                    _add_node_f(nid, fx=alpha * fz_down)

    # Compute exact 6-DOF total applied force & moment about global origin (0,0,0)
    sum_fx = sum_fy = sum_fz = sum_mx = sum_my = sum_mz = 0.0
    for nid, fv in nodal_forces.items():
        nd = model.nodes[nid]
        sum_fx += fv[0]
        sum_fy += fv[1]
        sum_fz += fv[2]
        sum_mx += fv[3] + (nd.y * fv[2] - nd.z * fv[1])
        sum_my += fv[4] + (nd.z * fv[0] - nd.x * fv[2])
        sum_mz += fv[5] + (nd.x * fv[1] - nd.y * fv[0])

    for mid, gv in member_dist_global.items():
        m = model.members[mid]
        ni, nj = model.nodes[m.i_node], model.nodes[m.j_node]
        L = model.member_length_m(mid)
        fx, fy, fz = gv[0] * L, gv[1] * L, gv[2] * L
        mx_c, my_c, mz_c = 0.5 * (ni.x + nj.x), 0.5 * (ni.y + nj.y), 0.5 * (ni.z + nj.z)
        sum_fx += fx
        sum_fy += fy
        sum_fz += fz
        sum_mx += my_c * fz - mz_c * fy
        sum_my += mz_c * fx - mx_c * fz
        sum_mz += mx_c * fy - my_c * fx

    for pt in member_pts:
        m = model.members[pt["member_id"]]
        ni, nj = model.nodes[m.i_node], model.nodes[m.j_node]
        r = pt["x_ratio"]
        px_c = ni.x + r * (nj.x - ni.x)
        py_c = ni.y + r * (nj.y - ni.y)
        pz_c = ni.z + r * (nj.z - ni.z)
        fx, fy, fz = pt["global"]
        sum_fx += fx
        sum_fy += fy
        sum_fz += fz
        sum_mx += py_c * fz - pz_c * fy
        sum_my += pz_c * fx - px_c * fz
        sum_mz += px_c * fy - py_c * fx

    return {
        "nodal_forces": {k: v for k, v in nodal_forces.items() if any(abs(x) > 1e-12 for x in v)},
        "member_dist_global": member_dist_global,
        "member_dist_local": member_dist_local,
        "member_pts": member_pts,
        "applied_6dof": {
            "fx": sum_fx, "fy": sum_fy, "fz": sum_fz,
            "mx": sum_mx, "my": sum_my, "mz": sum_mz,
        },
    }


def _solve_pynite(model: StructModel, combo_loads: dict[str, dict[str, Any]]) -> dict[str, Any]:
    out: dict[str, Any] = {"combos": {}}
    for comb in model.combinations:
        cname = comb.name
        limit_state = comb.limit_state
        cdata = combo_loads[cname]

        fe = FEModel3D()
        for nid, nd in model.nodes.items():
            fe.add_node(nid, nd.x, nd.y, nd.z)

        for mid, mat in model.materials.items():
            e_kpa = mat.E_MPa * 1000.0
            g_kpa = (mat.G_MPa * 1000.0) if mat.G_MPa else (e_kpa / (2.0 * (1.0 + mat.nu)))
            rho = mat.density_kg_m3 * 9.80665 / 1000.0
            fe.add_material(mid, e_kpa, g_kpa, mat.nu, rho)

        for sid, sec in model.sections.items():
            mods = sec.modifiers_strength if limit_state == "STRENGTH" else sec.modifiers_service
            t3 = (sec.depth_mm or 300.0) / 1000.0
            t2 = (sec.width_mm or 200.0) / 1000.0
            a_m2 = ((sec.A_mm2 * 1e-6) if sec.A_mm2 else (t3 * t2)) * mods.A_factor
            iy_m4 = ((sec.Ix_mm4 * 1e-12) if sec.Ix_mm4 else (t2 * t3 ** 3 / 12.0)) * mods.Ix_factor
            iz_m4 = ((sec.Iy_mm4 * 1e-12) if sec.Iy_mm4 else (t3 * t2 ** 3 / 12.0)) * mods.Iy_factor
            j_m4 = ((sec.J_mm4 * 1e-12) if sec.J_mm4 else max(min(iy_m4, iz_m4) * 0.05, 1e-8)) * mods.J_factor
            fe.add_section(sid, a_m2, iy_m4, iz_m4, j_m4)

        for sup in model.supports.values():
            fe.def_support(sup.node_id, sup.dx, sup.dy, sup.dz, sup.rx, sup.ry, sup.rz)
            for dof_name, k_val in (
                ("DX", sup.kx_kN_m), ("DY", sup.ky_kN_m), ("DZ", sup.kz_kN_m),
                ("RX", sup.krx_kNm_rad), ("RY", sup.kry_kNm_rad), ("RZ", sup.krz_kNm_rad),
            ):
                if k_val is not None and k_val > 0:
                    dir_sign = "+" if sup.compression_only_z and dof_name == "DZ" else None
                    fe.def_support_spring(sup.node_id, dof_name, k_val, dir_sign)

        for mid, m in model.members.items():
            fe.add_member(mid, m.i_node, m.j_node, m.material_id, m.section_id, rotation=m.beta_angle_deg)
            rel = m.releases
            if any((rel.start_my, rel.start_mz, rel.end_my, rel.end_mz, rel.start_tx, rel.end_tx)):
                fe.def_releases(
                    mid,
                    Rxi=rel.start_tx, Ryi=rel.start_my, Rzi=rel.start_mz,
                    Rxj=rel.end_tx, Ryj=rel.end_my, Rzj=rel.end_mz,
                )

        for sid, sh in model.shells.items():
            mod = sh.modifiers_strength
            a_fac = mod.A_factor if limit_state == "STRENGTH" else 1.0
            i_fac = mod.Ix_factor if limit_state == "STRENGTH" else 1.0
            f_bend = math.sqrt(max(i_fac / max(a_fac, 1e-6), 1e-6))
            sh_mat_id = sh.material_id
            t_eff = sh.thickness_m * f_bend
            if abs(f_bend - 1.0) > 1e-6:
                mat = model.materials[sh.material_id]
                e_eff = (mat.E_MPa * 1000.0) / f_bend
                g_eff = e_eff / (2.0 * (1.0 + mat.nu))
                rho_eff = (mat.density_kg_m3 * 9.80665 / 1000.0) / f_bend
                sh_mat_id = f"{sh.material_id}__SH_{sid}"
                fe.add_material(sh_mat_id, e_eff, g_eff, mat.nu, rho_eff)
            fe.add_quad(
                sid, sh.node_ids[0], sh.node_ids[1], sh.node_ids[2], sh.node_ids[3],
                t_eff, sh_mat_id, kx_mod=a_fac, ky_mod=a_fac,
            )
            if sh.soil_subgrade_kN_m3 and sh.soil_subgrade_kN_m3 > 0:
                pts = [model.nodes[nid] for nid in sh.node_ids[:4]]
                area = 0.5 * abs(
                    sum(pts[i].x * pts[(i + 1) % 4].y - pts[(i + 1) % 4].x * pts[i].y for i in range(4))
                )
                kz_node = sh.soil_subgrade_kN_m3 * area / 4.0
                for nid in sh.node_ids[:4]:
                    fe.def_support_spring(nid, "DZ", kz_node)

        for nid, fv in cdata["nodal_forces"].items():
            for dname, val in zip(("FX", "FY", "FZ", "MX", "MY", "MZ"), fv):
                if abs(val) > 1e-12:
                    fe.add_node_load(nid, dname, val, case="C")

        for mid, gv in cdata["member_dist_global"].items():
            for dname, val in zip(("FX", "FY", "FZ"), gv):
                if abs(val) > 1e-12:
                    fe.add_member_dist_load(mid, dname, val, val, case="C")

        for pt in cdata.get("member_pts", []):
            if abs(pt["p_kN"]) > 1e-12:
                fe.add_member_pt_load(pt["member_id"], pt["dir"], pt["p_kN"], pt["x"], case="C")

        fe.add_load_combo(cname, {"C": 1.0})
        if comb.analysis_type == "P_DELTA":
            fe.analyze_PDelta()
        else:
            fe.analyze_linear(check_statics=False)

        disps = {
            nid: {
                "dx_mm": fe.nodes[nid].DX[cname] * 1000.0,
                "dy_mm": fe.nodes[nid].DY[cname] * 1000.0,
                "dz_mm": fe.nodes[nid].DZ[cname] * 1000.0,
            }
            for nid in model.nodes
        }
        rxns = {
            sup.node_id: {
                "fx_kN": fe.nodes[sup.node_id].RxnFX.get(cname, 0.0),
                "fy_kN": fe.nodes[sup.node_id].RxnFY.get(cname, 0.0),
                "fz_kN": fe.nodes[sup.node_id].RxnFZ.get(cname, 0.0),
                "mx_kNm": fe.nodes[sup.node_id].RxnMX.get(cname, 0.0),
                "my_kNm": fe.nodes[sup.node_id].RxnMY.get(cname, 0.0),
                "mz_kNm": fe.nodes[sup.node_id].RxnMZ.get(cname, 0.0),
            }
            for sup in model.supports.values()
        }
        # Include soil subgrade spring reactions at non-support shell corner nodes
        for sh in model.shells.values():
            if sh.soil_subgrade_kN_m3 and sh.soil_subgrade_kN_m3 > 0:
                pts = [model.nodes[nid] for nid in sh.node_ids[:4]]
                area = 0.5 * abs(sum(pts[i].x * pts[(i + 1) % 4].y - pts[(i + 1) % 4].x * pts[i].y for i in range(4)))
                kz_node = sh.soil_subgrade_kN_m3 * area / 4.0
                for nid in sh.node_ids[:4]:
                    if nid not in rxns:
                        rz_spring = -kz_node * fe.nodes[nid].DZ[cname]
                        rxns[nid] = {"fx_kN": 0.0, "fy_kN": 0.0, "fz_kN": rz_spring, "mx_kNm": 0.0, "my_kNm": 0.0, "mz_kNm": 0.0}
        m_forces = {}
        for mid in model.members:
            mem = fe.members[mid]
            L = model.member_length_m(mid)
            p_vals = [mem.axial(x, cname) for x in (0.0, 0.5 * L, L)]
            vy_vals = [abs(mem.shear("Fy", x, cname)) for x in (0.0, 0.5 * L, L)]
            vz_vals = [abs(mem.shear("Fz", x, cname)) for x in (0.0, 0.5 * L, L)]
            my_vals = [abs(mem.moment("My", x, cname)) for x in (0.0, 0.25 * L, 0.5 * L, 0.75 * L, L)]
            mz_vals = [abs(mem.moment("Mz", x, cname)) for x in (0.0, 0.25 * L, 0.5 * L, 0.75 * L, L)]
            t_vals = [abs(mem.torque(x, cname)) for x in (0.0, L)]
            # Pynite axial > 0 = tension, < 0 = compression (or check; take signed min/max)
            m_forces[mid] = {
                "P_comp_kN": max(0.0, -min(p_vals)),
                "P_tens_kN": max(0.0, max(p_vals)),
                "P_max_abs_kN": max(abs(p) for p in p_vals),
                "Vy_max_abs_kN": max(vy_vals),
                "Vz_max_abs_kN": max(vz_vals),
                "My_max_abs_kNm": max(my_vals),
                "Mz_max_abs_kNm": max(mz_vals),
                "T_max_abs_kNm": max(t_vals),
                "delta_max_mm": max(
                    abs(mem.deflection("dy", 0.5 * L, cname)),
                    abs(mem.deflection("dz", 0.5 * L, cname)),
                    abs(mem.deflection("dy", L, cname)),
                    abs(mem.deflection("dz", L, cname)),
                ) * 1000.0,
            }

        out["combos"][cname] = {
            "displacements": disps,
            "reactions": rxns,
            "member_forces": m_forces,
        }
    return out


def _run_opensees(model: StructModel, combo_loads: dict[str, dict[str, Any]]) -> dict[str, Any]:
    payload = {
        "model": model.model_dump(mode="json"),
        "combo_loads": combo_loads,
    }
    try:
        import openseespy.opensees as _ops  # noqa: F401
        return solve_opensees_from_payload(payload)
    except (ImportError, RuntimeError):
        ops_py = Path(os.environ["OPENSEES_PYTHON"]) if os.environ.get("OPENSEES_PYTHON") else VENV312_PYTHON
        if not ops_py.exists():
            raise RuntimeError(f"OpenSeesPy not importable in current env and worker python '{ops_py}' not found.")
        proc = subprocess.run(
            [str(ops_py), str(Path(__file__).with_name("opensees_worker.py"))],
            input=json.dumps(payload),
            capture_output=True,
            text=True,
            cwd=WORKSPACE_ROOT,
            timeout=60,
            check=True,
        )
        return json.loads(proc.stdout)


def run_dual_solver(
    model: StructModel,
    require_wind: bool = False,
    require_soil: bool = False,
) -> SolverResults:
    """Execute PyniteFEA + OpenSeesPy on any valid StructModel and enforce 6-DOF equilibrium + parity gates."""
    readiness = validate_analysis_readiness(model, require_wind=require_wind, require_soil=require_soil)
    if not readiness.passed:
        return SolverResults(
            model_id=model.model_id,
            version=model.version,
            passed=False,
            errors=readiness.errors,
        )

    if not model.combinations:
        # Auto-synthesize single 1.0 combination per load case if none provided
        combos = [LoadCombination(name=lc.name, limit_state="STRENGTH", factors={lc.name: 1.0}) for lc in model.load_cases.values()]
        model = model.model_copy(update={"combinations": combos})

    combo_loads = {c.name: _resolve_combo_loads(model, c) for c in model.combinations}
    pynite_res = _solve_pynite(model, combo_loads)
    ops_res = _run_opensees(model, combo_loads)

    errors: list[str] = []
    eq_checks: dict[str, dict[str, Any]] = {}
    parity_checks: dict[str, dict[str, Any]] = {}
    base_reactions: dict[str, dict[str, dict[str, float]]] = {}
    nodal_disps: dict[str, dict[str, dict[str, float]]] = {}

    m_str_env: dict[str, dict[str, float]] = {
        mid: {"P_comp_kN": 0.0, "P_tens_kN": 0.0, "Vy_max_kN": 0.0, "Vz_max_kN": 0.0, "My_max_kNm": 0.0, "Mz_max_kNm": 0.0, "T_max_kNm": 0.0}
        for mid in model.members
    }
    m_srv_env: dict[str, dict[str, float]] = {mid: {"delta_max_mm": 0.0} for mid in model.members}

    for comb in model.combinations:
        cname = comb.name
        pres = pynite_res["combos"][cname]
        ores = ops_res["combos"][cname]
        base_reactions[cname] = pres["reactions"]
        nodal_disps[cname] = pres["displacements"]

        # 1. 6-DOF Global Equilibrium Gate (applied + reactions == 0)
        app = combo_loads[cname]["applied_6dof"]
        app_fx, app_fy, app_fz = app["fx"], app["fy"], app["fz"]
        app_mx, app_my, app_mz = app["mx"], app["my"], app["mz"]
        if comb.analysis_type == "P_DELTA":
            for nid, fv in combo_loads[cname]["nodal_forces"].items():
                d = pres["displacements"][nid]
                dx_m, dy_m, dz_m = d["dx_mm"] / 1000.0, d["dy_mm"] / 1000.0, d["dz_mm"] / 1000.0
                app_mx += dy_m * fv[2] - dz_m * fv[1]
                app_my += dz_m * fv[0] - dx_m * fv[2]
        rxn_fx = rxn_fy = rxn_fz = rxn_mx = rxn_my = rxn_mz = 0.0
        for nid, r in pres["reactions"].items():
            nd = model.nodes[nid]
            rxn_fx += r["fx_kN"]
            rxn_fy += r["fy_kN"]
            rxn_fz += r["fz_kN"]
            rxn_mx += r["mx_kNm"] + (nd.y * r["fz_kN"] - nd.z * r["fy_kN"])
            rxn_my += r["my_kNm"] + (nd.z * r["fx_kN"] - nd.x * r["fz_kN"])
            rxn_mz += r["mz_kNm"] + (nd.x * r["fy_kN"] - nd.y * r["fx_kN"])

        dof_errs: dict[str, float] = {}
        eq_ok = True
        eq_tol_pct = 0.5 if comb.analysis_type == "P_DELTA" else 0.1
        for dof, a_val, r_val in (
            ("fx", app_fx, rxn_fx), ("fy", app_fy, rxn_fy), ("fz", app_fz, rxn_fz),
            ("mx", app_mx, rxn_mx), ("my", app_my, rxn_my), ("mz", app_mz, rxn_mz),
        ):
            res_abs = abs(a_val + r_val)
            denom = max(abs(a_val), 1.0)
            pct = (res_abs / denom) * 100.0 if abs(a_val) > 1e-3 else 0.0
            dof_errs[f"{dof}_residual"] = round(res_abs, 5)
            if abs(a_val) > 1e-3:
                if pct > eq_tol_pct:
                    eq_ok = False
            elif res_abs > 1e-3:
                eq_ok = False
        eq_errs_summary = {**dof_errs, "passed": eq_ok}
        eq_checks[cname] = eq_errs_summary
        if not eq_ok:
            errors.append(f"Equilibrium gate failed for '{cname}': {dof_errs}")

        # 2. Dual-Solver Parity Gate (PyniteFEA vs OpenSeesPy)
        limit_pct = 2.0 if comb.analysis_type == "P_DELTA" else 1.0
        max_p_disp = max((max(abs(d["dx_mm"]), abs(d["dy_mm"]), abs(d["dz_mm"])) for d in pres["displacements"].values()), default=0.0)
        max_o_disp = max((max(abs(d["dx_mm"]), abs(d["dy_mm"]), abs(d["dz_mm"])) for d in ores["displacements"].values()), default=0.0)
        disp_diff = (abs(max_p_disp - max_o_disp) / max_p_disp * 100.0) if max_p_disp > 1e-3 else 0.0

        tot_p_rxn = math.sqrt(rxn_fx ** 2 + rxn_fy ** 2 + rxn_fz ** 2)
        o_rfx = sum(r["fx_kN"] for r in ores["reactions"].values())
        o_rfy = sum(r["fy_kN"] for r in ores["reactions"].values())
        o_rfz = sum(r["fz_kN"] for r in ores["reactions"].values())
        tot_o_rxn = math.sqrt(o_rfx ** 2 + o_rfy ** 2 + o_rfz ** 2)
        rxn_diff = (abs(tot_p_rxn - tot_o_rxn) / tot_p_rxn * 100.0) if tot_p_rxn > 1e-3 else 0.0

        max_p_m = max((max(mf["My_max_abs_kNm"], mf["Mz_max_abs_kNm"]) for mf in pres["member_forces"].values()), default=0.0)
        max_o_m = max((max(mf["My_max_abs_kNm"], mf["Mz_max_abs_kNm"]) for mf in ores["member_forces"].values()), default=0.0)
        force_diff = (abs(max_p_m - max_o_m) / max_p_m * 100.0) if max_p_m > 1e-3 else 0.0

        parity_ok = max(disp_diff, rxn_diff, force_diff) <= limit_pct
        parity_checks[cname] = {
            "max_disp_diff_pct": round(disp_diff, 4),
            "max_rxn_diff_pct": round(rxn_diff, 4),
            "max_force_diff_pct": round(force_diff, 4),
            "limit_pct": limit_pct,
            "passed": parity_ok,
        }
        if not parity_ok:
            errors.append(
                f"Dual-solver parity failed for '{cname}' (limit {limit_pct}%): "
                f"disp={disp_diff:.3f}%, rxn={rxn_diff:.3f}%, force={force_diff:.3f}%"
            )

        # 3. Envelopes
        for mid, mf in pres["member_forces"].items():
            if comb.limit_state == "STRENGTH":
                ev = m_str_env[mid]
                ev["P_comp_kN"] = max(ev["P_comp_kN"], mf["P_comp_kN"])
                ev["P_tens_kN"] = max(ev["P_tens_kN"], mf["P_tens_kN"])
                ev["Vy_max_kN"] = max(ev["Vy_max_kN"], mf["Vy_max_abs_kN"])
                ev["Vz_max_kN"] = max(ev["Vz_max_kN"], mf["Vz_max_abs_kN"])
                ev["My_max_kNm"] = max(ev["My_max_kNm"], mf["My_max_abs_kNm"])
                ev["Mz_max_kNm"] = max(ev["Mz_max_kNm"], mf["Mz_max_abs_kNm"])
                ev["T_max_kNm"] = max(ev["T_max_kNm"], mf["T_max_abs_kNm"])
            else:
                m_srv_env[mid]["delta_max_mm"] = max(m_srv_env[mid]["delta_max_mm"], mf["delta_max_mm"])

    # Aggregate DesignGroup envelopes
    g_str_env: dict[str, dict[str, float]] = {}
    g_srv_env: dict[str, dict[str, float]] = {}
    for gid, dg in model.design_groups.items():
        g_str_env[gid] = {
            k: max(m_str_env[mid][k] for mid in dg.member_ids)
            for k in ("P_comp_kN", "P_tens_kN", "Vy_max_kN", "Vz_max_kN", "My_max_kNm", "Mz_max_kNm", "T_max_kNm")
        }
        g_srv_env[gid] = {
            "delta_max_mm": max(m_srv_env[mid]["delta_max_mm"] for mid in dg.member_ids)
        }

    return SolverResults(
        model_id=model.model_id,
        version=model.version,
        passed=len(errors) == 0,
        errors=errors,
        equilibrium_checks=eq_checks,
        parity_checks=parity_checks,
        base_reactions=base_reactions,
        nodal_displacements=nodal_disps,
        member_envelopes_strength=m_str_env,
        member_envelopes_service=m_srv_env,
        group_envelopes_strength=g_str_env,
        group_envelopes_service=g_srv_env,
    )
