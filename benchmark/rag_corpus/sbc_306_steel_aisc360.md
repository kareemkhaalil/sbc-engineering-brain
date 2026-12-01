# SBC 306 / AISC 360-16: Structural Steel Design (LRFD)

## Flexure of Doubly-Symmetric Compact I-Members (Sec. F2)
- Yielding (F2-1): Mn = Mp = Fy * Zx (for Lb <= Lp), phi_b = 0.90.
- Lp = 1.76 * ry * sqrt(E / Fy), E = 200,000 MPa.
- Inelastic LTB (F2-2, when Lp < Lb <= Lr):
  Mn = min(Mp, Cb * (Mp - (Mp - 0.7 * Fy * Sx) * ((Lb - Lp) / (Lr - Lp)))).
- Elastic LTB (F2-3, when Lb > Lr):
  Fcr = (Cb * pi^2 * E / (Lb / rts)^2) * sqrt(1 + 0.078 * (J * c / (Sx * ho)) * (Lb / rts)^2), Mn = min(Mp, Fcr * Sx).
- Welded I-section properties (no fillets, hw = h - 2*tf):
  Zx = bf * tf * (h - tf) + tw * hw^2 / 4.
  Ix = (bf * h^3 - (bf - tw) * hw^3) / 12.
  Iy = (2 * tf * bf^3 + hw * tw^3) / 12.

## Shear of Webs (Sec. G2.1)
- Aw = hw * tw (or d * tw).
- Vn = 0.6 * Fy * Aw * Cv (Cv = 1.0 when hw/tw <= 2.24 * sqrt(E / Fy)).
- phi_v = 0.90.

## Compression Members (Sec. E3)
- Slenderness lambda = KL / r (limit KL/r <= 200).
- Elastic buckling stress Fe = pi^2 * E / (KL / r)^2.
- If Fy / Fe <= 2.25 (inelastic E3-2): Fcr = (0.658^(Fy / Fe)) * Fy.
- If Fy / Fe > 2.25 (elastic E3-3): Fcr = 0.877 * Fe.
- phi_c * Pn = 0.90 * Fcr * Ag.

## Base Plates & Anchor Bolts (AISC DG1 & Sec. J3)
- Concrete bearing capacity: phi_c * Pp = 0.65 * 0.85 * f'c * A1 * min(sqrt(A2 / A1), 2.0).
- Cantilever projection m = (N - 0.95 * d_col) / 2; required plate thickness tp = sqrt(2 * fp * m^2 / (0.90 * Fy)).
- Anchor bolt tension (J3): phi_Rn = 0.75 * Fnt * Ab, where Ab = pi * d_b^2 / 4. Total tension T_total = uplift + Mu / bolt_gauge.
