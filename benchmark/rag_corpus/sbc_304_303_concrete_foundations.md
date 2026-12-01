# SBC 304 / ACI 318-19 & SBC 303: Concrete & Foundations

## RC Beam Flexure (SBC 304 / ACI 318-19 Sec. 22.2 & 9.6.1.2)
- Nominal moment: phi * Mn = 0.90 * As * fy * (d - a / 2), where a = As * fy / (0.85 * f'c * b).
- Minimum flexural steel: As_min = max(0.25 * sqrt(f'c) / fy, 1.4 / fy) * b * d.
- Tension-controlled check: net tensile strain eps_t = 0.003 * (d - c) / c >= 0.005, where c = a / beta1.
- beta1 = max(0.85 - 0.05 * (f'c - 28) / 7, 0.65).

## RC Beam Shear (Sec. 22.5.5.1 & 9.6.3.3)
- Concrete shear strength: Vc = 0.17 * sqrt(f'c) * b * d (in N; divide by 1000 for kN), phi_v = 0.75.
- Required stirrups: Vs_req = max(Vu / phi_v - Vc, 0), Av / s_req = Vs_req / (fyt * d).
- Minimum stirrups: Av / s_min = max(0.062 * sqrt(f'c) * b / fyt, 0.35 * b / fyt).
- Standard max spacing: s_max = min(d / 2, 600 mm) for non-seismic; <= 150-200 mm for seismic confinement.

## RC Tied Column Axial (Sec. 22.4.2.1 & 10.6.1.1)
- Concentric max axial capacity: phi * Pn_max = 0.65 * 0.80 * [0.85 * f'c * (Ag - Ast) + fy * Ast].
- Reinforcement ratio limits: 0.01 <= rho = Ast / Ag <= 0.08.

## Spread Footings (SBC 303 Ch. 4 & SBC 304 Sec. 22.6)
- Bearing pressure: q_max = (P_service + W_footing) / A + 6 * M_service / (B * L^2) <= qa.
  Footing self-weight W_footing = A * thickness * 24 kN/m^3.
- Two-way punching shear (phi = 0.75):
  qu = Pu / B^2; bo = 2 * ((c1 + d) + (c2 + d)); Vu = Pu - qu * (c1 + d) * (c2 + d).
  phi * Vc = 0.75 * 0.33 * sqrt(f'c) * bo * d.
- One-way beam shear at distance d from column face (phi = 0.75):
  av = B / 2 - c / 2 - d; Vu = qu * av * B; phi * Vc = 0.75 * 0.17 * sqrt(f'c) * B * d.
