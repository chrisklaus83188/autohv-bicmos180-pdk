#!/usr/bin/env python3
"""B4: global edge bias on fingered MOS (brief v3 S10).

With Z_DW_ACT_* = +3 the NF=4 drain-current shift is 4x the NF=1 shift: every finger crosses
the same active strip, so each gains the full CD bias and the total width moves NF-fold.
With Z_DL_POLY = +3 the shift is NF-invariant: every finger is one gate of the same length.
Devices: LV NMOS (NMOS1V8), LV PMOS (PMOS1V8), NMOS12V.

Driven exactly as the driver drives it: alterparam on the numeric ZP_<VAR> hook, then reset.

Before 2026-12-22 the wrapper added the width bias to the TOTAL width and then divided by NF,
so an NF-finger device got 1/NF of its bias; this check measured 1.00x instead of 4x.

The 4x is geometric. Narrow-width Vth (K3/W0 at BSIM3 defaults) makes dId/dW per finger a
little steeper at W/NF = 5 um than at 20 um, so the ratio lands slightly ABOVE 4; the bound
is +-10 % and the measured value is reported.
"""
from __future__ import annotations

import sys

from _accept import Check, main_for, op_runs, stat_model

DEVICES = {"NMOS1V8": (+1, 0.9, 1.2), "PMOS1V8": (-1, 0.9, 1.2), "NMOS12V": (+1, 6.0, 3.0)}
W, L, Z = 20.0, 0.5, 3.0


def run() -> list[Check]:
    gv = stat_model()["global_variables"]
    rows = []
    for dev, (pol, vds, vgs) in DEVICES.items():
        dw = "DW_ACT_LV" if dev in gv["DW_ACT_LV"]["shared_by"] else "DW_ACT_HV"
        circ = ["Vd d 0 %g" % (pol * vds), "Vg g 0 %g" % (pol * vgs),
                "X1 d g 0 0 %s W=%gu L=%gu NF=1" % (dev, W, L),
                "X4 d g 0 0 %s W=%gu L=%gu NF=4" % (dev, W, L)]
        pr = {"i1": "abs(@m.x1.m0[id])", "i4": "abs(@m.x4.m0[id])"}
        base, wdw, wdl = op_runs(circ, pr, [{}, {"ZP_" + dw: Z}, {"ZP_DL_POLY": Z}])
        s = {k: {n: r["i%d" % n] / base["i%d" % n] - 1 for n in (1, 4)}
             for k, r in (("dw", wdw), ("dl", wdl))}
        r_dw = s["dw"][4] / s["dw"][1]
        rows.append(Check("B4", "%s Z_%s=+3: dId/Id NF=1 %+.4f %%, NF=4 %+.4f %%; ratio"
                          % (dev, dw, 100 * s["dw"][1], 100 * s["dw"][4]),
                          "%.3f" % r_dw, "4 +-10 %", abs(r_dw - 4) <= 0.4))
        r_dl = s["dl"][4] / s["dl"][1]
        rows.append(Check("B4", "%s Z_DL_POLY=+3: dId/Id NF=1 %+.4f %%, NF=4 %+.4f %%; ratio"
                          % (dev, 100 * s["dl"][1], 100 * s["dl"][4]),
                          "%.4f" % r_dl, "1 +-2 %", abs(r_dl - 1) <= 0.02))
    return rows


if __name__ == "__main__":
    sys.exit(main_for(run))
