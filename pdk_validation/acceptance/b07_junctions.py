#!/usr/bin/env python3
"""B7: BJT dVbe and diode dIs mismatch scale as 1/sqrt(area) (brief v3 S10).

BJT  (NPN_LV, PNP_LAT, NPN_HV, PNP_HV), diode-connected at a fixed current DENSITY, so a
     4x area change moves only the mismatch:
       - Z_VBE = +1: dVbe(4x area) / dVbe(1x) = 0.5, and dVbe(1x) = A_VBE/sqrt(area) to the
         ln(1-x) curvature of the exact area perturbation;
       - driver N=200 (Z_VBE and Z_BF together): sigma(Vbe) ratio 0.5 +-15 %.
diode (DIO_PN, DIO_FAST, DIO_SCH, DZ_5V6 forward), at a fixed current density high enough
     that V_f >> n*V_T (at 10 nA the Schottky sat only a few n*V_T up, where the -1 in
     Is*(exp(V/nV_T)-1) breaks the log recovery -- a bench error, measured 0.89x). Series
     resistance drops out: the current is forced and RS is not perturbed.
       - Z_IS = +1: the Is change recovered from the forward-voltage shift,
         dIs/Is = exp(-dV/(n*V_T)) - 1, is A_IS/sqrt(area) with A_IS = A_VBE/(n*V_T) and n
         the card's own (ruling Q4); and it halves at 4x area.
"""
from __future__ import annotations

import math
import re
import statistics
import sys

from _accept import INC, Check, main_for, mc, op_runs, sd, stat_model, values

BJTS = {"NPN_LV": +1, "PNP_LAT": -1, "NPN_HV": +1, "PNP_HV": -1}
DIODES = ("DIO_PN", "DIO_FAST", "DIO_SCH", "DZ_5V6")
AREAS = (0.04, 0.16)          # 4 and 16 um^2 (AREA is a multiple of the 100 um^2 cell)
J_BJT = 1e-6 / 0.04           # A per AREA unit
J_DIO = 1e-6 / 0.04          # V_f >> n*V_T even for the Schottky; RS is
                              # unperturbed and the current is forced, so RS drops out of dV
VT = 0.025852                 # stat_model _BJT.A_IS.V_T_27C


def card_n(dev: str) -> float:
    text = INC.read_text(encoding="utf-8")
    blk = re.search(r"^\.model\s+%s_INT\b(.*?)(?=^\.model|\Z)" % dev, text,
                    re.M | re.S | re.I).group(1)
    v = re.search(r"^\+\s*(?:n|nf)\s*=\s*([-+0-9.eE]+)\s*$", blk, re.M | re.I)
    return float(v.group(1)) if v else 1.0


def bjt_bench(dev: str, area: float, extra: str = "") -> list[str]:
    i = J_BJT * area
    if BJTS[dev] > 0:
        return ["I1 0 cb %g" % i, "XQ cb cb 0 %s AREA=%g %s" % (dev, area, extra)]
    return ["Vdd e 0 3", "XQ cb cb e %s AREA=%g %s" % (dev, area, extra), "I1 cb 0 %g" % i]


def vbe(dev: str) -> str:
    return "v(cb)" if BJTS[dev] > 0 else "v(e)-v(cb)"


def run() -> list[Check]:
    a_vbe = stat_model()["local_mismatch"]["_BJT"]["A_VBE"]["value"] * 1e-3     # V.um
    rows = []
    for dev in BJTS:
        d = {}
        for a in AREAS:
            v0 = op_runs(bjt_bench(dev, a), {"v": vbe(dev)}, [{}])[0]["v"]
            v1 = op_runs(bjt_bench(dev, a, "Z_VBE=1"), {"v": vbe(dev)}, [{}])[0]["v"]
            d[a] = v1 - v0
        r = d[AREAS[1]] / d[AREAS[0]]
        want = a_vbe / math.sqrt(AREAS[0] * 100)
        rows.append(Check("B7", "%s Z_VBE=+1 dVbe 4 um^2 %.4f mV, 16 um^2 %.4f mV; ratio"
                          % (dev, 1e3 * d[AREAS[0]], 1e3 * d[AREAS[1]]),
                          "%.4f" % r, "0.5 +-3 %", abs(r / 0.5 - 1) <= 0.03))
        rows.append(Check("B7", "%s dVbe at 4 um^2 vs A_VBE/sqrt(area) = %.4f mV"
                          % (dev, 1e3 * want), "%.4f mV" % (1e3 * d[AREAS[0]]), "+-3 %",
                          abs(d[AREAS[0]] / want - 1) <= 0.03))
        s = []
        for a in AREAS:
            lines = bjt_bench(dev, a) + ["*@probe vbe %s" % vbe(dev), ".op"]
            s.append(sd(values(mc(lines, "b7_%s_%g" % (dev, a), "mismatch"), "vbe")))
        rows.append(Check("B7", "%s driver N=200 sigma(Vbe) %.4f -> %.4f mV; ratio"
                          % (dev, 1e3 * s[0], 1e3 * s[1]), "%.4f" % (s[1] / s[0]),
                          "0.5 +-15 %", abs(s[1] / s[0] / 0.5 - 1) <= 0.15))

    for dev in DIODES:
        n = card_n(dev)
        got, vf = {}, 0.0
        for a in AREAS:
            i = J_DIO * a
            base = ["I1 0 an %g" % i]
            v0 = op_runs(base + ["XD an 0 %s AREA=%g" % (dev, a)], {"v": "v(an)"}, [{}])[0]["v"]
            v1 = op_runs(base + ["XD an 0 %s AREA=%g Z_IS=1" % (dev, a)],
                         {"v": "v(an)"}, [{}])[0]["v"]
            got[a] = math.exp(-(v1 - v0) / (n * VT)) - 1
            vf = vf or v0
        want = a_vbe / (n * VT) / math.sqrt(AREAS[0] * 100)
        rows.append(Check("B7", "%s (n=%.3g, Vf %.3f V) Z_IS=+1 dIs/Is from dVf at 4 um^2 vs "
                          "A_VBE/(n V_T)/sqrt(area) = %.4f %%" % (dev, n, vf, 100 * want),
                          "%.4f %%" % (100 * got[AREAS[0]]), "+-1 %",
                          abs(got[AREAS[0]] / want - 1) <= 0.01))
        r = got[AREAS[1]] / got[AREAS[0]]
        rows.append(Check("B7", "%s dIs/Is 16 um^2 / 4 um^2" % dev, "%.4f" % r, "0.5 +-1 %",
                          abs(r / 0.5 - 1) <= 0.01))
    return rows


if __name__ == "__main__":
    sys.exit(main_for(run))
