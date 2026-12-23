#!/usr/bin/env python3
"""B9: process Monte Carlo (brief v3 S10; A14 band retired by D-2026-12-22-9).

  a. NMOS5V0 mirror: process sigma/mu << mismatch sigma/mu (a mirror cancels what both
     devices share; bound: process < 0.3 x mismatch).
  b. single-device Idsat, at the classic bench recorded in models/stat_directions.json:
     the distance of FF (case 1) and SS (case 2) from the process-MC mean, in MC sigma,
     REPORTED per corner. A preset puts EVERY variable at its own 3 sigma, so to first
     order the distance is 3*sum|g_i| / sqrt(sum g_i^2) from the recorded levers: >= 3 by
     construction and up to 3*sqrt(k). Ruling A14's 3 - 4.3 sigma band assumed one lever
     per device and cannot hold for k = 4-6 levers (D-2026-12-22-9 retires it). GATED: the
     mean of the FF and SS distances equals that linear prediction within 15 % -- the
     presets and the process MC move the same levers by the same amounts. Curvature makes
     FF and SS asymmetric (FF farther for Idsat), and cancels to first order in the mean.
  c. --mode both variance = process variance + mismatch variance, on a small single device
     where the two are comparable:
       - exactness: on the very z-matrix the driver drew, sigma equals the linear
         prediction sigma(z @ g) from the sensitivity levers within 2 % -- the driver adds
         the process and mismatch columns correctly;
       - the variance identity at N=200 within 10 % (scrambled Sobol; under plain LHS the
         cross-column correlation reached |0.24| at N=200 and this ratio read 1.25);
       - the identity at N=2000 within 10 %.
  d. --at-case 1: a mismatch MC centred on FF has its mean at the FF operating point
     (bound 0.5 %); a process MC centred on FF is reported (its mean moves by the
     curvature of the response over a ~5 % spread).
"""
from __future__ import annotations

import json
import math
import statistics
import sys
import tempfile
from pathlib import Path

from _accept import ROOT, Check, N, SCHEME, SEED, driver, main_for, op_runs, values

DIRS = ROOT / "models" / "stat_directions.json"
IDSAT = ("NMOS1V8", "PMOS1V8", "NMOS5V0", "NMOS12V", "NDMOS20V")
MEAN_DIST_TOL = 0.15


def bench(group: str, rec: dict) -> list[str]:
    b = rec["bench"]
    v = b["classic"]
    sg = -1.0 if group.startswith("P") else 1.0
    inst = ("XM1 d1 g1 0 0 %s W=%.6gu L=%.6gu" % (group, b["W_um"], b["L_classic_um"])
            if rec["kind"] == "mos" else "XM1 d1 g1 0 %s W=%.6gu" % (group, b["W_um"]))
    return ["Vd1 d1 0 %.6g" % (sg * v["Vds"]), "Vg1 g1 0 %.6g" % (sg * v["Vgs"]), inst]


def run_mc(lines, tag, mode, td, *extra):
    d, _, _ = driver(lines + ["*@probe m abs(i(Vd1))", ".op"], tag, "--mode", mode,
                     "--n", str(N), "--seed", str(SEED), "--scheme", SCHEME, *extra, td=td)
    return values(d, "m")


def run() -> list[Check]:
    rows = []
    td = Path(tempfile.mkdtemp())
    groups = json.loads(DIRS.read_text(encoding="utf-8"))["groups"]

    # a. mirror
    mirror = ["Vdd dd 0 5", "Iref dd in 20u", "X1 in in 0 0 NMOS5V0 W=4u L=1u",
              "X2 out in 0 0 NMOS5V0 W=4u L=1u", "Vo out 0 2.5", "*@probe iout abs(i(Vo))",
              ".op"]
    q = {}
    for mode in ("process", "mismatch"):
        d, _, _ = driver(mirror, "b9_mir_" + mode, "--mode", mode, "--n", str(N), "--seed",
                         str(SEED), "--scheme", SCHEME, td=td)
        v = values(d, "iout")
        q[mode] = statistics.stdev(v) / statistics.mean(v)
    rows.append(Check("B9", "NMOS5V0 mirror sigma/mu: process %.3f %% vs mismatch %.3f %%"
                      % (100 * q["process"], 100 * q["mismatch"]),
                      "ratio %.3f" % (q["process"] / q["mismatch"]), "< 0.3",
                      q["process"] / q["mismatch"] < 0.3))

    # b. FF / SS distance
    for g in IDSAT:
        rec = groups[g]
        lines = bench(g, rec)
        v = run_mc(lines, "b9_%s" % g, "process", td)
        mu, s = statistics.mean(v), statistics.stdev(v)
        ff, ss = (r["m"] for r in op_runs(lines, {"m": "abs(i(Vd1))"},
                                          [{"case": 1}, {"case": 2}]))
        gs = list(rec["g_classic"].values())
        pred = 3 * sum(abs(x) for x in gs) / math.sqrt(sum(x * x for x in gs))
        dists = []
        for name, val in (("FF", ff), ("SS", ss)):
            dist = abs(val - mu) / s
            dists.append(dist)
            rows.append(Check("B9", "%s Idsat %s at %.2f sigma (MC sigma/mu %.2f %%, %s %+.2f %%)"
                              % (g, name, dist, 100 * s / mu, name, 100 * (val / mu - 1)),
                              "%.2f" % dist, "reported", None))
        e = statistics.mean(dists) / pred - 1
        rows.append(Check("B9", "%s Idsat mean FF/SS distance %.2f vs linear prediction %.2f "
                          "(%d levers)" % (g, statistics.mean(dists), pred, len(gs)),
                          "%+.1f %%" % (100 * e), "+-%g %%" % (100 * MEAN_DIST_TOL),
                          abs(e) <= MEAN_DIST_TOL))

    # c. both = process + mismatch
    small = ["Vd1 d1 0 2.5", "Vg1 g1 0 1.5", "XM1 d1 g1 0 0 NMOS5V0 W=1u L=0.5u"]
    probe = small + ["*@probe m abs(i(Vd1))", ".op"]
    sens, _, _ = driver(probe, "b9_sens", "--mode", "sensitivity", "--sens-of", "both", td=td)
    g = [c["sigma"] for c in sens["measures"]["m"]["contributions"]]
    both, _, _ = driver(probe, "b9_both200", "--mode", "both", "--n", str(N), "--seed",
                        str(SEED), "--scheme", SCHEME, td=td)
    assert [c["param"] for c in both["columns"]] == [c["param"] for c in sens["columns"]]
    lin = [sum(gj * zj for gj, zj in zip(g, row)) for row in both["z"]]
    meas = statistics.stdev(values(both, "m"))
    e = meas / statistics.stdev(lin) - 1
    rows.append(Check("B9", "--mode both N=200: sigma vs linear prediction on the same z "
                      "(%.4g uA)" % (1e6 * statistics.stdev(lin)), "%+.2f %%" % (100 * e),
                      "+-2 %", abs(e) <= 0.02))
    for n in (N, 2000):
        var = {m: statistics.variance(run_mc(small, "b9_small_%s_%d" % (m, n), m, td,
                                             *(("--n", str(n)) if n != N else ())))
               for m in ("process", "mismatch", "both")}
        r = var["both"] / (var["process"] + var["mismatch"])
        rows.append(Check("B9", "N=%d %s: Idsat variance both / (process + mismatch); "
                          "sigma %.3g / %.3g / %.3g uA" % ((n, SCHEME) + tuple(
                              1e6 * math.sqrt(var[m]) for m in ("process", "mismatch", "both"))),
                          "%.4f" % r, "1 +-10 %", abs(r - 1) <= 0.10))

    # d. --at-case 1
    ffop = op_runs(small, {"m": "abs(i(Vd1))"}, [{"case": 1}])[0]["m"]
    for mode, gate in (("mismatch", 0.005), ("process", None)):
        v = run_mc(small, "b9_atff_" + mode, mode, td, "--at-case", "1")
        dev = statistics.mean(v) / ffop - 1
        rows.append(Check("B9", "--mode %s --at-case 1: mean vs FF op point (%.4g uA)"
                          % (mode, 1e6 * ffop), "%+.4f %%" % (100 * dev),
                          "+-0.5 %" if gate else "reported",
                          abs(dev) <= gate if gate else None))
    return rows


if __name__ == "__main__":
    sys.exit(main_for(run))
