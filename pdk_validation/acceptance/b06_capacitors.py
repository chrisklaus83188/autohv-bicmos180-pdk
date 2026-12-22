#!/usr/bin/env python3
"""B6: capacitors -- M copies, perimeter term, local sigma (brief v3 S10).

  a. M=4 -> 4C exactly.
  b. M=4 -> sigma/C halves (Z_C = +1, exact) and equals the closed form
     sqrt(A_C^2/A + A_CPER^2/P)/sqrt(M); the driver's N=200 sample agrees (one device).
  c. The perimeter term is visible: C/area is not constant with size, and equals
     cj + cjsw*P/A at 2x2, 10x10 and 100x100 um.
  d. M copies shift MORE than one cap of M times the area under the perimeter variable:
     the brief says "under Z_DW", but capacitors carry no width-bias variable; their
     edge-defined process variable is CPER_<type> on cjsw, which is the same physics (M
     copies carry M perimeters, one big cap carries ~sqrt(M)). Before 2026-12-22 the
     wrapper drew M copies as one k^2 = M-times-area cap and this check failed by
     construction; M now goes to the element's `m`.
"""
from __future__ import annotations

import math
import statistics
import sys

from _accept import Check, main_for, mc, op_runs, stat_model, values

DEVICES = ("CMIM_STD", "CMIM_HI", "CMOM", "CFRINGE")
EXACT = 1e-9


def run() -> list[Check]:
    caps = stat_model()["local_mismatch"]["_CAPACITORS"]
    rows = []
    for dev in DEVICES:
        ac = caps["A_C"]["per_type"][dev] / 100.0
        ap = caps["A_CPER"]["per_type"][dev] / 100.0
        sp = caps["nominal_split"]["per_type"][dev]
        cj, cjsw = sp["cj_area_F_per_m2"], sp["cjsw_perimeter_F_per_m"]
        geo = {"c2": (2, 2, 1), "c2m4": (2, 2, 4), "c4": (4, 4, 1), "c10": (10, 10, 1),
               "c100": (100, 100, 1)}
        circ = ["Vp p 0 0"]
        pr = {}
        for k, (l, w, m) in geo.items():
            circ.append("X%s p 0 %s L=%gu W=%gu M=%d" % (k, dev, l, w, m))
            pr[k] = "@c.x%s.c0[capacitance]" % k
        circ += ["Xz1 p 0 %s L=2u W=2u M=1 Z_C=1" % dev, "Xz4 p 0 %s L=2u W=2u M=4 Z_C=1" % dev]
        pr["z1"], pr["z4"] = "@c.xz1.c0[capacitance]", "@c.xz4.c0[capacitance]"
        base, per = op_runs(circ, pr, [{}, {"ZP_CPER_%s" % dev: 3.0}])

        q = base["c2m4"] / base["c2"]
        rows.append(Check("B6", "%s C(M=4)/C(M=1) at 2x2 um" % dev, "%.10f" % q,
                          "4 +-%g rel" % EXACT, abs(q / 4 - 1) <= EXACT))

        s1, s4 = base["z1"] / base["c2"] - 1, base["z4"] / base["c2m4"] - 1
        want = math.sqrt(ac ** 2 / 4 + ap ** 2 / 8)
        rows.append(Check("B6", "%s sigma/C M=4 / M=1 (%.4f %% -> %.4f %%)"
                          % (dev, 100 * s1, 100 * s4), "%.6f" % (s4 / s1), "0.5 +-1e-6 rel",
                          abs(s4 / s1 / 0.5 - 1) <= 1e-6))
        rows.append(Check("B6", "%s sigma/C at 2x2 vs closed form %.4f %%" % (dev, 100 * want),
                          "%.6f %%" % (100 * s1), "+-1e-5 rel (.lib writes 6 s.f.)",
                          abs(s1 / want - 1) <= 1e-5))

        dens = {k: base[k] / (geo[k][0] * geo[k][1] * 1e-12) for k in ("c2", "c10", "c100")}
        pred = {k: cj + cjsw * 2 * (geo[k][0] + geo[k][1]) * 1e-6 / (geo[k][0] * geo[k][1]
                                                                    * 1e-12) for k in dens}
        err = max(abs(dens[k] / pred[k] - 1) for k in dens)
        rows.append(Check("B6", "%s C/area 2x2 / 10x10 / 100x100 (fF/um^2) = cj + cjsw*P/A"
                          % dev, " / ".join("%.5f" % (1e3 * dens[k]) for k in dens)
                          + "; worst %.1e" % err, "<= 1e-6 rel and not constant",
                          err <= 1e-6 and dens["c2"] > dens["c10"] > dens["c100"]))

        sh = {k: per[k] / base[k] - 1 for k in ("c2", "c2m4", "c4")}
        rows.append(Check("B6", "%s Z_CPER=+3: dC/C one 2x2 %.4f %%, M=4 x 2x2 %.4f %%, "
                          "one 4x4 %.4f %%" % (dev, 100 * sh["c2"], 100 * sh["c2m4"],
                                               100 * sh["c4"]),
                          "M=4/one-4x4 = %.3f" % (sh["c2m4"] / sh["c4"]),
                          "M copies > one big cap; copies = single copy",
                          sh["c2m4"] > sh["c4"] and abs(sh["c2m4"] / sh["c2"] - 1) <= 1e-6))

    dev = "CMOM"
    ac = caps["A_C"]["per_type"][dev] / 100.0
    ap = caps["A_CPER"]["per_type"][dev] / 100.0
    want = math.sqrt(ac ** 2 / 100 + ap ** 2 / 40)
    data = mc(["Vp p 0 0", "X1 p 0 %s L=10u W=10u" % dev,
               "*@probe c @c.x1.c0[capacitance]", ".op"], "b6_mc", "mismatch")
    c = values(data, "c")
    got = statistics.stdev(c) / statistics.mean(c)
    rows.append(Check("B6", "%s driver N=200 sigma/C at 10x10 vs closed form %.4f %%"
                      % (dev, 100 * want), "%.4f %%" % (100 * got), "+-10 %",
                      abs(got / want - 1) <= 0.10))
    return rows


if __name__ == "__main__":
    sys.exit(main_for(run))
