"""Atomic Structural MCP Server (JSON-RPC 2.0) backed by versioned ModelStore."""

from __future__ import annotations

import inspect
import json
import sys
from pathlib import Path
from typing import Any, Callable, Optional

from pydantic import TypeAdapter

from .design.aci318 import (
    check_rc_beam_flexure_component,
    check_rc_beam_shear_component,
    check_rc_column_axial_component,
    check_rc_model,
)
from .design.aisc360 import (
    builtup_i_section_props,
    check_steel_compression_e3,
    check_steel_flexure_f2,
    check_steel_model,
    check_steel_shear_g2,
)
from .design.base_plate import check_base_plate_dg1
from .design.foundations import (
    check_footing_stability_and_shear,
    check_pad_punching_and_oneway,
    size_square_pad_footing,
)
from .design.sbc301_loads import (
    approx_fundamental_period,
    compute_seismic_elf,
    compute_wind_qz,
    compute_wind_wall_pressure,
)
from .exporters.safe import export_f2k
from .exporters.sap2000 import export_s2k
from .ir.schema import (
    DesignGroup,
    LoadCase,
    LoadCombination,
    MaterialSpec,
    Member1D,
    Node3D,
    SectionSpec,
    Shell2D,
    SiteContext,
    StructModel,
    SupportSpec,
    LoadAssignment,
)
from .ir.store import ModelStore
from .ir.validators import validate_analysis_readiness
from .solver.dual_solver import SolverResults, run_dual_solver

_LOAD_ADAPTER = TypeAdapter(LoadAssignment)


def _coerce_map(items: Any, cls: type, id_field: str = "id") -> dict[str, Any]:
    """Accept either {id: obj_or_dict} or [obj_or_dict, ...] and return {id: cls}."""
    if not items:
        return {}
    out: dict[str, Any] = {}
    if isinstance(items, dict):
        for k, v in items.items():
            obj = v if isinstance(v, cls) else cls.model_validate(v)
            out[str(k)] = obj
        return out
    if isinstance(items, list):
        for v in items:
            obj = v if isinstance(v, cls) else cls.model_validate(v)
            out[str(getattr(obj, id_field))] = obj
        return out
    raise TypeError(f"Expected dict or list for {cls.__name__}, got {type(items).__name__}")


class AtomicStructuralMCPServer:
    """Deterministic MCP / JSON-RPC 2.0 server exposing the Atomic Structural Kernel."""

    def __init__(self, storage_dir: Optional[Path] = None) -> None:
        self.store = ModelStore(storage_dir=storage_dir)
        self._solver_cache: dict[tuple[str, int], SolverResults] = {}
        self._tools: dict[str, Callable[..., dict[str, Any]]] = {
            "create_model": self.create_model,
            "build_struct_model": self.build_struct_model,
            "add_materials_and_sections": self.add_materials_and_sections,
            "add_nodes": self.add_nodes,
            "add_members": self.add_members,
            "add_shells": self.add_shells,
            "add_supports": self.add_supports,
            "assign_loads_and_combos": self.assign_loads_and_combos,
            "rollback_model": self.rollback_model,
            "get_model_summary": self.get_model_summary,
            "validate_model": self.validate_model,
            "solve_model": self.solve_model,
            "check_code_compliance": self.check_code_compliance,
            "export_csi_artifacts": self.export_csi_artifacts,
            "compute_wind_pressure_sbc301": self.compute_wind_pressure_sbc301,
            "compute_seismic_base_shear_sbc301": self.compute_seismic_base_shear_sbc301,
            "check_steel_member_aisc360": self.check_steel_member_aisc360,
            "check_rc_member_sbc304": self.check_rc_member_sbc304,
            "check_base_plate_aisc": self.check_base_plate_aisc,
            "check_pad_footing_sbc303": self.check_pad_footing_sbc303,
        }

    # ── Atomic Modeling Tools ──────────────────────────────────────────────────

    def create_model(
        self,
        model_id: str,
        name: str,
        code_standard: str = "SBC_2018",
        site_context: Optional[dict[str, Any] | SiteContext] = None,
    ) -> dict[str, Any]:
        site = (
            site_context
            if isinstance(site_context, SiteContext)
            else SiteContext.model_validate(site_context or {})
        )
        model = StructModel(
            model_id=model_id,
            name=name,
            code_standard=code_standard,
            site=site,
        )
        self.store.create(model, note="create_model")
        return self.store.summary(model_id)

    def build_struct_model(
        self,
        model_id: str,
        name: str,
        code_standard: str = "SBC_2018",
        site: Optional[dict[str, Any]] = None,
        materials: Optional[dict[str, Any] | list[Any]] = None,
        sections: Optional[dict[str, Any] | list[Any]] = None,
        nodes: Optional[dict[str, Any] | list[Any]] = None,
        members: Optional[dict[str, Any] | list[Any]] = None,
        design_groups: Optional[dict[str, Any] | list[Any]] = None,
        shells: Optional[dict[str, Any] | list[Any]] = None,
        supports: Optional[dict[str, Any] | list[Any]] = None,
        load_cases: Optional[dict[str, Any] | list[Any]] = None,
        loads: Optional[list[Any]] = None,
        combinations: Optional[list[Any]] = None,
        require_wind: bool = True,
        require_soil: bool = False,
    ) -> dict[str, Any]:
        """Atomically build a complete StructModel in v1 and run validate_analysis_readiness."""
        model = StructModel(
            model_id=model_id,
            name=name,
            code_standard=code_standard,
            site=SiteContext.model_validate(site or {}),
            materials=_coerce_map(materials, MaterialSpec, "id"),
            sections=_coerce_map(sections, SectionSpec, "id"),
            nodes=_coerce_map(nodes, Node3D, "id"),
            members=_coerce_map(members, Member1D, "id"),
            design_groups=_coerce_map(design_groups, DesignGroup, "id"),
            shells=_coerce_map(shells, Shell2D, "id"),
            supports=_coerce_map(supports, SupportSpec, "node_id"),
            load_cases=_coerce_map(load_cases, LoadCase, "name"),
            loads=[_LOAD_ADAPTER.validate_python(x) for x in (loads or [])],
            combinations=[
                (c if isinstance(c, LoadCombination) else LoadCombination.model_validate(c))
                for c in (combinations or [])
            ],
        )
        self.store.create(model, note="build_struct_model")
        summary = self.store.summary(model_id)
        readiness = validate_analysis_readiness(model, require_wind=require_wind, require_soil=require_soil)
        summary["validation"] = readiness.model_dump(mode="json")
        return summary

    def add_materials_and_sections(
        self,
        model_id: str,
        materials: Optional[dict[str, Any] | list[Any]] = None,
        sections: Optional[dict[str, Any] | list[Any]] = None,
    ) -> dict[str, Any]:
        m = self.store.get(model_id)
        m.materials.update(_coerce_map(materials, MaterialSpec, "id"))
        m.sections.update(_coerce_map(sections, SectionSpec, "id"))
        self.store.commit(m, note="add_materials_and_sections")
        return self.store.summary(model_id)

    def add_nodes(self, model_id: str, nodes: dict[str, Any] | list[Any]) -> dict[str, Any]:
        m = self.store.get(model_id)
        m.nodes.update(_coerce_map(nodes, Node3D, "id"))
        self.store.commit(m, note="add_nodes")
        return self.store.summary(model_id)

    def add_members(
        self,
        model_id: str,
        members: dict[str, Any] | list[Any],
        design_groups: Optional[dict[str, Any] | list[Any]] = None,
    ) -> dict[str, Any]:
        m = self.store.get(model_id)
        m.members.update(_coerce_map(members, Member1D, "id"))
        if design_groups:
            m.design_groups.update(_coerce_map(design_groups, DesignGroup, "id"))
        self.store.commit(m, note="add_members")
        return self.store.summary(model_id)

    def add_shells(self, model_id: str, shells: dict[str, Any] | list[Any]) -> dict[str, Any]:
        m = self.store.get(model_id)
        m.shells.update(_coerce_map(shells, Shell2D, "id"))
        self.store.commit(m, note="add_shells")
        return self.store.summary(model_id)

    def add_supports(self, model_id: str, supports: dict[str, Any] | list[Any]) -> dict[str, Any]:
        m = self.store.get(model_id)
        m.supports.update(_coerce_map(supports, SupportSpec, "node_id"))
        self.store.commit(m, note="add_supports")
        return self.store.summary(model_id)

    def assign_loads_and_combos(
        self,
        model_id: str,
        load_cases: Optional[dict[str, Any] | list[Any]] = None,
        loads: Optional[list[Any]] = None,
        combinations: Optional[list[Any]] = None,
    ) -> dict[str, Any]:
        m = self.store.get(model_id)
        if load_cases:
            m.load_cases.update(_coerce_map(load_cases, LoadCase, "name"))
        if loads:
            for item in loads:
                m.loads.append(_LOAD_ADAPTER.validate_python(item))
        if combinations:
            existing = {c.name: idx for idx, c in enumerate(m.combinations)}
            for item in combinations:
                comb = item if isinstance(item, LoadCombination) else LoadCombination.model_validate(item)
                if comb.name in existing:
                    m.combinations[existing[comb.name]] = comb
                else:
                    m.combinations.append(comb)
        self.store.commit(m, note="assign_loads_and_combos")
        return self.store.summary(model_id)

    def rollback_model(self, model_id: str, target_version: int, reason: str = "") -> dict[str, Any]:
        self.store.rollback(model_id, target_version=target_version, note=reason)
        return self.store.summary(model_id)

    def get_model_summary(self, model_id: str, version: Optional[int] = None) -> dict[str, Any]:
        return self.store.summary(model_id, version=version)

    # ── Verification, Solving, Code-Check & Export Tools ───────────────────────

    def validate_model(
        self,
        model_id: str,
        require_wind: bool = True,
        require_soil: bool = False,
    ) -> dict[str, Any]:
        m = self.store.get(model_id)
        report = validate_analysis_readiness(m, require_wind=require_wind, require_soil=require_soil)
        return report.model_dump(mode="json")

    def solve_model(
        self,
        model_id: str,
        require_wind: bool = False,
        require_soil: bool = False,
    ) -> dict[str, Any]:
        m = self.store.get(model_id)
        res = run_dual_solver(m, require_wind=require_wind, require_soil=require_soil)
        if res.passed:
            self._solver_cache[(model_id, m.version)] = res
        return json.loads(json.dumps(res.model_dump(), default=lambda o: o.item() if hasattr(o, "item") else str(o)))

    def _get_or_solve(self, model_id: str) -> tuple[StructModel, SolverResults]:
        m = self.store.get(model_id)
        key = (model_id, m.version)
        if key not in self._solver_cache:
            res = run_dual_solver(m, require_wind=False, require_soil=False)
            if not res.passed:
                raise ValueError(f"Model '{model_id}' v{m.version} failed solver gates: {res.errors}")
            self._solver_cache[key] = res
        return m, self._solver_cache[key]

    def check_code_compliance(
        self,
        model_id: str,
        foundation_plan: Optional[dict[str, Any]] = None,
    ) -> dict[str, Any]:
        m, sres = self._get_or_solve(model_id)

        steel_res: list[dict[str, Any]] = []
        if any(s.kind.startswith("STEEL") for s in m.sections.values()):
            for r in check_steel_model(m, sres):
                d = r.model_dump(mode="json")
                d["dc_ratio"] = d.get("governing_dc", 0.0)
                steel_res.append(d)

        rc_res: list[dict[str, Any]] = []
        if any(s.kind.startswith("RC") for s in m.sections.values()):
            rc_beams, rc_cols = check_rc_model(m, sres)
            for r in rc_beams:
                d = r.model_dump(mode="json")
                d["dc_ratio"] = d.get("shear_dc", 0.0)
                rc_res.append(d)
            for r in rc_cols:
                d = r.model_dump(mode="json")
                d["dc_ratio"] = d.get("biaxial_dc", 0.0)
                rc_res.append(d)
        fdn_res: list[dict[str, Any]] = []
        if m.supports and m.site.soil_bearing_kpa:
            qa = m.site.soil_bearing_kpa
            fp = foundation_plan or {}
            b_m = float(fp.get("B_m", 2.0))
            l_m = float(fp.get("L_m", 2.0))
            thk_m = float(fp.get("thickness_m", 0.55))
            fc_mpa = float(fp.get("fc_mpa", 30.0))
            for sup in m.supports.values():
                nid = sup.node_id
                pu_max = p_srv_max = p_dead = p_uplift = v_lat = m_lat = mx_s = my_s = mu_unbal = 0.0
                for comb in m.combinations:
                    r = sres.base_reactions.get(comb.name, {}).get(nid)
                    if not r:
                        continue
                    fz = float(r.get("fz_kN", 0.0))
                    v_tot = (float(r.get("fx_kN", 0.0)) ** 2 + float(r.get("fy_kN", 0.0)) ** 2) ** 0.5
                    m_tot = (float(r.get("mx_kNm", 0.0)) ** 2 + float(r.get("my_kNm", 0.0)) ** 2) ** 0.5
                    if comb.limit_state == "SERVICE":
                        p_srv_max = max(p_srv_max, fz)
                        mx_s = max(mx_s, abs(float(r.get("mx_kNm", 0.0))))
                        my_s = max(my_s, abs(float(r.get("my_kNm", 0.0))))
                        if "D" in comb.name and "W" not in comb.name and "L" not in comb.name:
                            p_dead = max(p_dead, fz)
                    else:
                        pu_max = max(pu_max, fz)
                        if fz < 0:
                            p_uplift = max(p_uplift, -fz)
                        v_lat = max(v_lat, v_tot)
                        m_lat = max(m_lat, m_tot)
                        mu_unbal = max(mu_unbal, m_tot)
                p_srv_eff = p_srv_max or (pu_max / 1.4 if pu_max > 0 else 0.0)
                p_dead_eff = p_dead or p_srv_eff * 0.7
                fres = check_footing_stability_and_shear(
                    support_id=nid,
                    B_m=b_m,
                    L_m=l_m,
                    thickness_m=thk_m,
                    c1_mm=400.0,
                    c2_mm=400.0,
                    fc_mpa=fc_mpa,
                    qa_kpa=qa,
                    P_dead_kN=p_dead_eff,
                    P_service_kN=p_srv_eff,
                    M_service_x_kNm=mx_s,
                    M_service_y_kNm=my_s,
                    P_uplift_net_kN=p_uplift,
                    V_lat_uls_kN=v_lat,
                    M_lat_uls_kNm=m_lat,
                    Pu_factored_kN=pu_max,
                    Mu_unbalanced_kNm=mu_unbal,
                    water_table_depth_m=m.site.water_table_depth_m,
                )
                d = fres.model_dump(mode="json")
                d["status"] = "PASS" if fres.passed else "FAIL"
                d["dc_ratio"] = round(
                    max(
                        fres.q_max_kPa / max(fres.qa_kPa, 1e-6),
                        fres.punching_dc,
                        fres.oneway_dc,
                        (1.5 / fres.overturning_fs) if fres.overturning_fs < 900 else 0.0,
                    ),
                    4,
                )
                fdn_res.append(d)

        all_items = steel_res + rc_res + fdn_res
        max_dc = max((float(x.get("dc_ratio", 0.0)) for x in all_items), default=0.0)
        failure_modes = [
            f"{x.get('member_id') or x.get('group_id') or x.get('support_id')}: {x.get('governing_check') or x.get('failure_mode') or 'CODE_CHECK_FAIL'} (DC={x.get('dc_ratio')})"
            for x in all_items
            if not (x.get("passed") is True or str(x.get("status", "")).upper() == "PASS")
        ]
        compliance = "PASS" if (all_items and not failure_modes and max_dc <= 1.0) else "FAIL"

        return {
            "model_id": m.model_id,
            "version": m.version,
            "compliance_status": compliance,
            "governing_dc_ratio": round(max_dc, 4),
            "failure_modes": failure_modes,
            "review_status": "PENDING_LICENSED_ENGINEER_REVIEW",
            "steel_checks": steel_res,
            "rc_checks": rc_res,
            "foundation_checks": fdn_res,
        }

    def export_csi_artifacts(
        self,
        model_id: str,
        output_dir: str | Path,
        foundation_plan: Optional[dict[str, Any]] = None,
    ) -> dict[str, Any]:
        m, sres = self._get_or_solve(model_id)
        out_path = Path(output_dir)
        out_path.mkdir(parents=True, exist_ok=True)

        s2k_text = export_s2k(m)
        s2k_file = out_path / f"{m.model_id}.s2k"
        s2k_file.write_text(s2k_text, encoding="utf-8")

        # Solve individual load-pattern reactions so SAFE POINT LOADS are keyed by load_case name
        pattern_rxns = {k: v for k, v in sres.base_reactions.items() if k in m.load_cases}
        missing_pats = [lc for lc in m.load_cases if lc not in pattern_rxns]
        if missing_pats:
            pat_model = m.model_copy(
                update={
                    "combinations": [
                        LoadCombination(name=lc, limit_state="SERVICE", factors={lc: 1.0})
                        for lc in missing_pats
                    ]
                }
            )
            pat_res = run_dual_solver(pat_model, require_wind=False, require_soil=False)
            if not pat_res.passed:
                raise ValueError(f"Per-pattern solve for SAFE export failed: {pat_res.errors}")
            pattern_rxns.update(pat_res.base_reactions)

        f2k_text = export_f2k(m, pattern_rxns, foundation_plan=foundation_plan)
        f2k_file = out_path / f"{m.model_id}.f2k"
        f2k_file.write_text(f2k_text, encoding="utf-8")

        return {
            "model_id": m.model_id,
            "version": m.version,
            "s2k_path": str(s2k_file),
            "s2k_bytes": len(s2k_text.encode("utf-8")),
            "f2k_path": str(f2k_file),
            "f2k_bytes": len(f2k_text.encode("utf-8")),
        }

    # ── Deterministic Component & Loading Tools (SBC 301 / 303 / 304 / 306) ──

    def compute_wind_pressure_sbc301(
        self,
        V_ms: Optional[float] = None,
        exposure: Optional[str] = None,
        z_m: float = 10.0,
        G: float = 0.85,
        Cp_windward: float = 0.8,
        Cp_leeward: float = -0.5,
        GCpi: float = 0.18,
        Kzt: float = 1.0,
        Kd: float = 0.85,
        Ke: float = 1.0,
    ) -> dict[str, Any]:
        """Compute SBC 301-18 / ASCE 7-16 velocity pressure qz and wall pressures; refuses if V_ms or exposure missing."""
        missing = [k for k, v in (("V_ms", V_ms), ("exposure", exposure)) if v is None or str(v).strip() == ""]
        if missing:
            return {
                "status": "REFUSED",
                "refused": True,
                "missing_inputs": missing,
                "review_status": "PENDING_LICENSED_ENGINEER_REVIEW",
            }
        qz_res = compute_wind_qz(float(V_ms), float(z_m), str(exposure).upper(), Kzt=float(Kzt), Kd=float(Kd), Ke=float(Ke))
        qz_val = float(qz_res["qz_kPa"])
        p_ww = compute_wind_wall_pressure(qz_val, float(G), float(Cp_windward), GCpi=float(GCpi))
        p_lw = compute_wind_wall_pressure(qz_val, float(G), float(Cp_leeward), GCpi=float(GCpi))
        return {
            "status": "PASS",
            "Kz": qz_res["Kz"],
            "qz_kPa": qz_val,
            "p_windward_kPa": p_ww["p_kPa"],
            "p_leeward_kPa": p_lw["p_kPa"],
            "review_status": "PENDING_LICENSED_ENGINEER_REVIEW",
        }

    def compute_seismic_base_shear_sbc301(
        self,
        SDS: Optional[float] = None,
        SD1: Optional[float] = None,
        W_kN: Optional[float] = None,
        R: float = 5.0,
        Ie: float = 1.0,
        h_n_m: float = 12.0,
        system: str = "rc_mrf",
        T_s: Optional[float] = None,
        TL: float = 6.0,
    ) -> dict[str, Any]:
        """Compute SBC 301-18 Ch.12 ELF seismic base shear V_kN and Cs; refuses if SDS, SD1, or W_kN missing."""
        missing = [k for k, v in (("SDS", SDS), ("SD1", SD1), ("W_kN", W_kN)) if v is None]
        if missing:
            return {
                "status": "REFUSED",
                "refused": True,
                "missing_inputs": missing,
                "review_status": "PENDING_LICENSED_ENGINEER_REVIEW",
            }
        t_eff = float(T_s) if T_s is not None else approx_fundamental_period(float(h_n_m), system=system)
        res = compute_seismic_elf(float(SDS), float(SD1), float(R), float(Ie), t_eff, float(W_kN), TL=float(TL))
        return {
            "status": "PASS",
            "T_s": round(t_eff, 4),
            **res,
            "review_status": "PENDING_LICENSED_ENGINEER_REVIEW",
        }

    def check_steel_member_aisc360(
        self,
        check_type: str,
        Fy_MPa: float,
        h_mm: float,
        bf_mm: float,
        tf_mm: float,
        tw_mm: float,
        Mu_kNm: float = 0.0,
        Vu_kN: float = 0.0,
        Pu_kN: float = 0.0,
        Lb_m: float = 3.0,
        KL_m: float = 4.0,
        Cb: float = 1.0,
        A_mm2: Optional[float] = None,
        r_min_mm: Optional[float] = None,
    ) -> dict[str, Any]:
        """Deterministic AISC 360-16 / SBC 306 steel member check (flexure+LTB, shear, or compression)."""
        sec = builtup_i_section_props(float(h_mm), float(bf_mm), float(tf_mm), float(tw_mm))
        ct = check_type.lower()
        if ct == "flexure":
            res = check_steel_flexure_f2(sec, float(Fy_MPa), float(Mu_kNm), float(Lb_m), Cb=float(Cb))
        elif ct == "shear":
            res = check_steel_shear_g2(sec, float(Fy_MPa), float(Vu_kN))
        elif ct == "compression":
            a_eff = float(A_mm2) if A_mm2 is not None else sec["A"]
            r_eff = float(r_min_mm) if r_min_mm is not None else sec["ry"]
            res = check_steel_compression_e3(a_eff, r_eff, float(Fy_MPa), float(KL_m), float(Pu_kN))
        else:
            raise ValueError(f"Unsupported check_type '{check_type}'. Use 'flexure', 'shear', or 'compression'.")
        return {**res, "review_status": "PENDING_LICENSED_ENGINEER_REVIEW"}

    def check_rc_member_sbc304(
        self,
        member_type: str,
        b_mm: float,
        h_mm: float,
        fc_MPa: float,
        fy_MPa: float,
        d_mm: Optional[float] = None,
        Mu_kNm: float = 0.0,
        Vu_kN: float = 0.0,
        Ast_mm2: float = 0.0,
        Pu_kN: float = 0.0,
    ) -> dict[str, Any]:
        """Deterministic SBC 304-18 / ACI 318-14 RC beam flexure/shear or RC column axial check."""
        mt = member_type.lower()
        d_eff = float(d_mm) if d_mm is not None else (float(h_mm) - 50.0)
        if mt == "beam_flexure":
            res = check_rc_beam_flexure_component(float(b_mm), d_eff, float(fc_MPa), float(fy_MPa), float(Mu_kNm))
        elif mt == "beam_shear":
            res = check_rc_beam_shear_component(float(b_mm), d_eff, float(fc_MPa), float(fy_MPa), float(Vu_kN))
        elif mt == "column":
            ag = float(b_mm) * float(h_mm)
            res = check_rc_column_axial_component(ag, float(Ast_mm2), float(fc_MPa), float(fy_MPa))
            if Pu_kN > 0:
                dc = round(float(Pu_kN) / max(float(res["phi_Pn_max_kN"]), 1e-6), 3)
                res["dc_ratio"] = dc
                res["status"] = "PASS" if dc <= 1.0 else "FAIL"
        else:
            raise ValueError(f"Unsupported member_type '{member_type}'. Use 'beam_flexure', 'beam_shear', or 'column'.")
        return {**res, "review_status": "PENDING_LICENSED_ENGINEER_REVIEW"}

    def check_base_plate_aisc(
        self,
        Pu_kN: float,
        B_mm: float,
        N_mm: float,
        fc_MPa: float,
        Fy_MPa: float,
        d_col_mm: float,
        bf_col_mm: Optional[float] = None,
        A2_over_A1: float = 1.0,
    ) -> dict[str, Any]:
        """Deterministic AISC Design Guide 1 base plate bearing & thickness check (max(m, n, lambda*n'))."""
        res = check_base_plate_dg1(
            float(Pu_kN), float(B_mm), float(N_mm), float(fc_MPa), float(Fy_MPa),
            float(d_col_mm), A2_over_A1=float(A2_over_A1), bf_col_mm=bf_col_mm,
        )
        return {**res, "review_status": "PENDING_LICENSED_ENGINEER_REVIEW"}

    def check_pad_footing_sbc303(
        self,
        P_service_kN: float,
        qa_kPa: Optional[float] = None,
        M_service_kNm: float = 0.0,
        Pu_kN: Optional[float] = None,
        c1_mm: float = 400.0,
        c2_mm: float = 400.0,
        fc_MPa: float = 30.0,
        thk_m: float = 0.60,
        B_m: Optional[float] = None,
        square: bool = True,
    ) -> dict[str, Any]:
        """Deterministic SBC 303-18 pad footing bearing, punching, and one-way shear check; refuses if qa_kPa missing."""
        if qa_kPa is None:
            return {
                "status": "REFUSED",
                "refused": True,
                "missing_inputs": ["qa_kPa"],
                "review_status": "PENDING_LICENSED_ENGINEER_REVIEW",
            }
        sz = size_square_pad_footing(float(P_service_kN), float(M_service_kNm), float(qa_kPa), thk_m=float(thk_m))
        b_eff = float(B_m) if B_m is not None else float(sz["B_m"])
        d_mm = max(float(thk_m) * 1000.0 - 75.0, 200.0)
        pu = float(Pu_kN) if Pu_kN is not None else 1.4 * float(P_service_kN)
        punch, oneway = check_pad_punching_and_oneway(pu, b_eff, float(c1_mm), float(c2_mm), d_mm, float(fc_MPa))
        status = "PASS" if (punch["status"] == "PASS" and oneway["status"] == "PASS" and b_eff <= 5.0) else "FAIL"
        return {
            **sz,
            "punching": punch,
            "oneway": oneway,
            "impractical_pad": b_eff > 5.0,
            "status": status,
            "review_status": "PENDING_LICENSED_ENGINEER_REVIEW",
        }

    # ── MCP / JSON-RPC 2.0 Transport ───────────────────────────────────────────

    def list_tools(self) -> list[dict[str, Any]]:
        tools: list[dict[str, Any]] = []
        for name, fn in self._tools.items():
            sig = inspect.signature(fn)
            props: dict[str, Any] = {}
            req: list[str] = []
            for pname, param in sig.parameters.items():
                ann = str(param.annotation)
                if "float" in ann:
                    ptype = "number"
                elif "int" in ann:
                    ptype = "integer"
                elif "bool" in ann:
                    ptype = "boolean"
                elif "str" in ann and "dict" not in ann and "list" not in ann:
                    ptype = "string"
                elif "list" in ann and "dict" not in ann:
                    ptype = "array"
                else:
                    ptype = "object"
                props[pname] = {"type": ptype}
                if param.default is inspect.Parameter.empty:
                    req.append(pname)
            doc = (inspect.getdoc(fn) or f"Atomic Structural Kernel tool: {name}").splitlines()[0]
            tools.append(
                {
                    "name": name,
                    "description": doc,
                    "inputSchema": {"type": "object", "properties": props, "required": req},
                }
            )
        return tools

    def call_tool(self, name: str, arguments: Optional[dict[str, Any]] = None) -> dict[str, Any]:
        if name not in self._tools:
            raise KeyError(f"Unknown MCP tool '{name}'.")
        return self._tools[name](**(arguments or {}))

    def handle_jsonrpc(self, request: dict[str, Any]) -> dict[str, Any]:
        req_id = request.get("id")
        method = request.get("method", "")
        params = request.get("params") or {}
        try:
            if method == "initialize":
                result: Any = {
                    "protocolVersion": "2024-11-05",
                    "serverInfo": {"name": "atomic-structural-mcp", "version": "0.3.0"},
                    "capabilities": {"tools": {}},
                }
            elif method == "tools/list":
                result = {"tools": self.list_tools()}
            elif method == "tools/call":
                tname = params["name"]
                targs = params.get("arguments") or {}
                payload = self.call_tool(tname, targs)
                result = {
                    "content": [{"type": "text", "text": json.dumps(payload, ensure_ascii=False)}],
                    "structuredContent": payload,
                }
            else:
                return {
                    "jsonrpc": "2.0",
                    "id": req_id,
                    "error": {"code": -32601, "message": f"Method not found: {method}"},
                }
            return {"jsonrpc": "2.0", "id": req_id, "result": result}
        except Exception as exc:
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "error": {"code": -32000, "message": str(exc)},
            }


def serve_stdio(storage_dir: Optional[Path] = None) -> None:
    server = AtomicStructuralMCPServer(storage_dir=storage_dir)
    for line in sys.stdin:
        raw = line.strip()
        if not raw:
            continue
        resp = server.handle_jsonrpc(json.loads(raw))
        sys.stdout.write(json.dumps(resp, ensure_ascii=False) + "\n")
        sys.stdout.flush()


if __name__ == "__main__":
    serve_stdio()
