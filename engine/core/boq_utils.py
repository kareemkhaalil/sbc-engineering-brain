"""Shared BOQ & tender markup calculation helpers."""

from typing import Dict


def calculate_tender_totals(
    direct_cost_sar: float,
    area_m2: float,
    overhead_pct: float = 10.0,
    profit_pct: float = 10.0,
    vat_pct: float = 15.0,
) -> Dict[str, float]:
    """Compute overheads, profit, subtotal, VAT, grand tender total, and SAR/m2."""
    direct = round(float(direct_cost_sar), 2)
    overheads = round(direct * (overhead_pct / 100.0), 2)
    profit = round(direct * (profit_pct / 100.0), 2)
    subtotal_before_tax = round(direct + overheads + profit, 2)
    vat_amount = round(subtotal_before_tax * (vat_pct / 100.0), 2)
    grand_tender_total = round(subtotal_before_tax + vat_amount, 2)
    unit_rate_per_m2 = round(grand_tender_total / max(float(area_m2), 1e-6), 2)
    return {
        "total_direct_cost_sar": direct,
        "contractor_overheads_sar": overheads,
        "contractor_profit_sar": profit,
        "subtotal_before_tax_sar": subtotal_before_tax,
        "vat_amount_sar": vat_amount,
        "grand_tender_total_sar": grand_tender_total,
        "tender_price_per_m2_sar": unit_rate_per_m2,
    }
