#!/usr/bin/env python3
"""Generate the statistical lines of autohv_bicmos180_case.lib from stat_model.json.

Phase 3. A LINE TRANSFORM over autohv_bicmos180_case.lib.in, the same shape as
tools/gen_models.py over the .inc, and for the same reason: the authored file carries 492
lines of device structure -- thermal networks, avalanche generators, VCR/VCC terms, gmin
shunts -- that no statistical model describes. This tool rewrites only the 130 lines the
model owns and passes everything else through.

  A generator never reads the file it writes. Input is the .in template; the tool refuses
  to run if the input path resolves to the output path.

WHAT IT OWNS
------------
  .subckt signatures        pass through (parameter lists are authored)
  .param AUM2               the area norm
  .param DVTH_MM            MOS / VDMOS threshold mismatch
  .param DWREL_MM/DLREL_MM  MOS edge mismatch
  .param mtot               VDMOS width multiplicity
  .param RMM / CMM          resistor / capacitor mismatch
  .param BVCBO              BJT breakdown (ruling AD1)
  .param DIS/DBF/AREAEFF    BJT and diode Is and beta mismatch (ruling Q4, Phase 3h)

  The MOS, capacitor, resistor, BJT and diode wrapper bodies are generated (mos_wrapper,
  cap_wrapper, res_wrapper, bjt_wrapper, dio_wrapper); authored device structure the
  model does not describe -- VCR/VCC terms, avalanche generators, sense sources -- rides
  through as `*KEEPLINE` lines in the template. The list above is the parameters the
  generated bodies carry.

TWO CONVENTIONS THIS FIXES
--------------------------
1. `AUM2` omitted `M`. stat_model.json's own `local_mismatch._convention` reads
   "sigma = A / sqrt(W*L*M) for MOS", so the wrapper contradicted the model it was meant
   to implement: device multiplicity did not reduce mismatch sigma at all. This is the
   first bug recorded in this program, and the M=4 mirror test is its acceptance.

2. AGAUSS's third argument is a SIGMA SCALE, not a clip. `AGAUSS(0, X, 3)` means X is the
   3-sigma value, so sigma = X/3 -- it does not truncate the distribution at 3 sigma.
   Every coefficient is now emitted as `AGAUSS(0, <1 sigma>, 1)` so that the number a
   reader sees in the file IS the model's 1-sigma value in foundry units, traceable to a
   named entry in stat_model.json rather than scaled by a factor they have to notice.

    python tools/gen_wrappers.py            # write the .lib
    python tools/gen_wrappers.py --check    # regenerate to memory, byte-compare, exit 1
"""
from __future__ import annotations

import argparse
import json
import math
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from inc_parse import IncParseError, tt_of  # noqa: E402
from measure_stat_directions import VT_THERMAL  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
MODEL = ROOT / "models" / "stat_model.json"
TEMPLATE = ROOT / "autohv_bicmos180_case.lib.in"
LIB = ROOT / "autohv_bicmos180_case.lib"

GUARD = "+1e-12"          # keeps sqrt() finite when a geometry is zero
VDMOS_GUARD = "1e-6"


def fmt(x: float) -> str:
    """Six significant figures, no exponent games -- these land in a SPICE file."""
    return "%.6g" % x


def load() -> dict:
    return json.loads(MODEL.read_text(encoding="utf-8"))["local_mismatch"]


# Lateral diffusion / contacted-stripe length used for the junction geometry. Authored, not
# statistical: it is a layout constant, and the previous wrappers hardcoded the same 0.5 um.
LD = "0.5u"


def mos_wrapper(dev: str, w_def: str, l_def: str, lm: dict, gv: dict) -> list[str]:
    """The whole BSIM3 wrapper body. Phase 3b, with ruling Q1 for the finger geometry.

    KNOBS. Four independent deterministic n-sigma dials replace the single Z_*, which
    moved Vth, W and L together -- a scenario no process produces, since the three are
    independent. Z_VT=X is exactly Z_VT=X Z_W=X Z_L=X, which is how the 118 callers
    migrate; Z_BETA is new and had no Z_* equivalent.

    BETA. Driven through the BSIM3 instance parameter `mulu0` (verified: ngspice accepts it
    and it moves Id). Id does not move by the full 1+DBETA in saturation -- velocity
    saturation and series resistance absorb part of it -- which is correct physics, not a
    scaling error.

    EDGE BIAS. Z_DW_ACT_* and Z_DL_POLY were declared with live corner values and consumed by
    NOTHING: their applies_to says `additive-in-wrapper`, and no wrapper existed to honour it.
    Same class of defect as VBE/VF before Finding A. The sign and scale must match how the
    harness measured the direction -- it perturbs lint/wint with scale=-0.5, and dL=-2*dlint,
    so a +1 sigma draw means L LONGER by +sigma metres. Hence `+ sigma*Z`, additive in metres.
    The width bias is added to EACH FINGER (W/NF + bias), not to the total: all NF gates
    cross one active strip whose edges carry the CD bias, so total width moves by NF*bias.
    Adding it to the total (the 2026-10 form) under-biased an NF-finger device NF-fold;
    acceptance B4 (NF=4 shift = 4x the NF=1 shift) caught it. Identical at NF=1, so the
    measured directions (NF=1 benches) do not move. The length bias is per gate already.

    GATE RESISTOR. RSH_GATE * (W/NF) / (3*L*NF): the 1/3 is the distributed-gate result for a
    single-side-fed poly finger. It is a series element on the gate, so DC is untouched (no
    gate current) and only AC/transient see it -- which is the point of adding it.

    FINGER GEOMETRY (ruling Q1). NF fingers sit on NF+1 diffusion stripes, drain and source
    taking half each, and ngspice multiplies the per-finger value by m = NF*M:

        AD = AS = (W/NF)*LD*(NF+1)/(2*NF)

    exact at NF=1, and totalling 1.5 and 2.5 stripe-areas at NF=2 and NF=4.

    PD/PS are the FIELD-OXIDE sidewall perimeter only: BSIM3 handles the gate-side sidewall
    through cjswg, so the gate-facing edge is excluded (ruling Q1). An end stripe exposes
    three sides (W_f + 2*LD); an interior stripe, sharing both long sides with gates, exposes
    only its two short sides (2*LD):

        PD = PS = [2*(W_f + 2*LD) + (NF-1)*2*LD] / (2*NF)

    At NF=1 this is W_f + 2*LD. The previous wrapper used 2*(W_f + LD), i.e. it counted BOTH
    long edges, so it double-counted the gate-facing sidewall. Sidewall junction capacitance
    therefore drops by about one W_f of perimeter per finger -- a real, intended change.
    """
    d = lm[dev]
    s_vt = d["A_VT"]["value"] / 1000.0        # mV.um -> V.um
    s_be = d["A_BETA"]["value"] / 100.0       # %.um  -> relative.um
    s_w = d["A_W"]["value"] / 100.0
    s_l = d["A_L"]["value"] / 100.0

    dw_var = "DW_ACT_LV" if dev in gv["DW_ACT_LV"]["shared_by"] else "DW_ACT_HV"
    s_dw = gv[dw_var]["sigma"]
    s_dl = gv["DL_POLY"]["sigma"]
    rg_nom, rg_sig = gv["RSH_GATE"]["nominal"], gv["RSH_GATE"]["sigma"]

    def mm(name, coef, knob):
        return (".param %s={MM_ON*AGAUSS(0, %s/sqrt(AUM2%s), 1) + %s*%s/sqrt(AUM2%s)}"
                % (name, fmt(coef), GUARD, knob, fmt(coef), GUARD))

    return [
        ".subckt %s d g s b params: W=%s L=%s M=1 NF=1 Z_VT=0 Z_BETA=0 Z_W=0 Z_L=0"
        % (dev, w_def, l_def),
        "* Phase 3b. Coefficients are 1 sigma in foundry units, from local_mismatch.%s" % dev,
        "* in models/stat_model.json. AGAUSS's third argument is a sigma SCALE, not a clip.",
        ".param AUM2={(W/1u)*(L/1u)*M}",
        mm("DVTH_MM", s_vt, "Z_VT"),
        mm("DBETA_MM", s_be, "Z_BETA"),
        mm("DWREL_MM", s_w, "Z_W"),
        mm("DLREL_MM", s_l, "Z_L"),
        "* Global edge bias, additive in metres: +1 sigma means WIDER/LONGER, matching how",
        "* measure_stat_directions perturbs lint/wint (scale=-0.5, dL=-2*dlint).",
        "* Applied PER FINGER: every finger crosses the same active strip, so each one",
        "* gains the full active-CD bias and the total width moves by NF times it.",
        ".param WF={(W/NF)*(1+DWREL_MM) + %s*Z_%s}" % (fmt(s_dw), dw_var),
        ".param LEFF={L*(1+DLREL_MM) + %s*Z_DL_POLY}" % fmt(s_dl),
        ".param LD=%s" % LD,
        "* Ruling Q1: shared stripes; PD excludes the gate-facing sidewall (BSIM3 cjswg).",
        ".param ADF={WF*LD*(NF+1)/(2*NF)}",
        ".param PDF={(2*(WF+2*LD) + (NF-1)*2*LD)/(2*NF)}",
        ".param RG={%s*exp(%s*Z_RSH_GATE)*WF/(3*LEFF*NF)}" % (fmt(rg_nom), fmt(rg_sig)),
        "M0 d gi s b %s_INT W={WF} L={LEFF} m={NF*M} delvto={DVTH_MM} mulu0={1+DBETA_MM}"
        " AD={ADF} AS={ADF} PD={PDF} PS={PDF}" % dev,
        "RGATE g gi {RG}",
    ] + junction_breakdown_lines(dev, gv) + [
        ".ends %s" % dev,
    ]


def card_value(dev: str, name: str) -> float:
    """A TT number off this device's BSIM3 card in the template, read never typed."""
    card = dev + "_INT"
    body = re.search(r"^\.model\s+" + card + r"\s.*?(?=^\.model|\Z)",
                     INC_TEMPLATE.read_text(encoding="utf-8"), re.S | re.M | re.I)
    if not body:
        raise SystemExit("gen_wrappers: no card %s" % card)
    q = re.search(r"^\+\s*" + name + r"\s*=\s*(.+?)\s*$", body.group(0), re.M | re.I)
    if not q:
        raise SystemExit("gen_wrappers: %s has no %s" % (card, name))
    try:
        return tt_of(q.group(1))
    except IncParseError as exc:
        raise SystemExit("gen_wrappers: %s.%s: %s" % (card, name, exc))


def junction_bv(dev: str) -> float:
    """Drain/source junction avalanche breakdown (V) from the card's own nsub and xj.

    Plane one-sided abrupt Si junction (Sze, Physics of Semiconductor Devices):
        BV_pp = 60 * (N/1e16)^-3/4 V
    A shallow source/drain breaks down at its cylindrical edge, radius r_j = xj. The edge
    factor BV_cyl/BV_pp is the EXACT ratio of two Okuto-Crowell ionisation integrals, the
    cylinder at r_j against the plane, both at this card's nsub (D-2026-12-27-1). It
    replaced Sze & Gibbons' 1966 closed form, which is ~17 % low at these r_j/W ratios
    (0.487 against 0.589 for NMOS5V0; pdk_validation/gated_diode/). Only the ratio comes
    from the integral; the plane BV stays Sze's measurement-anchored curve.
    nsub is the bulk (well) doping, the lightly doped side of the junction. D-2026-12-26-5.
    """
    n = card_value(dev, "nsub")
    xj_cm = card_value(dev, "xj") * 1e2
    bv_pp = 60.0 * (n / 1e16) ** -0.75
    return bv_pp * _oc_cyl_bv(n, xj_cm, 300.15) / _oc_plane_bv(n, 300.15)


def junction_rsc(dev: str) -> float:
    """Avalanche space-charge resistance (ohm * um of perimeter), Sze:
        R_sc = W^2 / (2 * eps_Si * v_sat * A)
    with W the depletion width at breakdown and A the cylindrical edge that breaks down,
    1 um of perimeter x (pi/2)*xj. eps_Si = 1.04e-12 F/cm, v_sat = 1e7 cm/s."""
    n = card_value(dev, "nsub")
    xj_cm = card_value(dev, "xj") * 1e2
    w_cm = 2.67e10 * n ** -0.875
    area_cm2 = 1e-4 * (math.pi / 2) * xj_cm
    return w_cm * w_cm / (2 * 1.04e-12 * 1e7 * area_cm2)


def bjt_cb_rsc(bvcbo: float) -> float:
    """Collector-base avalanche space-charge resistance (ohm * um^2), Sze, as junction_rsc:
        R_sc = W^2 / (2 * eps_Si * v_sat * A)
    The BJT cards carry no collector doping, so N is the one-sided plane junction that
    breaks down at the authored BVCBO (Sze's BV_pp = 60*(N/1e16)^-3/4 inverted), and W is
    its depletion width at breakdown, 2.67e10*N^-7/8 cm. A is the drawn emitter area,
    AREA*100 um^2*M (D3), the smallest area the collector-base junction can have, so R_sc
    is an upper bound. It sets only the slope above BVCBO. D-2026-12-28-1."""
    n = 1e16 * (bvcbo / 60.0) ** (-4.0 / 3.0)
    w_cm = 2.67e10 * n ** -0.875
    return w_cm * w_cm / (2 * 1.04e-12 * 1e7 * 1e-8)


# Okuto & Crowell (1975) impact-ionisation coefficients for Si, with their temperature
# terms (the COMSOL / Sentaurus default set): (a [1/V], b [V/cm], c [1/K], d [1/K]),
#   alpha(E, T) = a*(1 + c*(T-300)) * E * exp(-[b*(1 + d*(T-300)) / E]^2)
OKUTO_CROWELL = {"n": (0.426, 4.81e5, 3.05e-4, 6.86e-4),
                 "p": (0.243, 6.53e5, 5.35e-4, 5.67e-4)}
Q_E, EPS_SI = 1.602e-19, 1.04e-12


def _oc_alpha(carrier: str, e: float, t: float) -> float:
    a, b, c, d = OKUTO_CROWELL[carrier]
    return a * (1 + c * (t - 300)) * e * math.exp(-(b * (1 + d * (t - 300)) / e) ** 2)


def _oc_plane_bv(n: float, t: float, pts: int = 400) -> float:
    """Plane one-sided abrupt junction BV (V) at doping n and temperature t (K): the
    voltage at which the hole-initiated ionisation integral reaches 1 (Sze)."""
    def integral(v):
        w = math.sqrt(2 * EPS_SI * v / (Q_E * n))
        em, dx = 2 * v / w, w / pts
        acc, total = 0.0, 0.0
        for i in range(pts):
            e = max(em * (1 - (i + 0.5) / pts), 1.0)
            ap, an = _oc_alpha("p", e, t), _oc_alpha("n", e, t)
            total += ap * math.exp(-acc) * dx
            acc += (ap - an) * dx
        return total
    lo, hi = 1.0, 2000.0
    for _ in range(50):
        mid = math.sqrt(lo * hi)
        lo, hi = (mid, hi) if integral(mid) < 1 else (lo, mid)
    return math.sqrt(lo * hi)


def _oc_cyl_bv(n: float, rj: float, t: float, pts: int = 2000) -> float:
    """Cylindrical one-sided abrupt junction BV (V), radius rj (cm), doping n, temperature
    t (K), depletion approximation: E(r) = q n (rd^2 - r^2) / (2 eps r) on rj <= r <= rd.
    Bisects the depletion edge rd until the hole-initiated ionisation integral (taken from
    the junction outward, as in _oc_plane_bv) reaches 1; returns the integral of E."""
    k = Q_E * n / (2 * EPS_SI)

    def integral(rd):
        dr = (rd - rj) / pts
        acc, total, volts = 0.0, 0.0, 0.0
        for i in range(pts):
            r = rj + (i + 0.5) * dr
            e = max(k * (rd * rd - r * r) / r, 1.0)
            ap, an = _oc_alpha("p", e, t), _oc_alpha("n", e, t)
            total += ap * math.exp(-acc) * dr
            acc += (ap - an) * dr
            volts += e * dr
        return total, volts
    # Bracket: the cylinder's depletion reach at breakdown is below the plane's (its field
    # crowds at r_j), so rj + w_plane already overshoots; a fixed far bound overflows exp().
    w_plane = math.sqrt(2 * EPS_SI * _oc_plane_bv(n, t) / (Q_E * n))
    lo, hi = rj * 1.0001, rj + w_plane
    if integral(hi)[0] < 1:
        raise SystemExit("gen_wrappers: cylinder BV bracket too small (n=%g rj=%g)" % (n, rj))
    for _ in range(60):
        mid = 0.5 * (lo + hi)
        lo, hi = (mid, hi) if integral(mid)[0] < 1 else (lo, mid)
    return integral(0.5 * (lo + hi))[1]


def junction_tcbv(dev: str) -> float:
    """Relative BV temperature coefficient (1/K) of this card's junction, from the
    Okuto-Crowell ionisation integral at the card's nsub: the secant from -40 to 150 C,
    normalised to 27 C. Avalanche BV rises with T because the phonon-limited mean free
    path shortens. Only the RATIO is taken from the integral; the 27 C BV stays Sze's.
    Evaluated on the cylindrical edge at r_j = xj, where the junction breaks down
    (D-2026-12-27-1): its peak field is higher than a plane junction's and ionisation
    there depends less on T, so the edge tempco is ~40 % below the plane one."""
    n = card_value(dev, "nsub")
    xj_cm = card_value(dev, "xj") * 1e2
    b_cold, b_27, b_hot = (_oc_cyl_bv(n, xj_cm, t) for t in (233.15, 300.15, 423.15))
    return (b_hot - b_cold) / (b_27 * 190.0)


def junction_breakdown_lines(dev: str, gv: dict) -> list[str]:
    """Avalanche breakdown of the drain and source junctions. BSIM3 (level 49) models
    junction capacitance and leakage but no breakdown, so a drain pushed far past its
    rating conducted nothing.

    Written as a behavioral current, not a diode: ngspice puts its global gmin across every
    diode, so a breakdown diode leaked 1 pA/V far below BV and moved the subthreshold-swing
    extraction by up to 13 mV/dec. The current is a softplus in V_T,
        I = (V_T / R) * [max(x, 0) + ln(1 + exp(-|x|))],   x = (V_rev - BV) / V_T,
    exponentially negligible below BV (~e^-38 at 1 V below), a knee at BV, and the avalanche
    space-charge resistance R above it. R = rsc / (perimeter in um): breakdown sits on the
    cylindrical junction edge, so it scales with the field-oxide perimeter PDF * NF * M.
    Forward conduction, leakage and capacitance stay with the BSIM3 junction.

    TEMPERATURE (D-2026-12-26-6): BV(T) = JBV*(1 + TCBV*(T - 27)), TCBV from the
    Okuto-Crowell ionisation integral at this card's doping (junction_tcbv). The factor
    sits in the B expression, not in a .param, because ngspice evaluates `temper` in a
    .param once at setup but in a B source at every temperature.

    STATISTICS (D-2026-12-26-6): JBV = BV27*exp(sigma*Z_BV_<dev>), the same lognormal
    form and sigma as every other BV in this PDK (_BV_template, ruling AD1). One process
    variable per device: the well doping that sets BV is a lot-level quantity. MC draws
    it through ZP_BV_<dev>; presets 17/18 set it to -/+3 sigma."""
    bv = junction_bv(dev)
    rsc = junction_rsc(dev)
    tc = junction_tcbv(dev)
    sigma = gv["_BV_template"]["sigma"]
    vt = "(8.617e-5*(temper+273.15))"
    bvt = "(JBV*(1+%.4g*(temper-27)))" % tc
    pairs = (("d", "b"), ("s", "b")) if dev.startswith("N") else (("b", "d"), ("b", "s"))

    def br(name, hi, lo):
        x = "((V(%s,%s)-%s)/%s)" % (hi, lo, bvt, vt)
        return ("%s %s %s I={%s*JPER/%.4g*(max(%s,0)+ln(1+exp(-abs(%s))))}"
                % (name, hi, lo, vt, rsc, x, x))

    return [
        "* Junction avalanche breakdown, BV from this card's nsub/xj (Sze plane BV x exact",
        "* Okuto-Crowell cylinder/plane ratio at r_j = xj, D-2026-12-27-1): %.2f V at 27 C;" % bv,
        "* space-charge R %.3g ohm*um of perimeter. BSIM3 models none (D-2026-12-26-5)." % rsc,
        "* Tempco %+.3g /K from the same edge integral; lognormal %.3g sigma (D-2026-12-26-6)."
        % (tc, sigma),
        ".param JBV={%.4g*exp(%s*Z_BV_%s)}" % (bv, fmt(sigma), dev),
        ".param JPER={PDF*NF*M/1u}",
        br("BJBD", *pairs[0]),
        br("BJBS", *pairs[1]),
    ]


def mos_lines(dev: str, lm: dict) -> dict[str, str]:
    """AUM2 + the three MOS mismatch params, from this device's named coefficients."""
    d = lm[dev]
    a_vt = d["A_VT"]["value"] / 1000.0        # mV.um -> V.um
    a_w = d["A_W"]["value"] / 100.0           # %.um  -> relative.um
    a_l = d["A_L"]["value"] / 100.0
    out = {
        # M belongs here: see the module docstring, rule 1.
        "AUM2": ".param AUM2={(W/1u)*(L/1u)*M}",
    }
    for name, coef in (("DVTH_MM", a_vt), ("DWREL_MM", a_w), ("DLREL_MM", a_l)):
        out[name] = (".param %s={MM_ON*AGAUSS(0, %s/sqrt(AUM2%s), 1)"
                     " + Z_**%s/sqrt(AUM2%s)}"
                     % (name, fmt(coef), GUARD, fmt(coef), GUARD))
    return out


def vdmos_lines(dev: str, lm: dict) -> dict[str, str]:
    """VDMOS is WIDTH-normalised, not area-normalised.

    The ladder is quoted as 3 sigma at the W_REF = 10 um reference cell and the model says
    in as many words that it must not be converted into a Pelgrom area coefficient. So the
    divisor is sqrt(mtot) with mtot = (W/W_REF)*M, and only the 3->1 sigma restatement
    changes here.
    """
    three = lm["_VDMOS"]["A_VT"]["ladder"][dev]
    one = three / 3.0
    return {
        "mtot": ".param mtot={(W/W_REF)*M}",
        # Z_* drove this single term only, so Z_VT is an exact one-for-one
        # replacement -- unlike the MOS case, where one dial moved three terms.
        "DVTH_MM": (".param DVTH_MM={MM_ON*AGAUSS(0, %s, 1)/sqrt(max(mtot,%s))"
                    " + Z_VT*%s/sqrt(max(mtot,%s))}"
                    % (fmt(one), VDMOS_GUARD, fmt(one), VDMOS_GUARD)),
    }


INC_TEMPLATE = ROOT / "autohv_bicmos180_case_models.inc.in"


def edge_corrections() -> dict:
    """{card: {narrow, short}} from the MODEL CARD template -- read, never typed.

    The ngspice semiconductor-R model computes its own effective geometry as L-short and
    W-narrow. Any wrapper arithmetic on L or W must be done on the EFFECTIVE value and
    converted back, or it lands on the wrong lever:

      * M parallel copies: widening the drawn strip to M*W lets the model subtract `narrow`
        ONCE where M strips each lose it, overstating width by (M-1)*narrow -- measured as a
        0.6 % error at M=2.
      * a relative perturbation on the drawn L scales (L*RMM - short) instead of
        RMM*(L - short), so the realised sigma is out by L/(L-short) -- about 1 % at
        L = 10 um, which would have made acceptance B5 miss by that much.

    MEASURED, not assumed: the model applies BOTH corrections on BOTH edges, so the
    effective geometry is L-2*short and W-2*narrow. An L/W sweep on the bare card
    gives offsets of 2.031e-07 and 2.433e-07 against card values of 1e-07 and
    1.2e-07. Using 1x left acceptance B5 about 1 % short, which is how this was
    caught.
    """
    out = {}
    card = None
    for line in INC_TEMPLATE.read_text(encoding="utf-8").splitlines():
        m = re.match(r"\.model\s+(\S+)\s", line, re.I)
        if m:
            card = m.group(1)
            continue
        q = re.match(r"\+\s*(narrow|short)\s*=\s*(.+?)\s*$", line, re.I)
        if q and card:
            try:
                out.setdefault(card, {})[q.group(1).lower()] = tt_of(q.group(2))
            except IncParseError as exc:
                raise SystemExit("gen_wrappers: %s.%s: %s" % (card, q.group(1), exc))
    return out


def cap_wrapper(dev: str, l_def: str, w_def: str, keep: list, lm: dict) -> list:
    """Capacitor with an area AND a perimeter term (ruling Q3).

    NOMINAL  C = cj*A + cjsw*P, the densities split so total C is unchanged at the
    100x100 um golden geometry. Away from it C/area now depends on size, which is the
    point and is acceptance B6.

    SIGMA    sigma^2 = A_C^2/A + A_CPER^2/P, divided by M. The perimeter carries 20 % of
    the variance for the MIM pair and 50 % for CMOM/CFRINGE, whose matching really is
    edge-defined.

    ONE SCALE FACTOR FOR BOTH M AND MISMATCH, and it has to be solved rather than guessed.
    Scaling both dimensions by sqrt(x) multiplies AREA by x but PERIMETER only by sqrt(x),
    so the old `LS=sqrt(CMM)` trick would have realised only about 0.85x the intended sigma
    on the 30 %-perimeter types -- and M parallel copies have the same problem, since M
    copies multiply area and perimeter alike. So solve for the k that makes the TOTAL come
    out right:

        k^2*(1-f) + k*f = M*CMM,    f = C_perimeter / C_total at the nominal geometry

    which is a quadratic with one positive root, and collapses to k=1 at M=CMM=1. f is
    computed per instance from the densities and the drawn L, W, so it tracks geometry
    instead of being pinned at the reference.

    M IS NOT FOLDED INTO k (2026-12-22). The solve above originally used M*CMM, i.e. M copies
    were drawn as ONE cap of k^2 = ~M times the area. That gets the nominal total right but
    gives that one cap a perimeter of only ~sqrt(M) copies' worth, so a CPER (cjsw) process
    shift moved M copies no more than a single M-times-area cap -- the opposite of what B6
    requires and of the physics (M copies carry M perimeters). The copies now go to the
    element's own `m` multiplier, which ngspice honours on a model capacitor (checked:
    m=4 of 2x2 um CMIM_STD = 4 x 4.531 fF = 18.125 fF vs one 4x4 um = 17.063 fF), and k
    solves for the mismatch alone:  k^2*(1-f) + k*f = CMM.
    """
    ac = lm["_CAPACITORS"]["A_C"]["per_type"][dev] / 100.0          # %.um -> rel.um
    ap = lm["_CAPACITORS"]["A_CPER"]["per_type"][dev] / 100.0       # %.um^0.5 -> rel.um^0.5
    sp = lm["_CAPACITORS"]["nominal_split"]["per_type"][dev]
    cj, cjsw = sp["cj_area_F_per_m2"], sp["cjsw_perimeter_F_per_m"]

    body = [".subckt %s p n params: L=%s W=%s M=1 Z_C=0" % (dev, l_def, w_def)]
    body += ["* " + c[len("*KEEP"):].lstrip() for c in keep if c.startswith("*KEEP ")]
    body += [
        "* Phase 3e. 1-sigma coefficients from local_mismatch._CAPACITORS; densities from",
        "* its nominal_split, which holds total C at the 100x100 um golden geometry.",
        ".param AUM2={(L/1u)*(W/1u)}",
        ".param PUM={2*((L/1u)+(W/1u))}",
        ".param CSIG={sqrt(%s/(AUM2+1e-12) + %s/(PUM+1e-12))/sqrt(M)}"
        % (fmt(ac ** 2), fmt(ap ** 2)),
        ".param CMM={1 + MM_ON*AGAUSS(0, CSIG, 1) + Z_C*CSIG}",
        ".param CJA=%s" % fmt(cj),
        ".param CJP=%s" % fmt(cjsw),
        ".param CARE={CJA*L*W}",
        ".param CPER={CJP*2*(L+W)}",
        ".param C0NOM={CARE+CPER}",
        "* f = perimeter share of C at this geometry; k solves k^2(1-f)+kf = CMM.",
        "* The M copies go to the element's m, so each keeps its own perimeter.",
        ".param FPER={CPER/(CARE+CPER)}",
        ".param TGT={CMM}",
        ".param KS={(-FPER + sqrt(FPER*FPER + 4*(1-FPER)*TGT))/(2*(1-FPER))}",
    ]
    body += [k[len("*KEEPLINE "):] for k in keep
             if k.startswith("*KEEPLINE ") and ".param VCC" in k]
    body += ["C0     p n %s_INT L={L*KS} W={W*KS} m={M}" % dev]
    body += [k[len("*KEEPLINE "):] for k in keep
             if k.startswith("*KEEPLINE ") and k[len("*KEEPLINE "):].startswith("Cextra")]
    body += [".ends %s" % dev]
    return body


def emission_of_card(dev: str) -> float:
    """The card's emission coefficient (diode `n`, BJT `nf`), read never typed.

    Two of the four BJTs carry nf = 1.02/1.03 and the six diodes run 1.03 to 1.22, so a
    single constant would be wrong by up to 22 % -- the Finding A lesson.
    """
    card = dev + "_INT"
    body = re.search(r"^\.model\s+" + card + r"\s.*?(?=^\.model|\Z)",
                     INC_TEMPLATE.read_text(encoding="utf-8"), re.S | re.M | re.I)
    if not body:
        raise SystemExit("gen_wrappers: no card %s" % card)
    for name in ("n", "nf"):
        q = re.search(r"^\+\s*" + name + r"\s*=\s*(.+?)\s*$", body.group(0), re.M | re.I)
        if q:
            try:
                return tt_of(q.group(1))
            except IncParseError as exc:
                raise SystemExit("gen_wrappers: %s.%s: %s" % (card, name, exc))
    return 1.0


def junction_sigmas(dev: str, lm: dict, n: float) -> tuple:
    """(sigma_is_rel_per_um, sigma_bf_rel_per_um) in Pelgrom form (ruling Q4).

    A_VBE is a VOLTAGE quote of a saturation-current variable, so the current-mismatch
    coefficient is that voltage over n*V_T -- the same conversion as Finding A, with the
    card's own emission coefficient. A_IS is DERIVED this way rather than declared, so the
    whole junction family keeps one story.
    """
    b = lm["_BJT"]
    s_is = (b["A_VBE"]["value"] / 1000.0) / (n * VT_THERMAL)   # mV.um -> relative.um
    s_bf = b["A_BF"]["value"] / 100.0                          # %.um  -> relative.um
    return s_is, s_bf


def bjt_wrapper(dev: str, keep: list, lm: dict, gv: dict, n: float,
                a_def: str = "0.04") -> list:
    """BJT with INDEPENDENT Is and beta mismatch (ruling Q4).

    The old wrapper had one AREAEFF term doing all the work. In Gummel-Poon `area` scales
    Is but NOT bf, so that single term was an Is mismatch wearing a general name, and beta
    mismatch was absent from this PDK entirely.

    Is mismatch rides on `area`, which is exact: Is_eff = area*Is, and an area ratio is a
    Vbe shift of n*V_T*ln(ratio) at fixed Ic. So no extra node is needed for it. The sign
    is set so that +Z_VBE means a HIGHER Vbe, i.e. a SMALLER Is -- matching the knob's name
    rather than the parameter it happens to drive.

    Beta mismatch has no instance parameter at all, so it needs a circuit: sense the base
    current through a 0 V source and return a fraction of it with a CCCS. KCL at the
    external base node gives I_ext = Ib*(1-GB), so apparent beta scales by 1/(1-GB); set
    GB = d/(1+d) and the scaling is exactly 1+d, not a small-signal approximation.

    AREA*M also gives M its two correct effects at once: Is scales with M, and sigma falls
    as 1/sqrt(AREA*100*M).
    """
    s_is, s_bf = junction_sigmas(dev, lm, n)
    t = gv["_BV_template"]
    entry = next(a for a in t["applies_to"] if a.get("target") == "wrapper_BVCBO")
    # The AREA default is AUTHORED per device and equals its fabrication minimum
    # (NPN_LV 0.04, the others 0.10). Hardcoding one value put three wrappers
    # below their own minimum, which preflight's defaults=minima check caught.
    body = [".subckt %s c b e params: AREA=%s M=1 Z_VBE=0 Z_BF=0" % (dev, a_def)]
    body += ["* " + c[len("*KEEP"):].lstrip() for c in keep if c.startswith("*KEEP ")]
    body += [
        "* Phase 3h. AREA is a multiple of the 100 um^2 cell, so area_um2 = AREA*100*M.",
        ".param AUM2={AREA*100*M}",
        "* +Z_VBE = higher Vbe = SMALLER Is, hence the minus sign on the area multiplier.",
        ".param DIS={MM_ON*AGAUSS(0, %s/sqrt(AUM2%s), 1) + Z_VBE*%s/sqrt(AUM2%s)}"
        % (fmt(s_is), GUARD, fmt(s_is), GUARD),
        ".param DBF={MM_ON*AGAUSS(0, %s/sqrt(AUM2%s), 1) + Z_BF*%s/sqrt(AUM2%s)}"
        % (fmt(s_bf), GUARD, fmt(s_bf), GUARD),
        ".param AREAEFF={AREA*M*(1-DIS)}",
        "* exact, not small-signal: apparent beta scales by 1/(1-GB) = 1+DBF",
        ".param GB={DBF/(1+DBF)}",
        ".param BVCBO={%s*exp(%s*Z_BV_%s)}" % (fmt(entry["tt_V"][dev]), fmt(t["sigma"]), dev),
    ]
    body += [k[len("*KEEPLINE "):] for k in keep
             if k.startswith("*KEEPLINE ") and ".param MAV" in k]
    body += [k[len("*KEEPLINE "):] for k in keep
             if k.startswith("*KEEPLINE ") and k[len("*KEEPLINE "):].startswith("Vsen ")]
    # Avalanche (D-2026-12-28-1). Vq senses Q0's OWN collector current, so only the
    # transport current is multiplied: Iaval = (M-1)*Ic. The previous wrapper sensed at
    # the terminal, which includes Iaval itself, so Iaval = (M-1)/(2-M)*Ic ran away at
    # M = 2, i.e. at 0.841*BVCBO for n = 4, and an emitter-open device broke down there.
    # With the base open the loop now runs away where (beta+1)(M-1) = 1, which is
    # BVCEO = BVCBO/(beta+1)^(1/n). The current flows collector->base inside an NPN and
    # base->collector inside a PNP; the old wrapper used the NPN direction on both PNPs.
    # Bbv is the collector-base junction's own breakdown at BVCBO, the softplus form of
    # the MOS junctions (D-2026-12-26-5): the clamped Miller factor alone (M <= 84)
    # multiplies a leakage-level Ic and never conducts with the emitter open.
    stale = [k for k in keep if k.startswith("*KEEPLINE Bavl ")]
    if stale:
        raise SystemExit("%s: *KEEPLINE Bavl in the template; the avalanche lines are "
                         "generated now (D-2026-12-28-1): %s" % (dev, stale[0]))
    pnp = dev.startswith("PNP")
    vrev = "V(b,ci)" if pnp else "V(ci,b)"
    pins = "b ci" if pnp else "ci b"
    vt = "(8.617e-5*(temper+273.15))"
    x = "((%s-BVCBO)/%s)" % (vrev, vt)
    body += [
        "Vbsen b bi DC 0",
        "Vq ci cq DC 0",
        "Q0 cq bi e %s_INT area={AREAEFF}" % dev,
        "Fbeta e b Vbsen {GB}",
        "Bavl %s I={ abs(i(Vq))*( 1/(1 - (min(max(%s,0)/BVCBO,0.997))**MAV_BJT) - 1 ) }"
        % (pins, vrev),
        ".param RSC={%s/(AREA*100*M)}" % fmt(round(bjt_cb_rsc(float(entry["tt_V"][dev])), -1)),
        "Bbv %s I={%s/RSC*(max(%s,0)+ln(1+exp(-abs(%s))))}" % (pins, vt, x, x),
    ]
    body += [".ends %s" % dev]
    return body


def dio_wrapper(dev: str, keep: list, lm: dict, n: float,
                a_def: str = "0.04") -> list:
    """Diode with an Is mismatch derived the same way as the BJT's (ruling Q4).

    Only one term: `area` scales Is exactly, and the diode has no beta. A_IS comes from
    A_VBE/(n*V_T) with the card's own n, so a Schottky (n = 1.08) and a 24 V Zener
    (n = 1.22) get different coefficients from the same declared voltage.

    The Zeners' breakdown tempco is an authored series source (`*KEEPLINE B_tc c ci`,
    the built-in D model ignores tbv1 in ngspice-45); when one is present the diode
    connects to ci. Phase 3h (8900a64) dropped these lines (the bodies were generated without
    passing *KEEPLINE through) and every Zener lost its BV tempco: DZ_12V measured
    -0.88 mV/C against +7.12 before; restored 2026-12-22.
    """
    s_is, _ = junction_sigmas(dev, lm, n)
    tc = [k[len("*KEEPLINE "):] for k in keep
          if k.startswith("*KEEPLINE ") and k[len("*KEEPLINE "):].startswith("B_tc ")]
    unknown = [k for k in keep if k.startswith("*KEEPLINE ")
               and not k[len("*KEEPLINE "):].startswith("B_tc ")]
    if unknown:
        raise ValueError("%s: *KEEPLINE the diode wrapper does not place: %s" % (dev, unknown))
    body = [".subckt %s a c params: AREA=%s M=1 Z_IS=0" % (dev, a_def)]
    body += ["* " + k[len("*KEEP"):].lstrip() for k in keep if k.startswith("*KEEP ")]
    body += [
        "* Phase 3h. A_IS = A_VBE/(n*V_T), n read per card (Finding A physics).",
        ".param AUM2={AREA*100*M}",
        ".param DIS={MM_ON*AGAUSS(0, %s/sqrt(AUM2%s), 1) + Z_IS*%s/sqrt(AUM2%s)}"
        % (fmt(s_is), GUARD, fmt(s_is), GUARD),
        ".param AREAEFF={AREA*M*(1+DIS)}",
    ]
    body += tc
    body += ["D0 a %s %s_INT area={AREAEFF}" % ("ci" if tc else "c", dev),
             ".ends %s" % dev]
    return body


def res_wrapper(dev: str, l_def: str, w_def: str, keep: list[str], lm: dict,
                gv: dict) -> list[str]:
    """NS-segmented resistor with contact heads (ruling Q2, brief 5.3).

    NOMINAL.  R = [ RSH*L/W_eff + NS*2*R_HEAD ] / M

    The sheet part is NS-INDEPENDENT: NS segments of length L/NS in series carry the same
    sheet resistance as one of length L. What NS buys is contact heads -- two per segment --
    so the head term grows linearly with NS. M parallel copies divide the whole thing, which
    the sheet element gets for free by widening to W_eff*M (M strips of width W_eff are one
    strip of width M*W_eff at the same sheet resistance).

    `rsh` is already statistical on the card, so the global sheet variation arrives through
    the model and must NOT be re-applied here. The wrapper's old RSH0 param was dead code
    duplicating that nominal, free to drift from it; it is gone.

    LOCAL SIGMA.  Four terms, from the ruled 64/16/10/10 variance shares:

        sigma_rel = sqrt( A_RSH^2 + A_W^2 + NS*(A_LEND^2 + SIG_HEAD^2) ) / sqrt(W*L*M)

    Sheet and width are area-law and so NS-independent; end and head grow as sqrt(NS) because
    each segment contributes its own. At the W=L=10 um, NS=1, M=1 reference this reproduces
    today's lumped sigma exactly, which is acceptance B5.

    RMM scales BOTH the sheet element and the head element, so it perturbs the total
    resistance rather than only the body -- applying it to L alone would leave the head term
    unperturbed and make the realised sigma fall short of the model's.

    EDGE BIAS.  Poly resistors take DL_POLY on their WIDTH (applies_to: poly_resistor_W).
    Sign matches the harness, which perturbs `narrow` at scale=-1.0, and narrow reduces
    effective width -- so +1 sigma means WIDER by +sigma metres. The diffusion and well types
    carry no poly edge, so they get no width bias.
    """
    ec = edge_corrections().get(dev + "_INT", {})
    one = {k: lm["_RESISTORS"][k]["per_type"][dev]
           for k in ("A_RSH", "A_W", "A_LEND", "SIG_HEAD")}
    # %.um -> relative.um
    a_rsh, a_w = one["A_RSH"] / 100.0, one["A_W"] / 100.0
    a_end, a_hd = one["A_LEND"] / 100.0, one["SIG_HEAD"] / 100.0
    rh = gv["_RHEAD_template"]
    poly = dev in ("RPOLY_HI", "RPOLY_LO")

    body = [
        ".subckt %s p n params: L=%s W=%s NS=1 M=1 Z_R=0" % (dev, l_def, w_def),
    ]
    # authored type comments, carried through with the marker prefix stripped
    body += ["* " + c[len("*KEEP"):].lstrip() for c in keep if c.startswith("*KEEP ")]
    body += [
        "* Phase 3d. Coefficients are 1 sigma in foundry units from "
        "local_mismatch._RESISTORS.",
        ".param AUM2={(L/1u)*(W/1u)*M}",
        "* sheet and width are area-law; end and head grow as sqrt(NS), one per segment.",
        ".param SR={sqrt(%s + %s + NS*(%s + %s))}"
        % (fmt(a_rsh ** 2), fmt(a_w ** 2), fmt(a_end ** 2), fmt(a_hd ** 2)),
        ".param RMM={1 + MM_ON*AGAUSS(0, SR/sqrt(AUM2%s), 1) + Z_R*SR/sqrt(AUM2%s)}"
        % (GUARD, GUARD),
    ]
    if poly:
        body.append(".param WEFF={W + %s*Z_DL_POLY}" % fmt(gv["DL_POLY"]["sigma"]))
    else:
        body.append(".param WEFF={W}")
    body += [
        ".param RHEAD={%s*exp(%s*Z_RHEAD_%s)}" % (fmt(rh["nominal"]), fmt(rh["sigma"]), dev),
    ]
    # the authored VCR coefficients, verbatim
    body += [k[len("*KEEPLINE "):] for k in keep
             if k.startswith("*KEEPLINE ") and ".param VCR" in k]
    body += [
        "* Perturb and parallel the EFFECTIVE geometry, then convert back, so the"
        " model's own",
        "* L-short / W-narrow corrections land where they belong (see edge_corrections).",
        ".param SHORT=%s" % fmt(ec.get("short", 0.0)),
        ".param NARROW=%s" % fmt(ec.get("narrow", 0.0)),
        ".param LDRAWN={(L-2*SHORT)*RMM + 2*SHORT}",
        ".param WDRAWN={M*(WEFF-2*NARROW) + 2*NARROW}",
        "* two contact heads per segment, so the head term is the only NS-dependent nominal.",
        "* The heads lead the chain (p -> ph); the body R0 + BVCR follows and ends on `n`, so",
        "* the authored VCR law sees exactly the body, as before the heads existed.",
        "RHD  p ph {NS*2*RHEAD*RMM/M}",
        "R0   ph mid %s_INT L={LDRAWN} W={WDRAWN}" % dev,
    ]
    # The authored BVCR source spans the body from `p` to `n`. With the heads in front, the
    # body starts at the internal `ph`, so its controlling voltages are re-pointed from
    # V(p,.) to V(ph,.) and its far node stays `n`. (D-2026-12-23-5: with the heads at the
    # far end instead -- BVCR ending on an internal `nh` -- the 200 V level shifter's
    # operating point stopped converging; series order is otherwise immaterial.)
    for k in keep:
        if k.startswith("*KEEPLINE ") and k[len("*KEEPLINE "):].startswith("BVCR"):
            line = k[len("*KEEPLINE "):]
            moved = line.replace("V(p,", "V(ph,")
            if moved == line or "V(p," in moved:
                raise SystemExit("gen_wrappers: %s BVCR does not reference V(p,.) as "
                                 "expected: %s" % (dev, line))
            body.append(moved)
    body += [
        ".ends %s" % dev,
    ]
    return body


def res_lines(dev: str, lm: dict) -> dict[str, str]:
    one = lm["_RESISTORS"]["lumped_today_1sigma_pct_um"][dev] / 100.0
    return {
        "AUM2": ".param AUM2={(L/1u)*(W/1u)}",
        "RMM": (".param RMM={1+MM_ON*AGAUSS(0, %s/sqrt(AUM2%s), 1)"
                " + Z_**%s/sqrt(AUM2%s)}"
                % (fmt(one), GUARD, fmt(one), GUARD)),
    }


def cap_lines(dev: str, lm: dict) -> dict[str, str]:
    one = lm["_CAPACITORS"]["A_C"][dev] / 100.0
    return {
        "AUM2": ".param AUM2={(L/1u)*(W/1u)}",
        "CMM": (".param CMM={1+MM_ON*AGAUSS(0, %s/sqrt(AUM2%s), 1)"
                " + Z_**%s/sqrt(AUM2%s)}"
                % (fmt(one), GUARD, fmt(one), GUARD)),
    }


def bjt_lines(dev: str, gv: dict) -> dict[str, str]:
    """BVCBO: TT in volts from the _BV_template wrapper target, sigma from the template."""
    t = gv["_BV_template"]
    entry = next(a for a in t["applies_to"] if a.get("target") == "wrapper_BVCBO")
    tt = entry["tt_V"][dev]
    return {"BVCBO": ".param BVCBO={%s*exp(%s*Z_BV_%s)}"
                     % (fmt(tt), fmt(t["sigma"]), dev)}


def generate() -> str:
    if TEMPLATE.resolve() == LIB.resolve():
        raise SystemExit("gen_wrappers: template and output are the same file; a generator "
                         "must never read the file it writes")
    model = json.loads(MODEL.read_text(encoding="utf-8"))
    lm, gv = model["local_mismatch"], model["global_variables"]

    MOS = [d for d in lm if isinstance(lm[d], dict) and "A_VT" in lm[d] and "A_W" in lm[d]]
    VDMOS = list(lm["_VDMOS"]["A_VT"]["ladder"])
    RES = list(lm["_RESISTORS"]["lumped_today_1sigma_pct_um"])
    CAP = list(lm["_CAPACITORS"]["A_C"])
    BJT = list(next(a for a in gv["_BV_template"]["applies_to"]
                    if a.get("target") == "wrapper_BVCBO")["tt_V"])

    out, dev, repl = [], None, {}
    pending_res, pending_cap, pending_j, keep = None, None, None, []
    for line in TEMPLATE.read_text(encoding="utf-8").splitlines():
        mk = re.match(r"\* <<<MOS_WRAPPER (\S+) W=(\S+) L=(\S+)>>>", line)
        if mk:
            out.extend(mos_wrapper(mk.group(1), mk.group(2), mk.group(3), lm, gv))
            continue
        bk = re.match(r"\* <<<(BJT|DIO)_WRAPPER (\S+) AREA=(\S+)>>>", line)
        if bk:
            pending_j = (bk.group(1), bk.group(2), bk.group(3))
            keep = []
            continue
        if pending_j is not None:
            if line.startswith("*KEEP"):
                keep.append(line)
                continue
            jkind, jdev, jarea = pending_j
            nj = emission_of_card(jdev)
            if jkind == "BJT":
                out.extend(bjt_wrapper(jdev, keep, lm, gv, nj, jarea))
            else:
                out.extend(dio_wrapper(jdev, keep, lm, nj, jarea))
            pending_j, keep = None, []
        ck = re.match(r"\* <<<CAP_WRAPPER (\S+) L=(\S+) W=(\S+)>>>", line)
        if ck:
            pending_cap = (ck.group(1), ck.group(2), ck.group(3))
            keep = []
            continue
        if pending_cap is not None:
            if line.startswith("*KEEP"):
                keep.append(line)
                continue
            out.extend(cap_wrapper(pending_cap[0], pending_cap[1], pending_cap[2], keep, lm))
            pending_cap, keep = None, []
        rk = re.match(r"\* <<<RES_WRAPPER (\S+) L=(\S+) W=(\S+)>>>", line)
        if rk:
            pending_res = (rk.group(1), rk.group(2), rk.group(3))
            keep = []
            continue
        if pending_res is not None:
            if line.startswith("*KEEP"):
                keep.append(line)
                continue
            out.extend(res_wrapper(pending_res[0], pending_res[1], pending_res[2],
                                   keep, lm, gv))
            pending_res, keep = None, []
        m = re.match(r"\.subckt (\S+) ", line)
        if m:
            dev = m.group(1)
            if dev in list(lm["_VDMOS"]["A_VT"]["ladder"]):
                line = line.replace("Z_VT=0", "Z_VT=0")
            if dev in MOS:
                repl = mos_lines(dev, lm)
            elif dev in VDMOS:
                repl = vdmos_lines(dev, lm)
            elif dev in RES:
                repl = res_lines(dev, lm)
            elif dev in CAP:
                repl = cap_lines(dev, lm)
            elif dev in BJT:
                repl = bjt_lines(dev, gv)
            else:
                repl = {}
            out.append(line)
            continue
        p = re.match(r"\.param (\w+)=", line)
        if p and p.group(1) in repl:
            out.append(repl[p.group(1)])
            continue
        out.append(line)
    return "\n".join(out) + "\n"


def keepline_losses(template: str, generated: str) -> list[str]:
    """Every authored `*KEEPLINE` must survive into the library. A line is matched on its
    first two tokens (the element name and its first node, or `.param NAME=value`), so a
    deliberate node re-point -- BVCR's far node moves to `nh` -- still matches, while a
    line no wrapper emitter placed does not. Counted per key, so a line emitted for one
    device cannot cover the same line lost from another. Phase 3h lost all three Zener
    B_tc sources this way, and nothing noticed for two months."""
    from collections import Counter

    def key(line: str) -> tuple:
        return tuple(line.split(None, 2)[:2])

    want = Counter(key(l[len("*KEEPLINE "):]) for l in template.splitlines()
                   if l.startswith("*KEEPLINE "))
    have = Counter(key(l) for l in generated.splitlines()
                   if l.strip() and not l.startswith("*"))
    return ["%s x%d (emitted %d)" % (" ".join(k), n, have[k])
            for k, n in sorted(want.items()) if have[k] < n]


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--check", action="store_true",
                    help="regenerate and byte-compare; exit 1 on drift")
    args = ap.parse_args(argv)

    text = generate()
    lost = keepline_losses(TEMPLATE.read_text(encoding="utf-8"), text)
    if lost:
        print("error: *KEEPLINE lines the generator did not place:")
        for l in lost:
            print("   ", l)
        return 1
    if args.check:
        if LIB.read_text(encoding="utf-8") != text:
            print("stale: %s differs from the generator output" % LIB.name)
            return 1
        print("ok: %s is current" % LIB.name)
        return 0
    LIB.write_text(text, encoding="utf-8", newline="\n")
    print("wrote %s" % LIB.name)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
