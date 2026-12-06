"""Topology, stability, physical-property & No-Silent-Assumptions validators for StructModel IR."""

from __future__ import annotations

import math
from collections import deque
from pydantic import BaseModel, Field
from shapely.geometry import Polygon

from .schema import AreaLoad, MemberDistributedLoad, MemberPointLoad, NodalLoad, StructModel


class ValidationReport(BaseModel):
    """Structured validation outcome."""

    passed: bool
    errors: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    missing_or_invalid_inputs: list[str] = Field(default_factory=list)


def _point_to_segment_distance_and_t(
    px: float, py: float, pz: float,
    ax: float, ay: float, az: float,
    bx: float, by: float, bz: float,
) -> tuple[float, float]:
    abx, aby, abz = bx - ax, by - ay, bz - az
    len_sq = abx * abx + aby * aby + abz * abz
    if len_sq < 1e-12:
        return math.sqrt((px - ax) ** 2 + (py - ay) ** 2 + (pz - az) ** 2), 0.0
    t = ((px - ax) * abx + (py - ay) * aby + (pz - az) * abz) / len_sq
    cx, cy, cz = ax + t * abx, ay + t * aby, az + t * abz
    dist = math.sqrt((px - cx) ** 2 + (py - cy) ** 2 + (pz - cz) ** 2)
    return dist, t


def validate_topology(model: StructModel) -> ValidationReport:
    """Verify structural graph integrity, connectivity, stability, and physical properties."""
    errors: list[str] = []
    warnings: list[str] = []
    referenced_nodes: set[str] = set()
    adj: dict[str, set[str]] = {nid: set() for nid in model.nodes}

    # 0. Validate materials & sections
    for mat_id, mat in model.materials.items():
        if mat.E_MPa <= 0:
            errors.append(f"Material '{mat_id}': E_MPa must be > 0 (got {mat.E_MPa})")
        if not (0.0 <= mat.nu < 0.5):
            errors.append(f"Material '{mat_id}': nu must be in [0, 0.5) (got {mat.nu})")
        if mat.density_kg_m3 < 0:
            errors.append(f"Material '{mat_id}': density_kg_m3 must be >= 0 (got {mat.density_kg_m3})")

    for sec_id, sec in model.sections.items():
        for attr in ("A_mm2", "Ix_mm4", "Iy_mm4", "width_mm", "depth_mm"):
            val = getattr(sec, attr)
            if val is not None and val <= 0:
                errors.append(f"Section '{sec_id}': {attr} must be > 0 (got {val})")

    # 1. Validate 1D members
    for mid, m in model.members.items():
        if m.i_node not in model.nodes:
            errors.append(f"Member '{mid}': dangling i_node '{m.i_node}'")
        if m.j_node not in model.nodes:
            errors.append(f"Member '{mid}': dangling j_node '{m.j_node}'")
        if m.section_id not in model.sections:
            errors.append(f"Member '{mid}': dangling section_id '{m.section_id}'")
        if m.material_id not in model.materials:
            errors.append(f"Member '{mid}': dangling material_id '{m.material_id}'")
        if m.releases.start_tx and m.releases.end_tx:
            errors.append(f"Member '{mid}': torsion spin instability (both start_tx and end_tx released).")
        if m.i_node == m.j_node:
            errors.append(f"Member '{mid}': self-loop (i_node == j_node == '{m.i_node}')")
        elif m.i_node in model.nodes and m.j_node in model.nodes:
            length = model.member_length_m(mid)
            if length < 1e-6:
                errors.append(f"Member '{mid}': zero-length member ({length:.2e} m)")
            adj[m.i_node].add(m.j_node)
            adj[m.j_node].add(m.i_node)
        referenced_nodes.add(m.i_node)
        referenced_nodes.add(m.j_node)

    # 1a. Duplicate-member guard (two members sharing identical unordered endpoints)
    seen_pairs: dict[tuple[str, str], str] = {}
    for mid, m in model.members.items():
        if m.i_node != m.j_node:
            pair = (m.i_node, m.j_node) if m.i_node < m.j_node else (m.j_node, m.i_node)
            if pair in seen_pairs:
                errors.append(
                    f"Duplicate member '{mid}' shares endpoints {pair} with '{seen_pairs[pair]}'."
                )
            else:
                seen_pairs[pair] = mid

    # 1b. T-junction / unsplit member detection
    for mid, m in model.members.items():
        if m.i_node not in model.nodes or m.j_node not in model.nodes or m.i_node == m.j_node:
            continue
        ni, nj = model.nodes[m.i_node], model.nodes[m.j_node]
        for nid, np in model.nodes.items():
            if nid in (m.i_node, m.j_node):
                continue
            dist, t = _point_to_segment_distance_and_t(
                np.x, np.y, np.z, ni.x, ni.y, ni.z, nj.x, nj.y, nj.z
            )
            if dist < 1e-3 and 1e-4 < t < 1.0 - 1e-4:
                errors.append(
                    f"Unsplit T-junction: node '{nid}' lies on member '{mid}' without splitting it."
                )

    # 1c. Validate DesignGroups
    for gid, dg in model.design_groups.items():
        if not dg.member_ids:
            errors.append(f"DesignGroup '{gid}': empty member_ids.")
            continue
        missing_m = [mid for mid in dg.member_ids if mid not in model.members]
        if missing_m:
            errors.append(f"DesignGroup '{gid}': dangling member_ids {missing_m}")
            continue
        if len(dg.member_ids) > 1:
            # Check contiguity: induced subgraph of nodes in dg must be connected
            dg_nodes: set[str] = set()
            dg_adj: dict[str, set[str]] = {}
            for mid in dg.member_ids:
                mm = model.members[mid]
                dg_nodes.update((mm.i_node, mm.j_node))
                dg_adj.setdefault(mm.i_node, set()).add(mm.j_node)
                dg_adj.setdefault(mm.j_node, set()).add(mm.i_node)
            start_n = next(iter(dg_nodes))
            seen: set[str] = {start_n}
            q = deque([start_n])
            while q:
                cur = q.popleft()
                for nxt in dg_adj.get(cur, ()):
                    if nxt not in seen:
                        seen.add(nxt)
                        q.append(nxt)
            if len(seen) != len(dg_nodes):
                errors.append(f"DesignGroup '{gid}': member_ids are not contiguous.")

    # 2. Validate 2D shells & coplanar overlap
    horizontal_shells: list[tuple[str, float, Polygon]] = []
    for sid, sh in model.shells.items():
        if sh.material_id not in model.materials:
            errors.append(f"Shell '{sid}': dangling material_id '{sh.material_id}'")
        if sh.thickness_m <= 0:
            errors.append(f"Shell '{sid}': thickness_m must be > 0 (got {sh.thickness_m})")
        distinct_nodes: list[str] = []
        for nid in sh.node_ids:
            if nid not in model.nodes:
                errors.append(f"Shell '{sid}': dangling node_id '{nid}'")
            if nid not in distinct_nodes:
                distinct_nodes.append(nid)
            referenced_nodes.add(nid)
        if len(distinct_nodes) < 3:
            errors.append(f"Shell '{sid}': requires >= 3 distinct nodes (got {len(distinct_nodes)})")
        elif all(nid in model.nodes for nid in distinct_nodes):
            for k in range(len(distinct_nodes)):
                u = distinct_nodes[k]
                v = distinct_nodes[(k + 1) % len(distinct_nodes)]
                adj[u].add(v)
                adj[v].add(u)
            zs = [model.nodes[nid].z for nid in distinct_nodes]
            if max(zs) - min(zs) < 1e-3 and (
                sh.role in ("SLAB", "PLATE") or sh.soil_subgrade_kN_m3 is not None
            ):
                poly = Polygon([(model.nodes[nid].x, model.nodes[nid].y) for nid in distinct_nodes])
                if poly.is_valid and poly.area > 1e-6:
                    horizontal_shells.append((sid, sum(zs) / len(zs), poly))

    for i in range(len(horizontal_shells)):
        sid_a, z_a, poly_a = horizontal_shells[i]
        for j in range(i + 1, len(horizontal_shells)):
            sid_b, z_b, poly_b = horizontal_shells[j]
            if abs(z_a - z_b) < 1e-3:
                inter_area = poly_a.intersection(poly_b).area
                if inter_area > 1e-2:
                    errors.append(
                        f"Overlapping coplanar shells '{sid_a}' and '{sid_b}' at z={z_a:.2f} m "
                        f"(overlap={inter_area:.3f} m² > 0.01 m²)."
                    )

    # 3. Validate supports & 3D stability
    if not model.supports:
        errors.append("No supports defined in model (unconstrained 3D rigid body).")
    total_restrained_dofs = 0
    support_node_ids: set[str] = set()
    for key, sup in model.supports.items():
        if sup.node_id not in model.nodes:
            errors.append(f"Support '{key}': dangling node_id '{sup.node_id}'")
        else:
            support_node_ids.add(sup.node_id)
        referenced_nodes.add(sup.node_id)
        total_restrained_dofs += sum(
            1 for flag in (sup.dx, sup.dy, sup.dz, sup.rx, sup.ry, sup.rz) if flag
        )
        total_restrained_dofs += sum(
            1
            for k_val in (
                sup.kx_kN_m,
                sup.ky_kN_m,
                sup.kz_kN_m,
                sup.krx_kNm_rad,
                sup.kry_kNm_rad,
                sup.krz_kNm_rad,
            )
            if k_val is not None and k_val > 0
        )

    if model.supports and total_restrained_dofs < 6:
        errors.append(
            f"Insufficient 3D boundary restraints: {total_restrained_dofs} DOFs restrained (< 6 required)."
        )

    # 3b. Collinear pinned supports check
    valid_sup_nodes = [model.nodes[nid] for nid in support_node_ids if nid in model.nodes]
    if len(valid_sup_nodes) >= 2:
        # Find farthest pair of support nodes to define the candidate line
        p1, p2 = valid_sup_nodes[0], valid_sup_nodes[1]
        max_d2 = -1.0
        for a in range(len(valid_sup_nodes)):
            for b in range(a + 1, len(valid_sup_nodes)):
                na, nb = valid_sup_nodes[a], valid_sup_nodes[b]
                d2 = (nb.x - na.x) ** 2 + (nb.y - na.y) ** 2 + (nb.z - na.z) ** 2
                if d2 > max_d2:
                    max_d2 = d2
                    p1, p2 = na, nb
        if max_d2 > 1e-12:
            max_perp = max(
                _point_to_segment_distance_and_t(
                    n.x, n.y, n.z, p1.x, p1.y, p1.z, p2.x, p2.y, p2.z
                )[0]
                for n in valid_sup_nodes
            )
            if max_perp < 1e-3:
                # All supports are collinear along u = (p2 - p1)/|p2 - p1|
                line_len = math.sqrt(max_d2)
                ux = abs(p2.x - p1.x) / line_len
                uy = abs(p2.y - p1.y) / line_len
                uz = abs(p2.z - p1.z) / line_len
                has_rot_x = any(s.rx or (s.krx_kNm_rad or 0) > 0 for s in model.supports.values())
                has_rot_y = any(s.ry or (s.kry_kNm_rad or 0) > 0 for s in model.supports.values())
                has_rot_z = any(s.rz or (s.krz_kNm_rad or 0) > 0 for s in model.supports.values())
                restrained_about_line = (
                    (ux <= 1e-4 or has_rot_x)
                    and (uy <= 1e-4 or has_rot_y)
                    and (uz <= 1e-4 or has_rot_z)
                )
                if not restrained_about_line:
                    errors.append(
                        "Rigid-body mechanism: all supports are collinear with no rotational restraint about the support axis."
                    )

    # 3c. Graph connectivity BFS — catch floating / disconnected components
    visited: set[str] = set()
    for nid in model.nodes:
        if nid in visited or not adj.get(nid):
            continue
        comp: set[str] = {nid}
        q = deque([nid])
        while q:
            cur = q.popleft()
            for nxt in adj.get(cur, ()):
                if nxt not in comp:
                    comp.add(nxt)
                    q.append(nxt)
        visited.update(comp)
        if not (comp & support_node_ids):
            sample = sorted(comp)[:5]
            errors.append(
                f"Floating disconnected sub-structure ({len(comp)} nodes, e.g. {sample}) has no path to any support."
            )

    # 4. Validate loads & combinations
    for idx, ld in enumerate(model.loads):
        if ld.case not in model.load_cases:
            errors.append(f"Load[{idx}]: dangling load case '{ld.case}'")
        if isinstance(ld, NodalLoad):
            if ld.node_id not in model.nodes:
                errors.append(f"Load[{idx}] (nodal): dangling node_id '{ld.node_id}'")
        elif isinstance(ld, MemberDistributedLoad):
            if ld.member_id not in model.members:
                errors.append(f"Load[{idx}] (member_dist): dangling member_id '{ld.member_id}'")
            if not (0.0 <= ld.x1_ratio < ld.x2_ratio <= 1.0):
                errors.append(
                    f"Load[{idx}] (member_dist): invalid ratios x1={ld.x1_ratio}, x2={ld.x2_ratio}"
                )
        elif isinstance(ld, MemberPointLoad):
            if ld.member_id not in model.members:
                errors.append(f"Load[{idx}] (member_point): dangling member_id '{ld.member_id}'")
            if not (0.0 <= ld.x_ratio <= 1.0):
                errors.append(f"Load[{idx}] (member_point): invalid x_ratio={ld.x_ratio}")
        elif isinstance(ld, AreaLoad):
            if ld.shell_id not in model.shells:
                errors.append(f"Load[{idx}] (area): dangling shell_id '{ld.shell_id}'")

    for comb in model.combinations:
        if not comb.factors:
            errors.append(f"LoadCombination '{comb.name}': empty factors dict.")
        for cname in comb.factors:
            if cname not in model.load_cases:
                errors.append(f"LoadCombination '{comb.name}': dangling load case '{cname}'")

    # 5. Warnings: orphan nodes & coincident nodes
    for nid in model.nodes:
        if nid not in referenced_nodes:
            warnings.append(f"Orphan node '{nid}' is not referenced by any member, shell, or support.")

    node_list = list(model.nodes.values())
    for i in range(len(node_list)):
        ni = node_list[i]
        for j in range(i + 1, len(node_list)):
            nj = node_list[j]
            dist = math.sqrt((nj.x - ni.x) ** 2 + (nj.y - ni.y) ** 2 + (nj.z - ni.z) ** 2)
            if dist < 1e-4:
                warnings.append(
                    f"Coincident nodes '{ni.id}' and '{nj.id}' (distance={dist:.2e} m < 1e-4 m)."
                )

    return ValidationReport(passed=len(errors) == 0, errors=errors, warnings=warnings)


def validate_analysis_readiness(
    model: StructModel,
    require_wind: bool = True,
    require_soil: bool = False,
    require_seismic: bool = False,
) -> ValidationReport:
    """Run topology validation and enforce No-Silent-Assumptions on critical engineering inputs."""
    topo = validate_topology(model)
    errors = list(topo.errors)
    warnings = list(topo.warnings)
    missing: list[str] = []

    has_seismic_case = any(lc.category == "SEISMIC" for lc in model.load_cases.values())
    enforce_seismic = require_seismic or has_seismic_case

    if require_wind:
        if model.site.wind_speed_kmh is None or model.site.wind_speed_kmh <= 0:
            missing.append("wind_speed_kmh")
            errors.append("Missing or non-positive site.wind_speed_kmh (no silent default allowed).")
        if model.site.exposure_category not in ("B", "C", "D"):
            missing.append("exposure_category")
            errors.append("Missing or invalid site.exposure_category (must be B, C, or D).")

    if enforce_seismic:
        if model.site.seismic_sds is None or model.site.seismic_sds <= 0:
            missing.append("seismic_sds")
            errors.append("Missing or non-positive site.seismic_sds for SEISMIC load case.")
        if model.site.seismic_sd1 is None or model.site.seismic_sd1 <= 0:
            missing.append("seismic_sd1")
            errors.append("Missing or non-positive site.seismic_sd1 for SEISMIC load case.")

    if require_soil and (model.site.soil_bearing_kpa is None or model.site.soil_bearing_kpa <= 0):
        missing.append("soil_bearing_kpa")
        errors.append("Missing or non-positive site.soil_bearing_kpa (no silent default allowed).")

    if not model.members and not model.shells:
        errors.append("Model has no structural members or shells to analyze.")

    if not model.load_cases:
        errors.append("Model has no load_cases defined.")

    cases_with_loads = {ld.case for ld in model.loads}
    referenced_in_combos = {c for comb in model.combinations for c in comb.factors}
    for cname in sorted(referenced_in_combos):
        lc = model.load_cases.get(cname)
        if lc and lc.self_weight_multiplier == 0.0 and cname not in cases_with_loads:
            warnings.append(
                f"LoadCase '{cname}' is referenced in combinations but has self_weight_multiplier=0 and zero assigned loads."
            )

    return ValidationReport(
        passed=len(errors) == 0,
        errors=errors,
        warnings=warnings,
        missing_or_invalid_inputs=missing,
    )
