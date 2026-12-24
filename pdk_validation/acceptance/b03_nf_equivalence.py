#!/usr/bin/env python3
"""B3: NF fingering (brief v3 S10, ruling A2).

  a. NF=k equals k explicitly instantiated W/k devices EXACTLY (DC drain current and gate
     capacitance; diffusion caps differ by design -- shared stripes, ruling Q1).
  b. Id delta vs NF=1 reported against the analytic -2(NF-1)*wint/(W-2*wint): each finger
     loses 2*wint of width, so NF fingers lose NF times what one wide device loses. Reported,
     not gated -- narrow-width Vth (K3 = 2, W0 = 0.25 um, literature-grounded +-100 %,
     docs/bsim3-defaults-audit.md S4) adds to it.
  c. sigma(delvto) invariant with NF (exact: the area norm is W*L*M, NF does not enter).
  d. total drain+source junction capacitance decreases monotonically with NF.
  e. gate resistance proportional to 1/NF^2 (exact: RSH*(W/NF)/(3*L*NF)).
"""
from __future__ import annotations

import re
import sys

from _accept import INC, Check, main_for, op_runs, stat_model

DEVICES = {"NMOS5V0": (+1, 2.5, 1.5), "PMOS3V3": (-1, 1.65, 1.2)}
W, L = 8.0, 1.0
NFS = (1, 2, 4, 8)
EXACT = 1e-9


def card_param(dev: str, name: str) -> float:
    text = INC.read_text(encoding="utf-8")
    m = re.search(r"^\.model\s+%s_INT\b(.*?)(?=^\.model|\Z)" % dev, text, re.M | re.S | re.I)
    v = re.search(r"^\+\s*%s\s*=\s*([-+0-9.eE]+)\s*$" % name, m.group(1), re.M | re.I)
    return float(v.group(1))


def bench(dev: str, inst: list[str]) -> list[str]:
    pol, vds, vgs = DEVICES[dev]
    return ["Vd d 0 %g" % (pol * vds), "Vg g 0 %g" % (pol * vgs), *inst]


def run() -> list[Check]:
    rows = []
    a_vt = {k: v["A_VT"]["value"] for k, v in stat_model()["local_mismatch"].items()
            if not k.startswith("_") and isinstance(v, dict) and "A_VT" in v}
    for dev in DEVICES:
        # a. NF=4 vs four explicit W/4 devices
        k = 4
        one = op_runs(bench(dev, ["X1 d g 0 0 %s W=%gu L=%gu NF=%d" % (dev, W, L, k)]),
                      {"id": "abs(@m.x1.m0[id])", "cgg": "@m.x1.m0[cgg]"}, [{}])[0]
        many = op_runs(bench(dev, ["X%d d g 0 0 %s W=%gu L=%gu NF=1" % (i, dev, W / k, L)
                                   for i in range(k)]),
                       {"id": "+".join("abs(@m.x%d.m0[id])" % i for i in range(k)),
                        "cgg": "+".join("@m.x%d.m0[cgg]" % i for i in range(k))}, [{}])[0]
        for q in ("id", "cgg"):
            rel = abs(one[q] / many[q] - 1)
            rows.append(Check("B3", "%s NF=4 vs 4 x W/4 explicit: %s" % (dev, q),
                              "%.2e rel" % rel, "<= %g" % EXACT, rel <= EXACT))

        # b-e. NF sweep at fixed total W
        circ = bench(dev, ["X%d d g 0 0 %s W=%gu L=%gu NF=%d Z_VT=1" % (n, dev, W, L, n)
                           for n in NFS])
        probes = {}
        for n in NFS:
            probes["id%d" % n] = "abs(@m.x%d.m0[id])" % n
            probes["dv%d" % n] = "@m.x%d.m0[delvto]" % n
            probes["cj%d" % n] = "@m.x%d.m0[capbd]+@m.x%d.m0[capbs]" % (n, n)
            probes["rg%d" % n] = "@r.x%d.rgate[resistance]" % n
            probes["vth%d" % n] = "abs(@m.x%d.m0[vth])" % n
        v = op_runs(circ, probes, [{}])[0]
        wint = card_param(dev, "wint")
        for n in NFS[1:]:
            meas = v["id%d" % n] / v["id1"] - 1
            pred = -2 * (n - 1) * wint * 1e6 / (W - 2 * wint * 1e6)
            rows.append(Check("B3", "%s Id(NF=%d)/Id(NF=1)-1 vs -2(NF-1)wint/(W-2wint), "
                              "wint=%.3g um" % (dev, n, wint * 1e6),
                              "%.4f %% (pred %.4f %%)" % (100 * meas, 100 * pred),
                              "reported", None))
        rows.append(Check("B3", "%s Vth magnitude rise NF=2/4/8 vs NF=1 (narrow-width roll-up, "
                          "K3 = 2, W0 = 0.25 um)" % dev,
                          " / ".join("%+.2f" % (1e3 * (v["vth%d" % n] - v["vth1"]))
                                     for n in NFS[1:]) + " mV", "reported", None))
        want = a_vt[dev] * 1e-3 / (W * L) ** 0.5
        worst = max(abs(v["dv%d" % n] - want) for n in NFS)
        rows.append(Check("B3", "%s delvto at Z_VT=1, NF=1..8 vs A_VT/sqrt(WL) = %.4f mV"
                          % (dev, 1e3 * want), "worst %.2e V" % worst, "<= 1e-12 V",
                          worst <= 1e-12))
        cj = [v["cj%d" % n] for n in NFS]
        mono = all(b < a for a, b in zip(cj, cj[1:]))
        rows.append(Check("B3", "%s Cjunction(d+s) NF=1,2,4,8 strictly decreasing" % dev,
                          " / ".join("%.3f" % (1e15 * c) for c in cj) + " fF",
                          "monotonic", mono))
        worst = max(abs(v["rg%d" % n] * n * n / v["rg1"] - 1) for n in NFS)
        rows.append(Check("B3", "%s Rgate*NF^2 constant (Rg NF=1 %.2f ohm)" % (dev, v["rg1"]),
                          "worst %.2e rel" % worst, "<= %g" % EXACT, worst <= EXACT))
    return rows


if __name__ == "__main__":
    sys.exit(main_for(run))
