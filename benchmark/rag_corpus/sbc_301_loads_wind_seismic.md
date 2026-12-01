# SBC 301 / ASCE 7-16: Loads, Wind, and Seismic ELF

## Load Combinations (SBC 301 Sec. 2.3.2 LRFD)
- 1.4D
- 1.2D + 1.6L + 0.5Lr
- 1.2D + 1.6Lr + (L or 0.5W)
- 1.2D + 1.0W + L + 0.5Lr  (note: SBC 301 / ASCE 7-16 uses 1.0W for ultimate wind map, or 1.6W for service wind)
- 0.9D + 1.0W (or 0.9D + 1.6W for net uplift)

## Wind Velocity Pressure (SBC 301 Ch. 6 / ASCE 7-16 Eq. 26.10-1)
- qz = 0.613 * Kz * Kzt * Kd * Ke * V^2 (in Pa; divide by 1000 for kPa), V in m/s.
- Kz = 2.01 * (max(z, 4.6) / zg)^(2 / alpha).
- Exposure B: zg = 365.76 m, alpha = 7.0.
- Exposure C: zg = 274.32 m, alpha = 9.5.
- Exposure D: zg = 213.36 m, alpha = 11.5.
- Wall pressures (Eq. 27.3-1): p = q * G * Cp - qi * (GCpi).
  Standard values: Kd = 0.85, G = 0.85, Cp_windward = +0.8, Cp_leeward = -0.5, GCpi = +/-0.18 (enclosed).
  Net horizontal pressure = p_windward - p_leeward.

## Seismic Equivalent Lateral Force (SBC 301 Ch. 9 / ASCE 7-16 Sec. 12.8)
- Seismic base shear: V = Cs * W.
- Cs_base = SDS / (R / Ie)  [Eq. 12.8-2, "plateau" / "SDS-based"].
- Cs_max = SD1 / (T * (R / Ie)) for T <= TL, or (SD1 * TL) / (T^2 * (R / Ie)) for T > TL  [Eq. 12.8-3/4, "T-based"].
- Cs_min = max(0.044 * SDS * Ie, 0.01)  [Eq. 12.8-5, "floor"].
- Approximate fundamental period (Table 12.8-2): Ta = Ct * (hn^x). For RC MRF: Ct = 0.0466, x = 0.9.
- Effective seismic weight W: Dead load + 0.25 * Live load (for storage/warehouse/typical benchmark).
