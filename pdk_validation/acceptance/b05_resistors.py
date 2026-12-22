#!/usr/bin/env python3
"""B5: resistors -- M copies, NS segments, contact heads, local sigma (brief v3 S10).

  a. M=4 -> R/4 exactly.
  b. M=4 -> sigma/R halves (Z_R = +1 knob, exact), and the driver's N=200 sample sigma/R
     matches the closed form (one device, the MC path end to end).
  c. NS = 1, 2, 5, 10: nominal rises by exactly 2(NS-1)*R_HEAD (R_HEAD = 7.5 ohm nominal).
  d. "Z_DL shift 10x at NS=10" -- NOT APPLICABLE as written. No resistor length-bias
     variable exists: stat-model S2.5 rules that the poly CD (DL_POLY) acts on a poly
     resistor's drawn WIDTH, and the diffusion/well types carry no edge variable at all.
     A width bias is the same on every segment, so what the ruling implies -- and what is
     checked instead -- is that the ABSOLUTE body shift under Z_DL_POLY is NS-invariant.
  e. sigma^2 vs NS is linear: intercept = (A_RSH^2 + A_W^2)/(W*L) (sheet and width, flat in
     NS) and slope = (A_LEND^2 + SIG_HEAD^2)/(W*L) (end and head, sigma grows as sqrt(NS)),
     each matching stat_model.json -- the coefficients separated one pair at a time.
  f. At the 10x10 um, NS=1, M=1 reference, sigma equals the old lumped coefficient exactly.
  g. Z_DL_POLY = +1 lengthens every MOS gate by sigma AND widens every poly resistor by the
     same sigma (one poly edge defines both), so the two co-move with opposite signs on
     current: MOS Id down, poly R down.
"""
from __future__ import annotations

import math
import statistics
import sys

from _accept import Check, main_for, mc, op_runs, stat_model, values

DEVICES = ("RPOLY_HI", "RPOLY_LO", "RNWELL", "RNPLUS", "RPPLUS")
POLY = ("RPOLY_HI", "RPOLY_LO")
L, W, V = 20.0, 2.0, 1e-3          # 1 mV keeps the VCR terms below 1e-6 relative
NSS = (1, 2, 5, 10)
RHEAD = 7.5


def r_of(i: str) -> str:
    return "%g/abs(%s)" % (V, i)


def run() -> list[Check]:
    sm = stat_model()
    rr = sm["local_mismatch"]["_RESISTORS"]
    gv = sm["global_variables"]
    rows = []
    for dev in DEVICES:
        a = {k: rr[k]["per_type"][dev] / 100.0 for k in ("A_RSH", "A_W", "A_LEND", "SIG_HEAD")}
        circ = ["Vm1 p1 0 %g" % V, "X1 p1 0 %s L=%gu W=%gu M=1" % (dev, L, W),
                "Vm4 p4 0 %g" % V, "X4 p4 0 %s L=%gu W=%gu M=4" % (dev, L, W),
                "Vz1 z1 0 %g" % V, "XZ1 z1 0 %s L=%gu W=%gu M=1 Z_R=1" % (dev, L, W),
                "Vz4 z4 0 %g" % V, "XZ4 z4 0 %s L=%gu W=%gu M=4 Z_R=1" % (dev, L, W),
                "Vref pr 0 %g" % V, "XR pr 0 %s L=10u W=10u Z_R=1" % dev,
                "Vrn prn 0 %g" % V, "XRN prn 0 %s L=10u W=10u" % dev]
        pr = {"r1": r_of("i(Vm1)"), "r4": r_of("i(Vm4)"), "z1": r_of("i(Vz1)"),
              "z4": r_of("i(Vz4)"), "zref": r_of("i(Vref)"), "rref": r_of("i(Vrn)")}
        for n in NSS:
            circ += ["Vn%d n%d 0 %g" % (n, n, V), "XN%d n%d 0 %s L=%gu W=%gu NS=%d"
                     % (n, n, dev, L, W, n),
                     "Vs%d s%d 0 %g" % (n, n, V), "XS%d s%d 0 %s L=%gu W=%gu NS=%d Z_R=1"
                     % (n, n, dev, L, W, n)]
            pr["n%d" % n] = r_of("i(Vn%d)" % n)
            pr["s%d" % n] = r_of("i(Vs%d)" % n)
        alters = [{}] + ([{"ZP_DL_POLY": 3.0}] if dev in POLY else [])
        res = op_runs(circ, pr, alters)
        v = res[0]

        q = v["r4"] / v["r1"]
        rows.append(Check("B5", "%s R(M=4)/R(M=1)" % dev, "%.9f" % q, "0.25 +-1e-6 rel",
                          abs(q / 0.25 - 1) <= 1e-6))
        s1, s4 = v["z1"] / v["r1"] - 1, v["z4"] / v["r4"] - 1
        rows.append(Check("B5", "%s sigma/R M=4 / M=1 (%.4f %% -> %.4f %%)"
                          % (dev, 100 * s1, 100 * s4), "%.6f" % (s4 / s1), "0.5 +-1e-6 rel",
                          abs(s4 / s1 / 0.5 - 1) <= 1e-6))

        worst = max(abs((v["n%d" % n] - v["n1"]) / (2 * (n - 1) * RHEAD) - 1) for n in NSS[1:])
        rows.append(Check("B5", "%s R(NS)-R(1) vs 2(NS-1)*R_HEAD, NS=2,5,10 (R(1) = %.1f ohm)"
                          % (dev, v["n1"]), "worst %.2e rel" % worst, "<= 1e-4", worst <= 1e-4))

        if dev in POLY:
            p = res[1]
            d = [p["n%d" % n] - v["n%d" % n] for n in NSS]
            spread = max(abs(x / d[0] - 1) for x in d)
            rows.append(Check("B5", "%s Z_DL_POLY=+3 absolute dR, NS=1,2,5,10 (%.4f ohm at NS=1)"
                              % (dev, d[0]), "spread %.2e rel" % spread, "NS-invariant <= 1e-4",
                              spread <= 1e-4))
        else:
            rows.append(Check("B5", "%s Z_DL 10x at NS=10" % dev, "n/a",
                              "no edge variable on a diffusion/well resistor", None))

        var = {n: (v["s%d" % n] / v["n%d" % n] - 1) ** 2 for n in NSS}
        slope = (var[10] - var[1]) / 9.0
        icpt = var[1] - slope
        lin = max(abs((icpt + slope * n) / var[n] - 1) for n in NSS)
        want_i = (a["A_RSH"] ** 2 + a["A_W"] ** 2) / (W * L)
        want_s = (a["A_LEND"] ** 2 + a["SIG_HEAD"] ** 2) / (W * L)
        rows.append(Check("B5", "%s sigma^2 linear in NS (sheet+width flat, end+head ~ NS)" % dev,
                          "%.2e rel" % lin, "<= 1e-6", lin <= 1e-6))
        e = max(abs(icpt / want_i - 1), abs(slope / want_s - 1))
        rows.append(Check("B5", "%s intercept/slope vs JSON (A_RSH^2+A_W^2, A_LEND^2+SIG_HEAD^2)"
                          % dev, "worst %.2e rel" % e,
                          "<= 1e-5 (.lib writes 6 s.f.)", e <= 1e-5))

        lumped = rr["lumped_today_1sigma_pct_um"][dev] / 100.0 / 10.0     # at W*L = 100 um^2
        got = v["zref"] / v["rref"] - 1
        rows.append(Check("B5", "%s reference 10x10 sigma vs lumped %.4f %%" % (dev, 100 * lumped),
                          "%.6f %%" % (100 * got), "+-1e-3 rel (lumped is 4 s.f.)",
                          abs(got / lumped - 1) <= 1e-3))

    # b (MC path): driver sigma/R on one device vs the closed form at the bench geometry
    dev = "RPOLY_HI"
    a = {k: rr[k]["per_type"][dev] / 100.0 for k in ("A_RSH", "A_W", "A_LEND", "SIG_HEAD")}
    want = math.sqrt(sum(x * x for x in a.values()) / (W * L))
    data = mc(["Vm p 0 %g" % V, "X1 p 0 %s L=%gu W=%gu" % (dev, L, W),
               "*@probe r %g/abs(i(Vm))" % V, ".op"], "b5_mc", "mismatch")
    r = values(data, "r")
    got = statistics.stdev(r) / statistics.mean(r)
    rows.append(Check("B5", "%s driver N=200 sigma/R vs closed form %.4f %%" % (dev, 100 * want),
                      "%.4f %%" % (100 * got), "+-10 %", abs(got / want - 1) <= 0.10))

    # g: co-movement of MOS L and poly-resistor W under DL_POLY
    sig = gv["DL_POLY"]["sigma"]
    circ = ["Vd d 0 2.5", "Vg g 0 1.5", "XM d g 0 0 NMOS5V0 W=10u L=1u",
            "Vr p 0 %g" % V, "XR p 0 RPOLY_HI L=%gu W=%gu" % (L, W)]
    pr = {"l": "@m.xm.m0[l]", "id": "abs(@m.xm.m0[id])", "r": r_of("i(Vr)"),
          "w": "@r.xr.r0[w]"}
    b0, b1 = op_runs(circ, pr, [{}, {"ZP_DL_POLY": 1.0}])
    dl, dw = b1["l"] - b0["l"], b1["w"] - b0["w"]
    rows.append(Check("B5", "Z_DL_POLY=+1: MOS dL and poly-R dW vs sigma %.3g m" % sig,
                      "dL %.4g, dW %.4g" % (dl, dw), "both = +sigma +-1e-6 rel",
                      abs(dl / sig - 1) <= 1e-6 and abs(dw / sig - 1) <= 1e-6))
    rows.append(Check("B5", "Z_DL_POLY=+1 co-movement: MOS Id and poly R both fall",
                      "dId/Id %+.4f %%, dR/R %+.4f %%" % (100 * (b1["id"] / b0["id"] - 1),
                                                         100 * (b1["r"] / b0["r"] - 1)),
                      "both < 0", b1["id"] < b0["id"] and b1["r"] < b0["r"]))
    return rows


if __name__ == "__main__":
    sys.exit(main_for(run))
