#!/usr/bin/env python3
"""B2: M=4 on a mirror halves sigma(delvto) (brief v3 S10).

    sigma(delvto, M=4) = sigma(delvto, M=1) / 2  +- 15 %

on an NMOS5V0 mirror, one LV PMOS (PMOS3V3), one 1.8 V device (NMOS1V8) and NMOS12V.

Two independent paths, because they can fail independently:

  driver   tools/mc_driver.py --mode mismatch, N=200, seed 0, Sobol. The same seed draws the
           same z for the same instance names, so the ratio isolates the wrapper's area norm
           (AUM2 = W*L*M) and should be 0.5 to rounding. Also reported: the mirror's output
           sigma(Iout)/Iout, which carries all four knobs (VT, BETA, W, L) through the circuit.
  native   MM_ON=1, 200 M=1 and 200 M=4 instances in ONE deck under `.option seed=1`. Each
           instance draws its own AGAUSS, so this ratio is statistical: with N=200 per side
           its 1-sigma sampling error is ~7 %, and +-15 % is about 2 sigma.
"""
from __future__ import annotations

import re
import statistics
import sys

from _accept import Check, LIB, main_for, mc, ngspice, sd, values

DEVICES = {   # device: (W um, L um, |Vds| V, Iref per M A, polarity)
    "NMOS5V0": (4.0, 1.0, 2.5, 20e-6, +1),
    "PMOS3V3": (4.0, 1.0, 1.65, 10e-6, -1),
    "NMOS1V8": (4.0, 0.5, 0.9, 20e-6, +1),
    "NMOS12V": (4.0, 1.0, 6.0, 20e-6, +1),
}
POP = 200
TOL = 0.15


def mirror(dev: str, m: int) -> list[str]:
    w, l, vds, iref, pol = DEVICES[dev]
    g = "W=%gu L=%gu M=%d" % (w, l, m)
    if pol > 0:
        return ["Vdd dd 0 %g" % (2 * vds), "Iref dd in %g" % (iref * m),
                "X1 in in 0 0 %s %s" % (dev, g), "X2 out in 0 0 %s %s" % (dev, g),
                "Vo out 0 %g" % vds,
                "*@probe iout abs(i(Vo))", "*@probe dv1 @m.x1.m0[delvto]", ".op"]
    return ["Vdd dd 0 %g" % (2 * vds), "Iref in 0 %g" % (iref * m),
            "X1 in in dd dd %s %s" % (dev, g), "X2 out in dd dd %s %s" % (dev, g),
            "Vo out 0 %g" % vds,
            "*@probe iout abs(i(Vo))", "*@probe dv1 @m.x1.m0[delvto]", ".op"]


def native_sigmas(dev: str) -> tuple[float, float]:
    w, l, _, _, _ = DEVICES[dev]
    lines = ["* B2 native population", ".include \"%s\"" % LIB.as_posix(), ".param MM_ON=1",
             ".option seed=1", "Vd d 0 0.1", "Vg g 0 0"]
    for i in range(POP):
        lines.append("Xa%d d g 0 0 %s W=%gu L=%gu M=1" % (i, dev, w, l))
        lines.append("Xb%d d g 0 0 %s W=%gu L=%gu M=4" % (i, dev, w, l))
    lines += [".control", "option numdgt=12", "op"]
    for i in range(POP):
        lines.append("print @m.xa%d.m0[delvto] @m.xb%d.m0[delvto]" % (i, i))
    lines += [".endc", ".end", ""]
    out = ngspice("\n".join(lines))
    a = [float(x) for x in re.findall(r"@m\.xa\d+\.m0\[delvto\]\s*=\s*(\S+)", out)]
    b = [float(x) for x in re.findall(r"@m\.xb\d+\.m0\[delvto\]\s*=\s*(\S+)", out)]
    if len(a) != POP or len(b) != POP:
        raise SystemExit("B2: native readback %d/%d of %d\n%s" % (len(a), len(b), POP,
                                                                  out[-1500:]))
    if len(set(a)) < POP or len(set(b)) < POP:
        raise SystemExit("B2: native draws repeat -- instances are not independent")
    return statistics.stdev(a), statistics.stdev(b)


def run() -> list[Check]:
    rows = []
    for dev in DEVICES:
        d1 = mc(mirror(dev, 1), "b2_%s_m1" % dev, "mismatch")
        d4 = mc(mirror(dev, 4), "b2_%s_m4" % dev, "mismatch")
        s1, s4 = sd(values(d1, "dv1")), sd(values(d4, "dv1"))
        r = s4 / s1
        rows.append(Check("B2", "%s driver sigma(delvto) M=4/M=1 (%.3f -> %.3f mV)"
                          % (dev, 1e3 * s1, 1e3 * s4),
                          "%.4f" % r, "0.5 +-15 %", abs(r - 0.5) <= TOL * 0.5))
        i1, i4 = values(d1, "iout"), values(d4, "iout")
        q1 = sd(i1) / statistics.mean(i1)
        q4 = sd(i4) / statistics.mean(i4)
        rows.append(Check("B2", "%s mirror sigma(Iout)/Iout M=4/M=1 (%.3f -> %.3f %%)"
                          % (dev, 100 * q1, 100 * q4),
                          "%.4f" % (q4 / q1), "0.5 +-15 %", abs(q4 / q1 - 0.5) <= TOL * 0.5))
        n1, n4 = native_sigmas(dev)
        rows.append(Check("B2", "%s native AGAUSS sigma(delvto) M=4/M=1 (%.3f -> %.3f mV)"
                          % (dev, 1e3 * n1, 1e3 * n4),
                          "%.4f" % (n4 / n1), "0.5 +-15 %", abs(n4 / n1 - 0.5) <= TOL * 0.5))
    return rows


if __name__ == "__main__":
    sys.exit(main_for(run))
