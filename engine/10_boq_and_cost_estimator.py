"""
SBC Engineering Brain - Module 10: Bill of Quantities (BOQ) & Automated Cost Estimator
======================================================================================
Generic, project-agnostic quantity takeoff and tender cost estimation engine.
Reads:
  - design_parameters.json
  - outputs/structural_results.json
  - outputs/foundation_and_connections.json
  - geometry_graph.json (if present)
  - config/ksa_unit_rates_sar.json

Computes:
  1. Structural Steel Quantities (tonnes): Columns, Girders, Purlins, Bracing + 10% Connections/Gussets.
  2. Substructure Concrete Quantities (m3): Footings, Pedestals, Tie-Beams, Blinding C15.
  3. Steel Reinforcement Quantities (tonnes): Detailed bar takeoff + kg/m3 cross-check.
  4. Earthworks Quantities (m3): Excavation and compacted backfilling.
  5. Roofing & Cladding Quantities (m2 / tonnes): Sandwich panels or solid plate deck.
  6. Financial Estimation (SAR): Direct costs, Contractor Overheads (10%), Profit (10%), VAT (15%).

Outputs:
  - outputs/boq_and_cost_estimate.json
  - outputs/BOQ_Summary.md
"""

import sys
import math
import json
import argparse
from pathlib import Path

ENGINE_DIR = Path(__file__).resolve().parent
if str(ENGINE_DIR) not in sys.path:
    sys.path.insert(0, str(ENGINE_DIR))

from core import (
    WORKSPACE_ROOT,
    PROJECTS_DIR,
    CONFIG_PATH,
    calculate_tender_totals,
    get_footprint_area_m2,
    load_ksa_unit_rates,
)

BAR_WEIGHTS_KG_PER_M = {
    8: 0.395,
    10: 0.617,
    12: 0.888,
    14: 1.208,
    16: 1.579,
    18: 2.000,
    20: 2.466,
    25: 3.853
}


def load_json(path: Path) -> dict:
    if not path.exists():
        raise FileNotFoundError(f"File not found: {path}")
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def calculate_boq_and_cost(project_folder: str):
    project_dir = PROJECTS_DIR / project_folder
    outputs_dir = project_dir / "outputs"
    outputs_dir.mkdir(parents=True, exist_ok=True)

    params_path = project_dir / "design_parameters.json"
    struct_path = outputs_dir / "structural_results.json"
    fdn_path = outputs_dir / "foundation_and_connections.json"
    graph_path = project_dir / "geometry_graph.json"

    if not params_path.exists() or not struct_path.exists() or not fdn_path.exists():
        print(f"❌ Missing prerequisite files in {project_dir}. Please run structural and foundation engines first.")
        sys.exit(1)

    params = load_json(params_path)
    struct_res = load_json(struct_path)
    fdn_res = load_json(fdn_path)
    rates_data = load_json(CONFIG_PATH) if CONFIG_PATH.exists() else {}
    rates = rates_data.get("rates", {})

    geom_graph = load_json(graph_path) if graph_path.exists() else None

    # ---------------------------------------------------------
    # 1. Project Basic Data & Footprint Area
    # ---------------------------------------------------------
    project_id = params.get("project_id", project_folder)
    project_name = params.get("project_name", project_folder)
    location = params.get("location", "Saudi Arabia")

    if geom_graph and "footprint_area_m2" in geom_graph:
        footprint_area_m2 = geom_graph["footprint_area_m2"]
    elif "geometry" in params:
        geom = params["geometry"]
        footprint_area_m2 = geom.get("footprint_area_m2") or (geom.get("length_x_m", 6.0) * geom.get("width_y_m", 8.0))
    else:
        footprint_area_m2 = struct_res.get("geometry", {}).get("length_x_m", 6.0) * struct_res.get("geometry", {}).get("width_y_m", 8.0)

    # ---------------------------------------------------------
    # 2. Structural Steel Takeoff (tonnes)
    # ---------------------------------------------------------
    perf = struct_res.get("performance_metrics", {})
    base_steel_tonnes = perf.get("total_steel_weight_tonnes", 0.0)

    # Steel hardware, base plates, end plates, cleats & gussets allowance (10%)
    hardware_allowance_factor = rates.get("structural_steel", {}).get("connection_and_hardware_allowance_factor", 0.10)
    connection_plates_tonnes = round(base_steel_tonnes * hardware_allowance_factor, 3)
    total_structural_steel_tonnes = round(base_steel_tonnes + connection_plates_tonnes, 3)

    # Coating specification (C3 vs C5-M)
    loc_str = str(params.get("location") or params.get("site_parameters", {}).get("location", "")).lower()
    mat_spec = params.get("material_specifications", {})
    dur_str = str(mat_spec.get("corrosion_protection_system", "") or params.get("environmental_sbc301", {}).get("iso12944_category", "")).lower()
    is_marine = "c5-m" in dur_str or "c5-m" in loc_str or "marina" in loc_str or "jeddah" in loc_str
    coating_category = "ISO 12944 C5-M (Marine Heavy)" if is_marine else "ISO 12944 C3 (Inland Standard Alkyd)"
    coating_rate = rates.get("structural_steel", {}).get(
        "coating_c5m_marine_sar_per_tonne" if is_marine else "coating_c3_inland_sar_per_tonne",
        1600.0 if is_marine else 450.0
    )

    # ---------------------------------------------------------
    # 3. Substructure Concrete Takeoff (m3)
    # ---------------------------------------------------------
    fg = fdn_res["footing_geometry"]
    ped = fdn_res["concrete_pedestal"]
    tb = fdn_res["tie_beams"]

    B_f = fg["width_m"]
    L_f = fg["length_m"]
    H_f = fg["thickness_m"]
    D_f = fg["embedment_depth_m"]

    # Number of columns
    num_cols = len(struct_res.get("support_reactions_governing_lrfd", {}))
    if num_cols == 0 and geom_graph:
        num_cols = len(geom_graph.get("columns", []))
    if num_cols == 0:
        num_cols = 4

    # Isolated footings volume
    v_single_footing_m3 = B_f * L_f * H_f
    v_total_footings_m3 = round(num_cols * v_single_footing_m3, 3)

    # Pedestals volume
    ped_w_m = ped["dimensions_mm"][0] / 1000.0
    ped_l_m = ped["dimensions_mm"][1] / 1000.0
    ped_h_total_m = ped["total_height_mm"] / 1000.0
    v_single_ped_m3 = ped_w_m * ped_l_m * ped_h_total_m
    v_total_pedestals_m3 = round(num_cols * v_single_ped_m3, 3)

    # Tie Beams volume
    tb_b_m = tb["dimensions_mm"][0] / 1000.0
    tb_h_m = tb["dimensions_mm"][1] / 1000.0

    if geom_graph and "main_beams" in geom_graph:
        total_tb_length_m = sum(b.get("span_m", 0.0) for b in geom_graph["main_beams"])
    else:
        # Perimeter ring connecting 4 columns
        lx = struct_res.get("geometry", {}).get("length_x_m", 6.0)
        ly = struct_res.get("geometry", {}).get("width_y_m", 8.0)
        total_tb_length_m = 2.0 * (lx + ly)

    v_total_tie_beams_m3 = round(total_tb_length_m * tb_b_m * tb_h_m, 3)

    # Total Reinforced Concrete C30
    total_rc_c30_m3 = round(v_total_footings_m3 + v_total_pedestals_m3 + v_total_tie_beams_m3, 3)

    # Plain Blinding Concrete C15 (100mm under footings and tie-beams with 100mm projection)
    blinding_t_m = rates.get("substructure_concrete", {}).get("blinding_thickness_m", 0.10)
    blinding_footings_m3 = num_cols * (B_f + 0.20) * (L_f + 0.20) * blinding_t_m
    blinding_tie_beams_m3 = total_tb_length_m * (tb_b_m + 0.20) * blinding_t_m
    total_blinding_c15_m3 = round(blinding_footings_m3 + blinding_tie_beams_m3, 3)

    # ---------------------------------------------------------
    # 4. Steel Reinforcement (Rebar) Takeoff (tonnes)
    # ---------------------------------------------------------
    # Footing mesh: T16 @ 150/200 both directions
    # Number of bars per direction = (B_f / spacing) + 1
    # Average 150 mm spacing:
    spacing_f_m = 0.15
    n_bars_dir = math.ceil(B_f / spacing_f_m) + 1
    bar_len_f = (B_f - 0.15) + 2.0 * (H_f - 0.15)  # including end bends
    rebar_footing_kg = num_cols * 2 * n_bars_dir * bar_len_f * BAR_WEIGHTS_KG_PER_M[16]

    # Pedestals rebar: 8 T16 vertical dowels + T10 ties @ 100mm
    ped_vert_len = ped_h_total_m + 0.40  # with footing hook
    rebar_ped_vert_kg = num_cols * 8 * ped_vert_len * BAR_WEIGHTS_KG_PER_M[16]
    ped_ties_count = math.ceil(ped_h_total_m / 0.10)
    ped_tie_len = 2.0 * (ped_w_m + ped_l_m - 0.10) + 0.20
    rebar_ped_ties_kg = num_cols * ped_ties_count * ped_tie_len * BAR_WEIGHTS_KG_PER_M[10]

    # Tie-beams rebar: 4 T16 top + 4 T16 bottom + T8 stirrups @ 150mm
    rebar_tb_long_kg = total_tb_length_m * 8 * 1.10 * BAR_WEIGHTS_KG_PER_M[16]  # 10% laps
    tb_stirrups_count = math.ceil(total_tb_length_m / 0.15)
    tb_stirrup_len = 2.0 * (tb_b_m + tb_h_m - 0.10) + 0.20
    rebar_tb_stirrups_kg = tb_stirrups_count * tb_stirrup_len * BAR_WEIGHTS_KG_PER_M[8]

    rebar_detailed_total_kg = rebar_footing_kg + rebar_ped_vert_kg + rebar_ped_ties_kg + rebar_tb_long_kg + rebar_tb_stirrups_kg
    rebar_detailed_tonnes = round(rebar_detailed_total_kg / 1000.0, 3)
    rebar_density_kg_per_m3 = round(rebar_detailed_total_kg / max(total_rc_c30_m3, 1e-4), 1)

    # ---------------------------------------------------------
    # 5. Earthworks Takeoff (m3)
    # ---------------------------------------------------------
    over_exc_m = rates.get("earthworks", {}).get("over_excavation_working_space_m", 0.30)
    # Pit excavation for footings
    v_exc_footings_m3 = num_cols * (B_f + 2 * over_exc_m) * (L_f + 2 * over_exc_m) * D_f
    # Trench excavation for tie-beams (connecting between footings)
    net_tb_len = max(0.0, total_tb_length_m - (num_cols * B_f))
    v_exc_tb_m3 = net_tb_len * (tb_b_m + 2 * over_exc_m) * max(0.0, D_f - H_f)
    total_excavation_m3 = round(v_exc_footings_m3 + v_exc_tb_m3, 3)

    # Subgrade concrete displacement (footings + blinding + pedestals below grade + tie beams)
    ped_below_grade_h = max(0.0, D_f - H_f)
    v_subgrade_conc_m3 = v_total_footings_m3 + total_blinding_c15_m3 + (num_cols * ped_w_m * ped_l_m * ped_below_grade_h) + v_total_tie_beams_m3
    total_backfill_m3 = round(max(0.0, total_excavation_m3 - v_subgrade_conc_m3), 3)

    # ---------------------------------------------------------
    # 6. Roofing Takeoff
    # ---------------------------------------------------------
    roof_steel_deck_tonnes = 0.0
    roof_concrete_topping_m3 = 0.0
    roof_sandwich_panel_m2 = 0.0

    roof_loads = params.get("calculated_roof_loads_kn_m2", {})
    if "steel_plate_self_weight" in roof_loads or "plate" in str(params.get("roof_covering_and_loads", {}).get("roof_covering", "")).lower() or "deck_6mm" in str(params.get("materials", {}).get("roof_plate_material", "")).lower():
        # 6mm solid plate = 47.1 kg/m2
        roof_steel_deck_tonnes = round((footprint_area_m2 * 47.1) / 1000.0, 3)
        roof_concrete_topping_m3 = round(footprint_area_m2 * 0.10, 3)
    else:
        # Standard insulated sandwich panel
        roof_sandwich_panel_m2 = round(footprint_area_m2, 2)

    # ---------------------------------------------------------
    # 7. Financial Cost Estimation in SAR
    # ---------------------------------------------------------
    st_rates = rates.get("structural_steel", {})
    conc_rates = rates.get("substructure_concrete", {})
    ew_rates = rates.get("earthworks", {})
    roof_rates = rates.get("roofing_and_cladding", {})
    spec_rates = rates.get("special_items", {})
    markups = rates.get("contractor_markups", {})

    steel_rate = params.get("boq_overrides", {}).get("steel_unit_rate_sar") or st_rates.get("supply_fabrication_erection_sar_per_tonne", 7200.0)
    cost_steel_fab_erect_sar = round(total_structural_steel_tonnes * steel_rate, 2)
    cost_steel_coating_sar = round(total_structural_steel_tonnes * coating_rate, 2)
    cost_rc_c30_sar = round(total_rc_c30_m3 * conc_rates.get("reinforced_concrete_c30_sar_per_m3", 420.0), 2)
    cost_blinding_c15_sar = round(total_blinding_c15_m3 * conc_rates.get("plain_blinding_concrete_c15_sar_per_m3", 260.0), 2)
    cost_rebar_sar = round(rebar_detailed_tonnes * conc_rates.get("rebar_grade60_supply_and_fix_sar_per_tonne", 4100.0), 2)
    cost_excavation_sar = round(total_excavation_m3 * ew_rates.get("excavation_sar_per_m3", 35.0), 2)
    cost_backfill_sar = round(total_backfill_m3 * ew_rates.get("backfilling_and_compaction_sar_per_m3", 28.0), 2)

    cost_roofing_sar = 0.0
    if roof_sandwich_panel_m2 > 0:
        cost_roofing_sar += round(roof_sandwich_panel_m2 * roof_rates.get("sandwich_panel_75mm_pir_sar_per_m2", 110.0), 2)
    if roof_steel_deck_tonnes > 0:
        cost_roofing_sar += round(roof_steel_deck_tonnes * roof_rates.get("solid_steel_deck_6mm_sar_per_tonne", 8500.0), 2)
    if roof_concrete_topping_m3 > 0:
        cost_roofing_sar += round(roof_concrete_topping_m3 * roof_rates.get("concrete_roof_topping_10cm_sar_per_m3", 360.0), 2)

    cost_anchors_grout_sar = round(num_cols * spec_rates.get("anchor_bolts_and_grouting_sar_per_col", 220.0), 2)

    is_rc_project = str(params.get("structure_type", "")).upper() in ("REINFORCED_CONCRETE", "RC")
    gross_bua_m2 = float(params.get("geometry", {}).get("gross_bua_m2", footprint_area_m2))

    # Direct Cost Sum & Itemized BOQ
    super_conc_rates = rates.get("superstructure_concrete", {})
    c35_src_rate = super_conc_rates.get("reinforced_concrete_c35_src_sar_per_m3", 480.0)
    formwork_rate = super_conc_rates.get("formwork_and_shoring_sar_per_m2", 75.0)
    rc_wp_rate = roof_rates.get("rc_roof_waterproofing_sar_per_m2", 95.0)

    if is_rc_project:
        super_conc_m3 = round(float(perf.get("total_concrete_volume_m3", 0.0)), 2)
        super_rebar_t = round(float(perf.get("total_rebar_weight_tonnes", 0.0)), 3)
        total_rebar_rc_t = round(super_rebar_t + rebar_detailed_tonnes, 3)
        formwork_m2 = round(gross_bua_m2 * 2.2, 2)
        roof_waterproof_m2 = round(footprint_area_m2, 2)

        cost_super_conc_sar = round(super_conc_m3 * c35_src_rate, 2)
        cost_rc_c30_sar = round(total_rc_c30_m3 * conc_rates.get("reinforced_concrete_c30_sar_per_m3", 420.0), 2)
        cost_blinding_c15_sar = round(total_blinding_c15_m3 * conc_rates.get("plain_blinding_concrete_c15_sar_per_m3", 260.0), 2)
        cost_rebar_sar = round(total_rebar_rc_t * conc_rates.get("rebar_grade60_supply_and_fix_sar_per_tonne", 4100.0), 2)
        cost_formwork_sar = round(formwork_m2 * formwork_rate, 2)
        cost_excavation_sar = round(total_excavation_m3 * ew_rates.get("excavation_sar_per_m3", 35.0), 2)
        cost_backfill_sar = round(total_backfill_m3 * ew_rates.get("backfilling_and_compaction_sar_per_m3", 28.0), 2)
        cost_roof_wp_sar = round(roof_waterproof_m2 * rc_wp_rate, 2)

        direct_cost_sar = round(
            cost_super_conc_sar + cost_rc_c30_sar + cost_blinding_c15_sar +
            cost_rebar_sar + cost_formwork_sar + cost_excavation_sar +
            cost_backfill_sar + cost_roof_wp_sar, 2
        )
        itemized_direct_costs = [
            {"item_no": "01", "description": "Superstructure Reinforced Concrete C35 SRC (Columns, Beams, 160mm Slabs)", "qty": super_conc_m3, "unit": "m³", "unit_rate_sar": c35_src_rate, "total_amount_sar": cost_super_conc_sar},
            {"item_no": "02", "description": "Substructure Reinforced Concrete C30/C35 (Footings, Pedestals, Tie-Beams)", "qty": total_rc_c30_m3, "unit": "m³", "unit_rate_sar": conc_rates.get("reinforced_concrete_c30_sar_per_m3", 420.0), "total_amount_sar": cost_rc_c30_sar},
            {"item_no": "03", "description": "Plain Blinding Concrete C15 (100mm under footings & tie-beams)", "qty": total_blinding_c15_m3, "unit": "m³", "unit_rate_sar": conc_rates.get("plain_blinding_concrete_c15_sar_per_m3", 260.0), "total_amount_sar": cost_blinding_c15_sar},
            {"item_no": "04", "description": "High-Strength Deformed Rebar Grade 60 (Superstructure + Substructure)", "qty": total_rebar_rc_t, "unit": "Tonne", "unit_rate_sar": conc_rates.get("rebar_grade60_supply_and_fix_sar_per_tonne", 4100.0), "total_amount_sar": cost_rebar_sar},
            {"item_no": "05", "description": "Shuttering, Formwork & Falsework Shoring (Columns, Beams & Slabs)", "qty": formwork_m2, "unit": "m²", "unit_rate_sar": formwork_rate, "total_amount_sar": cost_formwork_sar},
            {"item_no": "06", "description": "Pit & Trench Bulk Excavation in Foundation Zones", "qty": total_excavation_m3, "unit": "m³", "unit_rate_sar": ew_rates.get("excavation_sar_per_m3", 35.0), "total_amount_sar": cost_excavation_sar},
            {"item_no": "07", "description": "Backfilling with Clean Granular Material & 95% MDD Compaction", "qty": total_backfill_m3, "unit": "m³", "unit_rate_sar": ew_rates.get("backfilling_and_compaction_sar_per_m3", 28.0), "total_amount_sar": cost_backfill_sar},
            {"item_no": "08", "description": "RC Roof Thermal Insulation & Bituminous Waterproofing Membrane", "qty": roof_waterproof_m2, "unit": "m²", "unit_rate_sar": rc_wp_rate, "total_amount_sar": cost_roof_wp_sar},
        ]
        rebar_detailed_tonnes = total_rebar_rc_t
        rebar_density_kg_per_m3 = round((total_rebar_rc_t * 1000.0) / max(super_conc_m3 + total_rc_c30_m3, 1e-4), 1)
        roof_sandwich_panel_m2 = 0.0
        num_cols_anchors = 0
    else:
        direct_cost_sar = round(
            cost_steel_fab_erect_sar + cost_steel_coating_sar + cost_rc_c30_sar +
            cost_blinding_c15_sar + cost_rebar_sar + cost_excavation_sar +
            cost_backfill_sar + cost_roofing_sar + cost_anchors_grout_sar, 2
        )
        num_cols_anchors = num_cols
        itemized_direct_costs = None

    overhead_pct = markups.get("overheads_and_management_percentage", 10.0)
    profit_pct = markups.get("profit_margin_percentage", 10.0)
    vat_pct = markups.get("vat_percentage", 15.0)

    tender_totals = calculate_tender_totals(
        direct_cost_sar=direct_cost_sar,
        area_m2=gross_bua_m2 if is_rc_project else footprint_area_m2,
        overhead_pct=overhead_pct,
        profit_pct=profit_pct,
        vat_pct=vat_pct,
    )
    overheads_sar = tender_totals["contractor_overheads_sar"]
    profit_sar = tender_totals["contractor_profit_sar"]
    subtotal_before_tax_sar = tender_totals["subtotal_before_tax_sar"]
    vat_sar = tender_totals["vat_amount_sar"]
    grand_total_sar = tender_totals["grand_tender_total_sar"]
    cost_per_m2_sar = tender_totals["tender_price_per_m2_sar"]

    # ---------------------------------------------------------
    # 8. Assemble Output Dictionary
    # ---------------------------------------------------------
    steel_items = [
                {
                    "item_no": "01",
                    "description": "Supply, Fabrication & Erection of Structural Steel Frame",
                    "qty": total_structural_steel_tonnes,
                    "unit": "Tonne",
                    "unit_rate_sar": steel_rate,
                    "total_amount_sar": cost_steel_fab_erect_sar
                },
                {
                    "item_no": "02",
                    "description": f"Protective Coating System ({coating_category})",
                    "qty": total_structural_steel_tonnes,
                    "unit": "Tonne",
                    "unit_rate_sar": coating_rate,
                    "total_amount_sar": cost_steel_coating_sar
                },
                {
                    "item_no": "03",
                    "description": "Substructure Reinforced Concrete C30 (Footings, Pedestals, Tie-Beams)",
                    "qty": total_rc_c30_m3,
                    "unit": "m³",
                    "unit_rate_sar": conc_rates.get("reinforced_concrete_c30_sar_per_m3", 420.0),
                    "total_amount_sar": cost_rc_c30_sar
                },
                {
                    "item_no": "04",
                    "description": "Plain Blinding Concrete C15 (100mm under footings & tie-beams)",
                    "qty": total_blinding_c15_m3,
                    "unit": "m³",
                    "unit_rate_sar": conc_rates.get("plain_blinding_concrete_c15_sar_per_m3", 260.0),
                    "total_amount_sar": cost_blinding_c15_sar
                },
                {
                    "item_no": "05",
                    "description": "High-Strength Deformed Steel Reinforcement (Grade 60 / 420 MPa)",
                    "qty": rebar_detailed_tonnes,
                    "unit": "Tonne",
                    "unit_rate_sar": conc_rates.get("rebar_grade60_supply_and_fix_sar_per_tonne", 4100.0),
                    "total_amount_sar": cost_rebar_sar
                },
                {
                    "item_no": "06",
                    "description": "Pit & Trench Bulk Excavation in Foundation Zones",
                    "qty": total_excavation_m3,
                    "unit": "m³",
                    "unit_rate_sar": ew_rates.get("excavation_sar_per_m3", 35.0),
                    "total_amount_sar": cost_excavation_sar
                },
                {
                    "item_no": "07",
                    "description": "Backfilling with Clean Granular Material & 95% MDD Compaction",
                    "qty": total_backfill_m3,
                    "unit": "m³",
                    "unit_rate_sar": ew_rates.get("backfilling_and_compaction_sar_per_m3", 28.0),
                    "total_amount_sar": cost_backfill_sar
                },
                {
                    "item_no": "08",
                    "description": "Roof Covering & Waterproof Enclosure System",
                    "qty": footprint_area_m2,
                    "unit": "m²",
                    "unit_rate_sar": round(cost_roofing_sar / max(footprint_area_m2, 1e-4), 2),
                    "total_amount_sar": cost_roofing_sar
                },
                {
                    "item_no": "09",
                    "description": "Anchor Bolts (Grade 8.8 HDG) & 50mm Non-Shrink Grouting Sets",
                    "qty": num_cols,
                    "unit": "Location",
                    "unit_rate_sar": spec_rates.get("anchor_bolts_and_grouting_sar_per_col", 220.0),
                    "total_amount_sar": cost_anchors_grout_sar
                }
            ]

    boq_output = {
        "project_id": project_id,
        "project_name": project_name,
        "location": location,
        "footprint_area_m2": footprint_area_m2,
        "gross_bua_m2": gross_bua_m2,
        "structure_type": "REINFORCED_CONCRETE" if is_rc_project else "STRUCTURAL_STEEL",
        "currency": "SAR",
        "pricing_basis": rates_data.get("pricing_basis", "KSA Standard 2024"),
        "quantities_summary": {
            "structural_steel_base_tonnes": base_steel_tonnes,
            "connection_hardware_allowance_tonnes": connection_plates_tonnes,
            "structural_steel_total_tonnes": total_structural_steel_tonnes,
            "steel_consumption_rate_kg_per_m2": round((total_structural_steel_tonnes * 1000.0) / footprint_area_m2, 2),
            "protective_coating_category": "Concrete SRC Type V (No Steel Frame)" if is_rc_project else coating_category,
            "concrete_superstructure_rc_c35_m3": round(float(perf.get("total_concrete_volume_m3", 0.0)), 2) if is_rc_project else 0.0,
            "formwork_superstructure_m2": round(gross_bua_m2 * 2.2, 2) if is_rc_project else 0.0,
            "concrete_substructure_rc_c30_m3": total_rc_c30_m3,
            "concrete_substructure_breakdown_m3": {
                "isolated_footings_m3": v_total_footings_m3,
                "pedestals_m3": v_total_pedestals_m3,
                "tie_beams_m3": v_total_tie_beams_m3
            },
            "concrete_blinding_c15_m3": total_blinding_c15_m3,
            "reinforcing_steel_grade60_tonnes": rebar_detailed_tonnes,
            "rebar_density_kg_per_m3": rebar_density_kg_per_m3,
            "earthworks_excavation_m3": total_excavation_m3,
            "earthworks_backfill_compacted_m3": total_backfill_m3,
            "roof_covering": {
                "rc_waterproofing_membrane_m2": round(footprint_area_m2, 2) if is_rc_project else 0.0,
                "sandwich_panel_75mm_pir_m2": roof_sandwich_panel_m2,
                "solid_steel_deck_6mm_tonnes": roof_steel_deck_tonnes,
                "concrete_roof_topping_10cm_m3": roof_concrete_topping_m3
            },
            "columns_anchor_grout_sets_count": num_cols_anchors
        },
        "financial_estimate_sar": {
            "itemized_direct_costs": itemized_direct_costs if itemized_direct_costs is not None else steel_items,
            "total_direct_cost_sar": direct_cost_sar,
            "contractor_overheads_sar": overheads_sar,
            "contractor_profit_sar": profit_sar,
            "subtotal_before_tax_sar": subtotal_before_tax_sar,
            "vat_amount_sar": vat_sar,
            "grand_tender_total_sar": grand_total_sar,
            "tender_price_per_m2_sar": cost_per_m2_sar
        }
    }

    # Save JSON
    json_path = outputs_dir / "boq_and_cost_estimate.json"
    with open(json_path, "w", encoding="utf-8") as f:
        json.dump(boq_output, f, indent=2, ensure_ascii=False)
    print(f"✅ تم حفظ تقرير حصر الكميات والتسعير (JSON) في: {json_path}")

    # Generate Markdown Summary
    if is_rc_project:
        exec_summary_lines = [
            f"- **Superstructure Concrete C35 SRC**: **{super_conc_m3:.2f} m³** (Columns, Beams, 160mm Slabs)",
            f"- **Substructure Concrete**: **{total_rc_c30_m3:.2f} m³** C30/C35 + **{total_blinding_c15_m3:.2f} m³** Blinding C15",
            f"- **Formwork & Shoring**: **{formwork_m2:.2f} m²** (Columns, Beams & Slabs)",
            f"- **Reinforcing Steel**: **{rebar_detailed_tonnes:.2f} Tonnes** ({rebar_density_kg_per_m3:.1f} kg/m³ combined RC density)",
        ]
        items_span_label = "Sum of Items 01 through 08"
        rate_basis_label = f"Total Price / {gross_bua_m2:.1f} m² BUA"
        area_header = f"**Footprint Area**: {footprint_area_m2:.2f} m² | **Gross BUA**: {gross_bua_m2:.2f} m²"
    else:
        exec_summary_lines = [
            f"- **Total Steelwork**: **{total_structural_steel_tonnes:.2f} Tonnes** ({boq_output['quantities_summary']['steel_consumption_rate_kg_per_m2']:.2f} kg/m²)",
            f"- **Substructure Concrete**: **{total_rc_c30_m3:.2f} m³** C30 + **{total_blinding_c15_m3:.2f} m³** Blinding C15",
            f"- **Reinforcing Steel**: **{rebar_detailed_tonnes:.2f} Tonnes** ({rebar_density_kg_per_m3:.1f} kg/m³ RC density)",
        ]
        items_span_label = "Sum of Items 01 through 09"
        rate_basis_label = f"Total Price / {footprint_area_m2:.1f} m²"
        area_header = f"**Footprint Area**: {footprint_area_m2:.2f} m²"

    md_lines = [
        f"# Bill of Quantities (BOQ) & Tender Cost Estimate",
        f"**Project**: {project_id} - {project_name}  ",
        f"**Location**: {location} | {area_header}  ",
        f"**Pricing Standard**: {rates_data.get('pricing_basis', 'KSA Standard 2024')}  ",
        "",
        "---",
        "",
        "## 1. Executive Summary",
        *exec_summary_lines,
        f"- **Total Direct Construction Cost**: **{direct_cost_sar:,.2f} SAR**",
        f"- **Contractor Overheads (10%) & Profit (10%)**: **{overheads_sar + profit_sar:,.2f} SAR**",
        f"- **Grand Tender Total (incl. 15% VAT)**: **{grand_total_sar:,.2f} SAR**",
        f"- **Unit Cost per m² of Built-up Area**: **{cost_per_m2_sar:,.2f} SAR / m²**",
        "",
        "---",
        "",
        "## 2. Itemized Bill of Quantities & Pricing Schedule",
        "",
        "| Item | Description | Quantity | Unit | Rate (SAR) | Total Amount (SAR) |",
        "| :---: | :--- | :---: | :---: | :---: | :---: |"
    ]

    for item in boq_output["financial_estimate_sar"]["itemized_direct_costs"]:
        md_lines.append(f"| **{item['item_no']}** | {item['description']} | {item['qty']:,.2f} | {item['unit']} | {item['unit_rate_sar']:,.2f} | **{item['total_amount_sar']:,.2f}** |")

    md_lines.extend([
        "",
        "### Cost Build-up Summary",
        "",
        "| Cost Element | Basis | Amount (SAR) |",
        "| :--- | :--- | :---: |",
        f"| **Subtotal Direct Works** | {items_span_label} | **{direct_cost_sar:,.2f} SAR** |",
        f"| **Site Overheads & Management** | {overhead_pct:.1f}% on Direct Cost | **{overheads_sar:,.2f} SAR** |",
        f"| **Contractor Profit Margin** | {profit_pct:.1f}% on Direct Cost | **{profit_sar:,.2f} SAR** |",
        f"| **Subtotal before Tax** | Direct + Overheads + Profit | **{subtotal_before_tax_sar:,.2f} SAR** |",
        f"| **Value Added Tax (VAT)** | {vat_pct:.1f}% per ZATCA Regulations | **{vat_sar:,.2f} SAR** |",
        f"| **GRAND TENDER TOTAL** | **Turnkey Supply & Installation** | **{grand_total_sar:,.2f} SAR** |",
        f"| **Tender Rate per m²** | **{rate_basis_label}** | **{cost_per_m2_sar:,.2f} SAR / m²** |",
        "",
        "---",
        "*Report auto-generated by SBC Engineering Brain Module 10.*"
    ])

    md_path = outputs_dir / "BOQ_Summary.md"
    with open(md_path, "w", encoding="utf-8") as f:
        f.write("\n".join(md_lines))
    print(f"✅ تم حفظ تقرير ملخص الحصر والتسعير (Markdown) في: {md_path}")

    return boq_output


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="BOQ & Cost Estimator")
    parser.add_argument("--project", default="PRJ-002_Qassim_LShape_Workshop", help="Project folder name")
    args = parser.parse_args()

    calculate_boq_and_cost(args.project)
