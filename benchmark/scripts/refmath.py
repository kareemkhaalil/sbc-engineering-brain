"""Reference-formula library for SBC-Bench (provisional references).

Every function returns plain floats and a dict of the intermediate steps so the
reference JSON can show the arithmetic. Units: N, mm, MPa, kN, kNm, m, kPa.
No third-party libraries. Deterministic.
"""
import math

E_STEEL = 200000.0
RHO_CONC = 24.0  # kN/m3


def _r(x, n=3):
    return round(float(x), n)


# ---------------------------------------------------------------- steel section
def isec(h, bf, tf, tw):
    """Doubly-symmetric welded I-section from plate dimensions (no fillets)."""
    hw = h - 2 * tf
    A = 2 * bf * tf + hw * tw
    Ix = (bf * h ** 3 - (bf - tw) * hw ** 3) / 12.0
    Iy = (2 * tf * bf ** 3 + hw * tw ** 3) / 12.0
    Sx = Ix / (h / 2.0)
    Zx = bf * tf * (h - tf) + tw * hw ** 2 / 4.0
    return dict(name=f"I{h}x{bf}x{tf}x{tw}", h=h, bf=bf, tf=tf, tw=tw, hw=hw, A=A,
                Ix=Ix, Iy=Iy, Sx=Sx, Zx=Zx, rx=math.sqrt(Ix / A), ry=math.sqrt(Iy / A))


def shs(b, t):
    """Square hollow section, outer b, wall t, sharp corners."""
    bo = b - 2 * t
    A = b ** 2 - bo ** 2
    I = (b ** 4 - bo ** 4) / 12.0
    return dict(name=f"SHS{b}x{b}x{t}", b=b, t=t, A=A, Ix=I, Iy=I, Sx=I / (b / 2.0),
                r=math.sqrt(I / A))


# ------------------------------------------------------------------- AISC 360
def aisc_f2_flexure(sec, Fy, Mu_kNm, Lb_m, Cb=1.0):
    """AISC 360-16 F2, compact doubly-symmetric I: yielding (F2-1), inelastic LTB (F2-2), elastic LTB (F2-3)."""
    ho = sec["h"] - sec["tf"]
    Cw = sec["Iy"] * ho ** 2 / 4.0
    J = (2.0 * sec["bf"] * sec["tf"] ** 3 + sec["hw"] * sec["tw"] ** 3) / 3.0
    rts = math.sqrt(math.sqrt(sec["Iy"] * Cw) / sec["Sx"])
    Lp = 1.76 * sec["ry"] * math.sqrt(E_STEEL / Fy)
    jc_sxho = (J * 1.0) / (sec["Sx"] * ho)
    term = 0.7 * Fy / E_STEEL
    Lr = 1.95 * rts * (E_STEEL / (0.7 * Fy)) * math.sqrt(
        jc_sxho + math.sqrt(jc_sxho ** 2 + 6.76 * term ** 2)
    )
    lam_f = sec["bf"] / (2 * sec["tf"])
    lam_w = sec["hw"] / sec["tw"]
    lam_pf = 0.38 * math.sqrt(E_STEEL / Fy)
    lam_pw = 3.76 * math.sqrt(E_STEEL / Fy)
    compact = lam_f <= lam_pf and lam_w <= lam_pw
    Mp = Fy * sec["Zx"] / 1e6
    Lb_mm = Lb_m * 1000.0
    if Lb_mm <= Lp:
        Mn = Mp
        governs = "yielding (F2-1, Lb<=Lp)"
    elif Lb_mm <= Lr:
        Mn_ltb = Cb * (Mp - (Mp - 0.7 * Fy * sec["Sx"] / 1e6) * ((Lb_mm - Lp) / (Lr - Lp)))
        Mn = min(Mp, Mn_ltb)
        governs = "inelastic LTB (F2-2)"
    else:
        sl = Lb_mm / rts
        Fcr = (Cb * math.pi ** 2 * E_STEEL / sl ** 2) * math.sqrt(1.0 + 0.078 * jc_sxho * sl ** 2)
        Mn = min(Mp, Fcr * sec["Sx"] / 1e6)
        governs = "elastic LTB (F2-3)"
    phiMn = 0.90 * Mn
    return dict(
        Lp_mm=_r(Lp, 1), Lr_mm=_r(Lr, 1), Lb_mm=_r(Lb_mm, 0), rts_mm=_r(rts, 1), Cb=Cb,
        lambda_flange=_r(lam_f, 2), lambda_flange_p=_r(lam_pf, 2),
        lambda_web=_r(lam_w, 2), lambda_web_p=_r(lam_pw, 2),
        compact=compact, Zx_mm3=_r(sec["Zx"], 0), Mp_kNm=_r(Mp, 2),
        Mn_kNm=_r(Mn, 2), phi_Mn_kNm=_r(phiMn, 2), dc_ratio=_r(Mu_kNm / phiMn, 3),
        status="PASS" if Mu_kNm <= phiMn else "FAIL",
        governs=governs,
    )


def aisc_g2_shear(sec, Fy, Vu_kN):
    """AISC 360-16 G2.1, welded built-up web: Aw = d*tw, Cv1 = 1.0 when h/tw <= 1.10*sqrt(5.34*E/Fy)."""
    Aw = sec["h"] * sec["tw"]
    lim = 1.10 * math.sqrt(5.34 * E_STEEL / Fy)
    Cv = 1.0 if sec["hw"] / sec["tw"] <= lim else None
    if Cv is None:
        raise ValueError("h/tw beyond the Cv=1.0 range; case not supported")
    Vn = 0.6 * Fy * Aw * Cv / 1000.0
    phiVn = 0.90 * Vn
    return dict(Aw_mm2=_r(Aw, 0), h_over_tw=_r(sec["hw"] / sec["tw"], 2),
                h_over_tw_limit=_r(lim, 2), Cv=Cv, Vn_kN=_r(Vn, 2),
                phi_Vn_kN=_r(phiVn, 2), dc_ratio=_r(Vu_kN / phiVn, 3),
                status="PASS" if Vu_kN <= phiVn else "FAIL")


def aisc_e3_compression(A, r, Fy, KL_m, Pu_kN):
    """AISC 360-16 E3, flexural buckling of a compression member."""
    KL = KL_m * 1000.0
    lam = KL / r
    Fe = math.pi ** 2 * E_STEEL / lam ** 2
    if Fy / Fe <= 2.25:
        Fcr = 0.658 ** (Fy / Fe) * Fy
        branch = "inelastic (E3-2)"
    else:
        Fcr = 0.877 * Fe
        branch = "elastic (E3-3)"
    Pn = Fcr * A / 1000.0
    phiPn = 0.90 * Pn
    return dict(KL_over_r=_r(lam, 1), lambda_limit=_r(4.71 * math.sqrt(E_STEEL / Fy), 1),
                Fe_MPa=_r(Fe, 1), Fcr_MPa=_r(Fcr, 2), branch=branch, Pn_kN=_r(Pn, 2),
                phi_Pn_kN=_r(phiPn, 2), dc_ratio=_r(Pu_kN / phiPn, 3),
                slenderness_ok=lam <= 200.0,
                status="PASS" if Pu_kN <= phiPn else "FAIL")


# ------------------------------------------------------------------ ASCE 7-16
_EXP = {"B": (365.76, 7.0), "C": (274.32, 9.5), "D": (213.36, 11.5)}


def kz(z_m, exposure):
    zg, alpha = _EXP[exposure]
    zz = max(z_m, 4.6)
    return 2.01 * (zz / zg) ** (2.0 / alpha)


def wind_qz(V_ms, z_m, exposure, Kzt=1.0, Kd=0.85, Ke=1.0):
    """ASCE 7-16 Eq. 26.10-1: qz = 0.613 Kz Kzt Kd Ke V^2 (Pa)."""
    K = kz(z_m, exposure)
    q = 0.613 * K * Kzt * Kd * Ke * V_ms ** 2
    return dict(Kz=_r(K, 3), qz_kPa=_r(q / 1000.0, 3), z_m=z_m, exposure=exposure,
                V_ms=V_ms)


def wind_wall_pressure(qz_kPa, G, Cp, GCpi=0.18, qi_kPa=None):
    """ASCE 7-16 Eq.27.3-1: governing sign of +/-GCpi for windward (Cp>=0 -> -GCpi) and leeward (Cp<0 -> +GCpi)."""
    qi = qz_kPa if qi_kPa is None else qi_kPa
    signed_gcpi = -GCpi if Cp >= 0 else GCpi
    return dict(G=G, Cp=Cp, GCpi=signed_gcpi,
                p_kPa=_r(qz_kPa * G * Cp - qi * signed_gcpi, 3))


def asce_elf(SDS, SD1, R, Ie, T_s, W_kN, TL=6.0):
    """ASCE 7-16 12.8 equivalent lateral force."""
    Cs1 = SDS / (R / Ie)
    Cs2 = SD1 / (T_s * R / Ie) if T_s <= TL else SD1 * TL / (T_s ** 2 * R / Ie)
    Cs_min = max(0.044 * SDS * Ie, 0.01)
    Cs = min(Cs1, Cs2)
    Cs = max(Cs, Cs_min)
    V = Cs * W_kN
    return dict(Cs_base=_r(Cs1, 4), Cs_period=_r(Cs2, 4), Cs_min=_r(Cs_min, 4),
                Cs=_r(Cs, 4), governs=("T-based" if Cs == Cs2 and Cs2 < Cs1 else "SDS-based"),
                V_kN=_r(V, 1))


def approx_T(h_n_m, system="steel_mrf"):
    """ASCE 7-16 Table 12.8-2 approximate period T = Ct hn^x."""
    Ct, x = (0.048, 0.75) if system == "steel_mrf" else (0.0466, 0.9)
    return Ct * h_n_m ** x


# --------------------------------------------------------------------- footing
def footing_size(P_kN, M_kNm, qa_kPa, square=True, thk_m=0.60, min_B_m=1.0):
    """Required footing plan size for qmax = (P+Wf)/A + 6M/(B L^2) <= qa."""
    best = None
    B = 0.60
    while B <= 14.0:
        Wf = RHO_CONC * thk_m * B * B
        A = B * B
        qmax = (P_kN + Wf) / A + 6.0 * M_kNm / (B * B * B)
        if qmax <= qa_kPa:
            best = B
            break
        B += 0.01
    if best is None:
        raise ValueError("no footing size within 14 m")
    B = max(math.ceil(best / 0.05) * 0.05, min_B_m)
    Wf = RHO_CONC * thk_m * B * B
    A = B * B
    qmax = (P_kN + Wf) / A + 6.0 * M_kNm / (B ** 3)
    qmin = (P_kN + Wf) / A - 6.0 * M_kNm / (B ** 3)
    return dict(B_m=_r(B, 2), L_m=_r(B, 2), A_m2=_r(A, 2), W_footing_kN=_r(Wf, 1),
                min_practical_B_m=min_B_m,
                q_max_kPa=_r(qmax, 1), q_min_kPa=_r(qmin, 1),
                status="PASS" if qmax <= qa_kPa else "FAIL")


def footing_punching(Pu_kN, B_m, c1_mm, c2_mm, d_mm, fc, phi=0.75):
    """ACI 318-19 22.6.5.2 two-way shear at the column perimeter."""
    qu = Pu_kN / (B_m ** 2)                      # kPa
    b1, b2 = c1_mm + d_mm, c2_mm + d_mm
    Vu = Pu_kN - qu * (b1 / 1000.0) * (b2 / 1000.0)
    bo = 2 * (b1 + b2)
    vc = 0.33 * math.sqrt(fc)
    phiVc = phi * vc * bo * d_mm / 1000.0
    return dict(qu_kPa=_r(qu, 1), Vu_kN=_r(Vu, 1), bo_mm=_r(bo, 0),
                vc_MPa=_r(vc, 3), phi_Vc_kN=_r(phiVc, 1),
                dc_ratio=_r(Vu / phiVc, 3), status="PASS" if Vu <= phiVc else "FAIL")


def footing_oneway(Pu_kN, B_m, c_mm, d_mm, fc, phi=0.75):
    """ACI 318-19 one-way shear at d from the column face."""
    qu = Pu_kN / (B_m ** 2)
    av = B_m / 2.0 - c_mm / 2000.0 - d_mm / 1000.0
    Vu = qu * av * B_m
    vc = 0.17 * math.sqrt(fc)
    phiVc = phi * vc * (B_m * 1000.0) * d_mm / 1000.0
    return dict(av_m=_r(av, 2), Vu_kN=_r(Vu, 1), phi_Vc_kN=_r(phiVc, 1),
                dc_ratio=_r(Vu / phiVc, 3), status="PASS" if Vu <= phiVc else "FAIL")


# ------------------------------------------------------------------------- ACI
def beta1(fc):
    return min(0.85, max(0.85 - 0.05 * (fc - 28.0) / 7.0, 0.65))


def rc_beam_flexure(b_mm, d_mm, fc, fy, Mu_kNm, phi=0.90):
    """ACI 318-19 singly reinforced rectangular section, tension-controlled check."""
    Mn_req = Mu_kNm * 1e6 / phi                       # N.mm
    k = fy ** 2 / (1.7 * fc * b_mm)
    bq = -fy * d_mm
    c_ = Mn_req
    disc = bq ** 2 - 4 * k * c_
    if disc < 0:
        raise ValueError("section inadequate for singly reinforced design")
    As = (-bq - math.sqrt(disc)) / (2 * k)
    a = As * fy / (0.85 * fc * b_mm)
    c = a / beta1(fc)
    et = 0.003 * (d_mm - c) / c
    As_min = max(0.25 * math.sqrt(fc) / fy, 1.4 / fy) * b_mm * d_mm
    As_design = max(As, As_min)
    a2 = As_design * fy / (0.85 * fc * b_mm)
    phiMn = phi * As_design * fy * (d_mm - a2 / 2.0) / 1e6
    return dict(As_req_mm2=_r(As, 0), As_min_mm2=_r(As_min, 0),
                As_design_mm2=_r(As_design, 0),
                rho=_r(As_design / (b_mm * d_mm), 5), a_mm=_r(a, 1),
                c_mm=_r(c, 1), eps_t=_r(et, 4),
                tension_controlled=et >= 0.005,
                phi_Mn_kNm=_r(phiMn, 1),
                status="PASS" if phiMn >= Mu_kNm - 0.5 else "FAIL")


def rc_beam_shear(b_mm, d_mm, fc, fy, Vu_kN, phi=0.75):
    """ACI 318-19 22.5.5.1 Vc + 9.6.3.3 minimum stirrups."""
    Vc = 0.17 * math.sqrt(fc) * b_mm * d_mm / 1000.0
    Vs_req = max(Vu_kN / phi - Vc, 0.0)
    Avs_req = Vs_req * 1000.0 / (fy * d_mm)
    Avs_min = max(0.062 * math.sqrt(fc) * b_mm / fy, 0.35 * b_mm / fy)
    Avs = max(Avs_req, Avs_min)
    return dict(Vc_kN=_r(Vc, 1), Vs_req_kN=_r(Vs_req, 1),
                Av_over_s_req=_r(Avs_req, 4), Av_over_s_min=_r(Avs_min, 4),
                Av_over_s=_r(Avs, 4), governs=("strength" if Avs_req >= Avs_min else "minimum"))


def rc_column_axial(Ag_mm2, Ast_mm2, fc, fy, phi=0.65):
    """ACI 318-19 22.4.2.1 tied column, concentric limit 0.80 Po."""
    Po = 0.85 * fc * (Ag_mm2 - Ast_mm2) + fy * Ast_mm2
    phiPn = phi * 0.80 * Po / 1000.0
    rho = Ast_mm2 / Ag_mm2
    return dict(Po_kN=_r(Po / 1000.0, 1), phi_Pn_max_kN=_r(phiPn, 1),
                rho=_r(rho, 4), rho_ok=0.01 <= rho <= 0.08)


def bar_area(dia):
    return math.pi * dia ** 2 / 4.0


# ----------------------------------------------------------------- base plate
def base_plate(Pu_kN, B_mm, N_mm, fc, Fy, d_col_mm, A2_over_A1=1.0, phi_c=0.65, bf_col_mm=None):
    """AISC DG1 Section 3.1.2: concrete bearing + plate thickness l = max(m, n, lambda*n')."""
    A1 = B_mm * N_mm
    Pp = 0.85 * fc * A1 * min(math.sqrt(A2_over_A1), 2.0)
    phiPp = phi_c * Pp / 1000.0
    fp = Pu_kN * 1000.0 / A1                     # MPa
    m = (N_mm - 0.95 * d_col_mm) / 2.0
    if bf_col_mm is not None:
        n = (B_mm - 0.80 * bf_col_mm) / 2.0
        X = (4.0 * d_col_mm * bf_col_mm / ((d_col_mm + bf_col_mm) ** 2)) * (Pu_kN / phiPp)
        X = min(max(X, 0.0), 1.0)
        lam = min(1.0, 2.0 * math.sqrt(X) / (1.0 + math.sqrt(max(1.0 - X, 0.0))))
        n_prime = math.sqrt(d_col_mm * bf_col_mm) / 4.0
        lam_n_prime = lam * n_prime
        l_gov = max(m, n, lam_n_prime)
    else:
        n = None
        lam_n_prime = None
        l_gov = m
    tp = math.sqrt(2.0 * fp * l_gov ** 2 / (0.90 * Fy))
    out = dict(A1_mm2=_r(A1, 0), phi_Pp_kN=_r(phiPp, 1), fp_MPa=_r(fp, 3),
               m_mm=_r(m, 1))
    if bf_col_mm is not None:
        out.update(n_mm=_r(n, 1), lambda_n_prime_mm=_r(lam_n_prime, 1))
    out.update(l_gov_mm=_r(l_gov, 1), tp_req_mm=_r(tp, 1),
               status="PASS" if Pu_kN <= phiPp else "FAIL")
    return out


def deflection_udl(w_kN_m, L_m, I_mm4, limit_ratio=250.0):
    """5wL^4/(384EI) simply supported, w in N/mm."""
    w = w_kN_m                                  # kN/m == N/mm
    L = L_m * 1000.0
    d = 5 * w * L ** 4 / (384 * E_STEEL * I_mm4)
    return dict(delta_mm=_r(d, 1), limit_mm=_r(L / limit_ratio, 1),
                status="PASS" if d <= L / limit_ratio else "FAIL")


def moment_udl(w_kN_m, L_m):
    return w_kN_m * L_m ** 2 / 8.0


def moment_point(P_kN, L_m):
    return P_kN * L_m / 4.0
