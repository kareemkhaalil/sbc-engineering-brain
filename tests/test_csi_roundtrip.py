"""CSI SAP2000 (.s2k) and CSI SAFE (.f2k) Round-Trip Verification Tests for PRJ-004 & PRJ-005."""

from __future__ import annotations

from pathlib import Path

from kernel.exporters.roundtrip_verifier import verify_f2k_integrity, verify_s2k_roundtrip
from kernel.ir.adapters import load_legacy_project_to_ir
from kernel.ir.schema import LoadCombination
from kernel.mcp_server import AtomicStructuralMCPServer
from kernel.solver.dual_solver import run_dual_solver


def test_csi_s2k_and_f2k_roundtrip_prj004_and_prj005(tmp_path: Path):
    """Verify .s2k round-trip re-solve parity (<=0.1%) and .f2k reaction equilibrium (<=0.1%) on PRJ-004 & PRJ-005."""
    rows: list[str] = [
        "| Project | .s2k Nodes | .s2k Members | .s2k Shells | DEAD Fz Orig (kN) | DEAD Fz Round-Trip (kN) | .s2k Rxn Diff (%) | .s2k Disp Diff (%) | .f2k Areas | .f2k DEAD Diff (%) | Status |",
        "| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |",
    ]
    for proj in ("PRJ-004_Jeddah_3Story_RC_Admin", "PRJ-005_Dammam_Logistics_Hangar_24x42"):
        model = load_legacy_project_to_ir(proj)
        server = AtomicStructuralMCPServer()
        server.store.create(model, note="roundtrip_test")
        exp = server.export_csi_artifacts(model.model_id, tmp_path / proj)

        s2k_text = Path(exp["s2k_path"]).read_text(encoding="utf-8")
        f2k_text = Path(exp["f2k_path"]).read_text(encoding="utf-8")

        s2k_rep = verify_s2k_roundtrip(s2k_text, model)
        assert s2k_rep["passed"] is True, s2k_rep["errors"]
        assert s2k_rep["rxn_diff_pct"] <= 0.1
        assert s2k_rep["disp_diff_pct"] <= 0.1

        pat_model = model.model_copy(
            update={"combinations": [LoadCombination(name=lc, limit_state="SERVICE", factors={lc: 1.0}) for lc in model.load_cases]}
        )
        pat_res = run_dual_solver(pat_model, require_wind=False, require_soil=False)
        f2k_rep = verify_f2k_integrity(f2k_text, model, pat_res.base_reactions)
        assert f2k_rep["passed"] is True, f2k_rep["errors"]
        assert f2k_rep["footing_or_mat_areas"] > 0
        assert f2k_rep["pattern_diffs_pct"]["DEAD"] <= 0.1

        rows.append(
            f"| {proj} | {s2k_rep['nodes_count']} | {s2k_rep['members_count']} | {s2k_rep['shells_count']} "
            f"| {s2k_rep['dead_fz_orig_kN']} | {s2k_rep['dead_fz_rt_kN']} | {s2k_rep['rxn_diff_pct']} "
            f"| {s2k_rep['disp_diff_pct']} | {f2k_rep['footing_or_mat_areas']} | {f2k_rep['pattern_diffs_pct']['DEAD']} | PASS |"
        )

    out_md = Path("benchmark/results/csi_verification/roundtrip_verification_table.md")
    out_md.parent.mkdir(parents=True, exist_ok=True)
    out_md.write_text("# CSI SAP2000 (.s2k) & SAFE (.f2k) Round-Trip Verification\n\n" + "\n".join(rows) + "\n", encoding="utf-8")
