"""Independent 3D OpenSeesPy solver worker (callable directly or via subprocess from Python 3.14)."""

from __future__ import annotations

import json
import math
import sys
from typing import Any


def _rodrigues_rotate(v: tuple[float, float, float], axis: tuple[float, float, float], angle_rad: float) -> tuple[float, float, float]:
    if abs(angle_rad) < 1e-12:
        return v
    kx, ky, kz = axis
    vx, vy, vz = v
    c = math.cos(angle_rad)
    s = math.sin(angle_rad)
    dot = kx * vx + ky * vy + kz * vz
    cx = ky * vz - kz * vy
    cy = kz * vx - kx * vz
    cz = kx * vy - ky * vx
    return (
        vx * c + cx * s + kx * dot * (1.0 - c),
        vy * c + cy * s + ky * dot * (1.0 - c),
        vz * c + cz * s + kz * dot * (1.0 - c),
    )


def _compute_vecxz(ni: dict[str, Any], nj: dict[str, Any], beta_deg: float) -> tuple[float, float, float]:
    dx = nj["x"] - ni["x"]
    dy = nj["y"] - ni["y"]
    dz = nj["z"] - ni["z"]
    L = math.sqrt(dx * dx + dy * dy + dz * dz)
    ux, uy, uz = dx / L, dy / L, dz / L
    horiz = math.sqrt(dx * dx + dy * dy)
    if horiz < 1e-6:
        # Vertical member: local z aligned with +X (or -X if pointing down), matching PyniteFEA
        base_vz = (1.0, 0.0, 0.0) if dz >= 0 else (-1.0, 0.0, 0.0)
    else:
        # Horizontal/inclined member: local z in vertical plane pointing up (+Z)
        # Project (0,0,1) orthogonal to u
        dot = uz
        vx, vy, vz = -dot * ux, -dot * uy, 1.0 - dot * uz
        vn = math.sqrt(vx * vx + vy * vy + vz * vz)
        base_vz = (vx / vn, vy / vn, vz / vn)
    return _rodrigues_rotate(base_vz, (ux, uy, uz), math.radians(beta_deg))


def solve_opensees_from_payload(payload: dict[str, Any]) -> dict[str, Any]:
    import openseespy.opensees as ops

    model = payload["model"]
    combo_loads = payload["combo_loads"]  # pre-resolved nodal & member loads per combo
    results: dict[str, Any] = {"combos": {}}

    nodes = model["nodes"]
    members = model["members"]
    shells = model["shells"]
    materials = model["materials"]
    sections = model["sections"]
    supports = model["supports"]

    node_tags = {nid: idx + 1 for idx, nid in enumerate(nodes.keys())}
    tag_to_node = {v: k for k, v in node_tags.items()}

    for comb in model["combinations"]:
        cname = comb["name"]
        limit_state = comb["limit_state"]
        analysis_type = comb.get("analysis_type", "LINEAR")
        cdata = combo_loads[cname]

        ops.wipe()
        ops.model("basic", "-ndm", 3, "-ndf", 6)

        for nid, nd in nodes.items():
            ops.node(node_tags[nid], float(nd["x"]), float(nd["y"]), float(nd["z"]))

        # Boundary conditions & springs
        spring_ele_tag = 50000
        for sup in supports.values():
            ntag = node_tags[sup["node_id"]]
            has_rigid = any((sup["dx"], sup["dy"], sup["dz"], sup["rx"], sup["ry"], sup["rz"]))
            if has_rigid:
                ops.fix(
                    ntag,
                    1 if sup["dx"] else 0,
                    1 if sup["dy"] else 0,
                    1 if sup["dz"] else 0,
                    1 if sup["rx"] else 0,
                    1 if sup["ry"] else 0,
                    1 if sup["rz"] else 0,
                )
            # Translational / rotational springs via zeroLength element
            sk = [
                (1, sup.get("kx_kN_m")),
                (2, sup.get("ky_kN_m")),
                (3, sup.get("kz_kN_m")),
                (4, sup.get("krx_kNm_rad")),
                (5, sup.get("kry_kNm_rad")),
                (6, sup.get("krz_kNm_rad")),
            ]
            active_sk = [(dof, float(val)) for dof, val in sk if val is not None and float(val) > 0]
            if active_sk:
                g_tag = 900000 + ntag
                nd = nodes[sup["node_id"]]
                ops.node(g_tag, float(nd["x"]), float(nd["y"]), float(nd["z"]))
                ops.fix(g_tag, 1, 1, 1, 1, 1, 1)
                mat_tags = []
                dof_list = []
                for dof, kval in active_sk:
                    mtag = spring_ele_tag
                    spring_ele_tag += 1
                    ops.uniaxialMaterial("Elastic", mtag, kval)
                    mat_tags.append(mtag)
                    dof_list.append(dof)
                ops.element("zeroLength", spring_ele_tag, g_tag, ntag, "-mat", *mat_tags, "-dir", *dof_list)
                spring_ele_tag += 1

        # Shells (ShellDKGQ) + subgrade springs
        shell_tag = 10000
        for sid, sh in shells.items():
            mat = materials[sh["material_id"]]
            smod = sh["modifiers_strength"]
            a_fac = float(smod.get("A_factor", 1.0)) if limit_state == "STRENGTH" else 1.0
            i_fac = float(smod.get("Ix_factor", 1.0)) if limit_state == "STRENGTH" else 1.0
            f_bend = math.sqrt(max(i_fac / max(a_fac, 1e-6), 1e-6))
            e_kpa = float(mat["E_MPa"]) * 1000.0 * a_fac / f_bend
            nu = float(mat["nu"])
            rho = (float(mat["density_kg_m3"]) / 1000.0) / f_bend
            t_m = float(sh["thickness_m"]) * f_bend
            sec_tag = shell_tag
            ops.section("ElasticMembranePlateSection", sec_tag, e_kpa, nu, t_m, rho)
            ntags = [node_tags[nid] for nid in sh["node_ids"][:4]]
            ops.element("ShellDKGQ", shell_tag, *ntags, sec_tag)
            shell_tag += 1

            sub_k = sh.get("soil_subgrade_kN_m3")
            if sub_k and float(sub_k) > 0:
                # Tributary vertical spring per corner node
                pts = [nodes[nid] for nid in sh["node_ids"][:4]]
                area = 0.5 * abs(
                    sum(pts[i]["x"] * pts[(i + 1) % 4]["y"] - pts[(i + 1) % 4]["x"] * pts[i]["y"] for i in range(4))
                )
                kz_node = float(sub_k) * area / 4.0
                for nid in sh["node_ids"][:4]:
                    nt = node_tags[nid]
                    gt = 950000 + spring_ele_tag
                    nd = nodes[nid]
                    ops.node(gt, float(nd["x"]), float(nd["y"]), float(nd["z"]))
                    ops.fix(gt, 1, 1, 1, 1, 1, 1)
                    ops.uniaxialMaterial("Elastic", spring_ele_tag, kz_node)
                    ops.element("zeroLength", spring_ele_tag + 1, gt, nt, "-mat", spring_ele_tag, "-dir", 3)
                    spring_ele_tag += 2

        # 1D Frame elements (subdivide into 4 segments in P_DELTA so OpenSees captures P-delta + P-Delta)
        ele_tags: dict[str, list[int]] = {}
        pinned_members: set[str] = set()
        transf_type = "PDelta" if analysis_type == "P_DELTA" else "Linear"
        next_sub_node = 900000
        next_ele_id = 1
        for idx, (mid, m) in enumerate(members.items(), start=1):
            ni, nj = nodes[m["i_node"]], nodes[m["j_node"]]
            mat = materials[m["material_id"]]
            sec = sections[m["section_id"]]
            mods = sec["modifiers_strength"] if limit_state == "STRENGTH" else sec["modifiers_service"]

            e_kpa = float(mat["E_MPa"]) * 1000.0
            g_kpa = (float(mat["G_MPa"]) * 1000.0) if mat.get("G_MPa") else (e_kpa / (2.0 * (1.0 + float(mat["nu"]))))
            t3 = (float(sec.get("depth_mm") or 300.0)) / 1000.0
            t2 = (float(sec.get("width_mm") or 200.0)) / 1000.0
            a_m2 = ((float(sec["A_mm2"]) * 1e-6) if sec.get("A_mm2") else (t3 * t2)) * float(mods["A_factor"])
            iy_m4 = ((float(sec["Ix_mm4"]) * 1e-12) if sec.get("Ix_mm4") else (t2 * t3 ** 3 / 12.0)) * float(mods["Ix_factor"])
            iz_m4 = ((float(sec["Iy_mm4"]) * 1e-12) if sec.get("Iy_mm4") else (t3 * t2 ** 3 / 12.0)) * float(mods["Iy_factor"])
            j_m4 = ((float(sec["J_mm4"]) * 1e-12) if sec.get("J_mm4") else max(min(iy_m4, iz_m4) * 0.05, 1e-8)) * float(mods["J_factor"])

            vx, vy, vz = _compute_vecxz(ni, nj, float(m.get("beta_angle_deg", 0.0)))
            ops.geomTransf(transf_type, idx, vx, vy, vz)
            rel = m.get("releases", {})
            is_pinned = bool(rel.get("start_my") and rel.get("start_mz") and rel.get("end_my") and rel.get("end_mz"))
            if is_pinned:
                pinned_members.add(mid)
            n_sub = 4 if (analysis_type == "P_DELTA" and not is_pinned) else 1
            j_eff, iy_eff, iz_eff = (j_m4 * 1e-6, iy_m4 * 1e-6, iz_m4 * 1e-6) if is_pinned else (j_m4, iy_m4, iz_m4)

            sub_eids: list[int] = []
            prev_n = node_tags[m["i_node"]]
            for s in range(1, n_sub + 1):
                if s == n_sub:
                    cur_n = node_tags[m["j_node"]]
                else:
                    cur_n = next_sub_node
                    next_sub_node += 1
                    frac = s / n_sub
                    ops.node(
                        cur_n,
                        float(ni["x"]) + frac * (float(nj["x"]) - float(ni["x"])),
                        float(ni["y"]) + frac * (float(nj["y"]) - float(ni["y"])),
                        float(ni["z"]) + frac * (float(nj["z"]) - float(ni["z"])),
                    )
                ops.element("elasticBeamColumn", next_ele_id, prev_n, cur_n, a_m2, e_kpa, g_kpa, j_eff, iy_eff, iz_eff, idx)
                sub_eids.append(next_ele_id)
                next_ele_id += 1
                prev_n = cur_n
            ele_tags[mid] = sub_eids

        ops.timeSeries("Constant", 1)
        ops.pattern("Plain", 1, 1)

        for nid, fvec in cdata["nodal_forces"].items():
            ops.load(node_tags[nid], *[float(x) for x in fvec])

        for mid, w_local in cdata["member_dist_local"].items():
            if mid in pinned_members:
                m = members[mid]
                ni, nj = nodes[m["i_node"]], nodes[m["j_node"]]
                L = math.sqrt((nj["x"] - ni["x"]) ** 2 + (nj["y"] - ni["y"]) ** 2 + (nj["z"] - ni["z"]) ** 2)
                wg = cdata.get("member_dist_global", {}).get(mid, [0.0, 0.0, 0.0])
                for end_nid in (m["i_node"], m["j_node"]):
                    ops.load(node_tags[end_nid], 0.5 * float(wg[0]) * L, 0.5 * float(wg[1]) * L, 0.5 * float(wg[2]) * L, 0.0, 0.0, 0.0)
                continue
            # OpenSees eleLoad beamUniform takes (Wy, Wz, Wx) in local coords
            for etag in ele_tags[mid]:
                ops.eleLoad("-ele", etag, "-type", "-beamUniform", float(w_local[1]), float(w_local[2]), float(w_local[0]))

        seg_pts_by_ele: dict[int, list[tuple[float, float, float]]] = {}
        for pt in cdata.get("member_pts", []):
            mid = pt["member_id"]
            sub_eids = ele_tags[mid]
            r = float(pt["x_ratio"])
            if mid in pinned_members:
                m = members[mid]
                pg = pt["global"]
                ops.load(node_tags[m["i_node"]], (1.0 - r) * pg[0], (1.0 - r) * pg[1], (1.0 - r) * pg[2], 0.0, 0.0, 0.0)
                ops.load(node_tags[m["j_node"]], r * pg[0], r * pg[1], r * pg[2], 0.0, 0.0, 0.0)
                continue
            n_sub = len(sub_eids)
            seg_idx = min(int(r * n_sub), n_sub - 1)
            local_r = max(0.0, min(1.0, r * n_sub - seg_idx))
            etag = sub_eids[seg_idx]
            pl = pt["local"]
            # OpenSees eleLoad beamPoint takes (Py, Pz, xL, Px) in local coords
            ops.eleLoad("-ele", etag, "-type", "-beamPoint", float(pl[1]), float(pl[2]), float(local_r), float(pl[0]))
            seg_pts_by_ele.setdefault(etag, []).append((float(pl[1]), float(pl[2]), float(local_r)))

        ops.system("BandGeneral")
        ops.numberer("RCM")
        ops.constraints("Plain")
        ops.integrator("LoadControl", 1.0)
        ops.algorithm("Linear" if analysis_type == "LINEAR" else "Newton")
        ops.analysis("Static")
        ops.analyze(1)
        ops.reactions()

        disps: dict[str, dict[str, float]] = {}
        for nid, ntag in node_tags.items():
            u = ops.nodeDisp(ntag)
            disps[nid] = {"dx_mm": u[0] * 1000.0, "dy_mm": u[1] * 1000.0, "dz_mm": u[2] * 1000.0}

        rxns: dict[str, dict[str, float]] = {}
        for sup in supports.values():
            nid = sup["node_id"]
            ntag = node_tags[nid]
            r = ops.nodeReaction(ntag)
            u = ops.nodeDisp(ntag)
            fx_s = float(sup["kx_kN_m"]) * (-u[0]) if sup.get("kx_kN_m") else 0.0
            fy_s = float(sup["ky_kN_m"]) * (-u[1]) if sup.get("ky_kN_m") else 0.0
            fz_s = float(sup["kz_kN_m"]) * (-u[2]) if sup.get("kz_kN_m") else 0.0
            mx_s = float(sup["krx_kNm_rad"]) * (-u[3]) if sup.get("krx_kNm_rad") else 0.0
            my_s = float(sup["kry_kNm_rad"]) * (-u[4]) if sup.get("kry_kNm_rad") else 0.0
            mz_s = float(sup["krz_kNm_rad"]) * (-u[5]) if sup.get("krz_kNm_rad") else 0.0
            rxns[nid] = {
                "fx_kN": r[0] + fx_s, "fy_kN": r[1] + fy_s, "fz_kN": r[2] + fz_s,
                "mx_kNm": r[3] + mx_s, "my_kNm": r[4] + my_s, "mz_kNm": r[5] + mz_s,
            }

        for sh in shells.values():
            sub_k = sh.get("soil_subgrade_kN_m3")
            if sub_k and float(sub_k) > 0:
                pts = [nodes[nid] for nid in sh["node_ids"][:4]]
                area = 0.5 * abs(
                    sum(pts[i]["x"] * pts[(i + 1) % 4]["y"] - pts[(i + 1) % 4]["x"] * pts[i]["y"] for i in range(4))
                )
                kz_node = float(sub_k) * area / 4.0
                for nid in sh["node_ids"][:4]:
                    u = ops.nodeDisp(node_tags[nid])
                    if nid not in rxns:
                        rxns[nid] = {"fx_kN": 0.0, "fy_kN": 0.0, "fz_kN": 0.0, "mx_kNm": 0.0, "my_kNm": 0.0, "mz_kNm": 0.0}
                    rxns[nid]["fz_kN"] += -kz_node * u[2]

        m_forces: dict[str, dict[str, float]] = {}
        for mid, sub_eids in ele_tags.items():
            m = members[mid]
            ni, nj = nodes[m["i_node"]], nodes[m["j_node"]]
            L = math.sqrt((nj["x"] - ni["x"]) ** 2 + (nj["y"] - ni["y"]) ** 2 + (nj["z"] - ni["z"]) ** 2)
            L_seg = L / len(sub_eids)
            w_loc = cdata["member_dist_local"].get(mid, [0.0, 0.0, 0.0])
            wy_l, wz_l = float(w_loc[1]), float(w_loc[2])
            p_max = vy_max = vz_max = my_max = mz_max = 0.0
            if mid in pinned_members:
                lf = ops.eleResponse(sub_eids[0], "localForce")
                p_max = max(abs(lf[0]), abs(lf[6]))
                vy_max = abs(wy_l) * L / 2.0
                vz_max = abs(wz_l) * L / 2.0
                my_max = abs(wz_l) * (L ** 2) / 8.0
                mz_max = abs(wy_l) * (L ** 2) / 8.0
            else:
                for etag in sub_eids:
                    lf = ops.eleResponse(etag, "localForce")
                    p_max = max(p_max, abs(lf[0]), abs(lf[6]))
                    vy_max = max(vy_max, abs(lf[1]), abs(lf[7]))
                    vz_max = max(vz_max, abs(lf[2]), abs(lf[8]))
                    pts_here = seg_pts_by_ele.get(etag, [])
                    stations = sorted({0.0, 0.25, 0.5, 0.75, 1.0} | {u for _, _, u in pts_here})
                    for t in stations:
                        my_pt = sum((-pz) * L_seg * (t * (1.0 - u) if t <= u else u * (1.0 - t)) for _, pz, u in pts_here)
                        mz_pt = sum((-py) * L_seg * (t * (1.0 - u) if t <= u else u * (1.0 - t)) for py, _, u in pts_here)
                        my_max = max(
                            my_max,
                            abs((1.0 - t) * lf[4] + t * (-lf[10]) + (-wz_l) * (L_seg ** 2) * t * (1.0 - t) / 2.0 + my_pt),
                        )
                        mz_max = max(
                            mz_max,
                            abs((1.0 - t) * (-lf[5]) + t * lf[11] + (-wy_l) * (L_seg ** 2) * t * (1.0 - t) / 2.0 + mz_pt),
                        )
            m_forces[mid] = {
                "P_max_abs_kN": p_max,
                "Vy_max_abs_kN": vy_max,
                "Vz_max_abs_kN": vz_max,
                "My_max_abs_kNm": my_max,
                "Mz_max_abs_kNm": mz_max,
            }

        results["combos"][cname] = {
            "displacements": disps,
            "reactions": rxns,
            "member_forces": m_forces,
        }
    ops.wipe()
    return results


if __name__ == "__main__":
    payload = json.loads(sys.stdin.read())
    out = solve_opensees_from_payload(payload)
    sys.stdout.write(json.dumps(out))
