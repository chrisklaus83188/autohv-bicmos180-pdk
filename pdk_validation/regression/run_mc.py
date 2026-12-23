#!/usr/bin/env python3
"""
Phase E: Monte Carlo validation of mismatch / process flow.

Goals (per handoff P1 "Monte Carlo validation"):

  1. Verify AGAUSS re-randomizes across MC iterations (not just within
     one solve).
  2. Verify the measured sigma matches the intended sigma on a known
     mismatch-sensitive testbench within reasonable statistical noise.
  3. Document the exact ngspice invocation needed for repeatable MC.

Scope here is the "validate the flow" first cut: one device family
(BSIM3 NMOS5V0), one bias point, one statistical axis (--axis mm or
proc; the proc axis runs through tools/mc_driver.py). Cross-family / W*L
scaling sweeps are follow-on work.

ngspice incantation (verified on 45.2):

  Each ngspice_con -b invocation re-randomizes the .param AGAUSS draws
  using a time-seeded RNG, so subprocess-per-iteration with no special
  flags is sufficient for MC. Within a single invocation, two
  subckt instances get independent draws (subckt-local .param is
  re-evaluated per X line during expansion). CLI -D rndseed=N does NOT
  affect .param AGAUSS, because .param is parsed before the .control
  block where 'set rndseed' would take effect.

AGAUSS convention in ngspice 45.2 (HSPICE-style, empirically verified):

  AGAUSS(mean, X, N) has true sigma = X / N: X is the deviation at N
  sigmas. Since Phase 3b every wrapper writes 1-sigma coefficients with
  N = 1, so X IS the 1-sigma value. N is read from the .lib, never assumed
  (this check hard-coded N = 3 after the convention changed and reported a
  66 % deviation against a correct model until 2026-12-21).

Testbench: two identical NMOS5V0 in saturation (Vds=3 V, Vgs=2 V),
W=10u, L=1u. Per iteration we capture i(Vd1), i(Vd2) and gm and form
log(I1/I2).

What the expected sigma is, and why it is not circular: each mismatch term
has a deterministic knob (Z_VT, Z_BETA, Z_W, Z_L) that applies exactly
z x the same coefficient the AGAUSS draw uses. Measuring d lnI per unit z
for each knob on the bench gives the per-device 1-sigma contribution of
that term with no assumed sensitivity and no assumed sigma convention:

  expected sigma(log I1/I2) = sqrt(2) x RSS over terms of |d lnI / d z|

The MC sigma then tests the RANDOM path against the DETERMINISTIC one. A
wrong AGAUSS scale argument, a draw shared between instances, or a term
missing from the draw each shows up as a mismatch. The coefficients
themselves are checked against stat_model.json by the liveness gate.

Usage:
  python run_mc.py                 # MM_ON=1, N=200, ~15 s wall
  python run_mc.py -n 500          # tighter statistics
  python run_mc.py --axis proc     # process MC through tools/mc_driver.py (ZP_*)
"""
from __future__ import annotations

import argparse
import math
import os
import re
import shutil
import statistics
import subprocess
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO_ROOT = HERE.parents[1]
LIB_PATH = REPO_ROOT / "autohv_bicmos180_case.lib"

DECK_TEMPLATE = """\
* MC iteration: NMOS5V0 mismatch testbench (axis={axis})
.include "{lib}"
.param case=0
.param MM_ON={mm}

Vd1 d1 0 3
Vg1 g1 0 2
Vd2 d2 0 3
Vg2 g2 0 2

XM1 d1 g1 0 0 NMOS5V0 W=10u L=1u M=1
XM2 d2 g2 0 0 NMOS5V0 W=10u L=1u M=1

.control
option numdgt=12
op
let i1 = -i(Vd1)
let i2 = -i(Vd2)
let gm1 = @m.xm1.m0[gm]
let gm2 = @m.xm2.m0[gm]
let vth1 = @m.xm1.m0[vth]
let vth2 = @m.xm2.m0[vth]
let w1 = @m.xm1.m0[w]
let w2 = @m.xm2.m0[w]
let l1 = @m.xm1.m0[l]
let l2 = @m.xm2.m0[l]
echo MC_BEGIN
print i1 i2 gm1 gm2 vth1 vth2 w1 w2 l1 l2
echo MC_END
quit
.endc
.end
"""

# The NMOS5V0 mismatch coefficients are READ FROM THE .lib at run time. They are
# not constants here: commit dc7de19 widened A_VT from 0.0135 to 0.033 V.um and
# this check kept the old value, so it reported a 179 % deviation against a
# correct model until 2026-09-16.
# AGAUSS(mean, X, N) uses the HSPICE convention: true sigma = X / N. N is read
# from the wrapper alongside X (it was hard-coded to 3 here, and went stale when
# Phase 3b moved the wrappers to 1-sigma coefficients with N = 1).
W_UM, L_UM = 10.0, 1.0        # testbench geometry
WL_UM2 = W_UM * L_UM          # W * L in um^2 for the testbench
VGS = 2.0
VDS = 3.0

SENS_TEMPLATE = """\
* sensitivity probe: one NMOS5V0, one deterministic Z_* knob (MM_ON=0)
.include "{lib}"
.param case=0
.param MM_ON=0

Vd1 d1 0 {vds}
Vg1 g1 0 {vgs}

XM1 d1 g1 0 0 NMOS5V0 W={w}u L={l}u M=1 {knob}={z}

.control
option numdgt=12
op
let i1 = -i(Vd1)
let gm1 = @m.xm1.m0[gm]
let vth1 = @m.xm1.m0[vth]
let w1 = @m.xm1.m0[w]
let l1 = @m.xm1.m0[l]
echo MC_BEGIN
print i1 gm1 vth1 w1 l1
echo MC_END
quit
.endc
.end
"""


# term -> (wrapper .param carrying the draw, deterministic knob)
TERMS = {"vth": ("DVTH_MM", "Z_VT"), "beta": ("DBETA_MM", "Z_BETA"),
         "w": ("DWREL_MM", "Z_W"), "l": ("DLREL_MM", "Z_L")}


def read_nmos50_coefficients(lib: Path) -> dict[str, tuple[float, float]]:
    """{term: (X, N)} from the NMOS5V0 wrapper: AGAUSS(0, X/sqrt(AUM2), N)."""
    text = lib.read_text(encoding="utf-8")
    m = re.search(r"^\.subckt\s+NMOS5V0\b(.*?)^\.ends", text, re.S | re.M | re.I)
    if not m:
        raise RuntimeError(f"NMOS5V0 wrapper not found in {lib}")
    body, out = m.group(1), {}
    for key, (param, knob) in TERMS.items():
        mm = re.search(
            r"\.param\s+%s\s*=\s*\{[^}]*AGAUSS\(\s*0\s*,\s*([-\d.eE+]+)\s*/\s*sqrt"
            r"\([^)]*\)\s*,\s*([\d.eE+]+)\s*\)" % param,
            body, re.IGNORECASE)
        if not mm:
            raise RuntimeError(f"could not read {param} from the NMOS5V0 wrapper")
        if not re.search(r"\b%s\s*\*" % knob, body):
            raise RuntimeError(f"{param} in the NMOS5V0 wrapper has no {knob} knob")
        out[key] = (float(mm.group(1)), float(mm.group(2)))
    return out


def find_ngspice() -> str | None:
    cand = os.environ.get("NGSPICE_BIN")
    if cand and Path(cand).exists():
        return cand
    # On Windows the preferred batch binary is ngspice_con(.exe) (the
    # plain ngspice.exe opens a GUI/console window and doesn't stream
    # stdout). On Linux/macOS the binary is just `ngspice` and runs in
    # batch mode under -b.
    for name in ("ngspice_con", "ngspice_con.exe", "ngspice"):
        p = shutil.which(name)
        if p:
            return p
    for p in (
        r"C:\Spice64\bin\ngspice_con.exe",
        r"C:\Program Files\ngspice\bin\ngspice_con.exe",
    ):
        if Path(p).exists():
            return p
    return None


MC_FIELDS = ("i1", "i2", "gm1", "gm2", "vth1", "vth2", "w1", "w2", "l1", "l2")
FIELD_RE = re.compile(r"^(\w+)\s*=\s*(-?[\d.]+(?:e[+-]?\d+)?)\s*$", re.I | re.M)


def run_one(ngspice: str, deck: str) -> dict[str, float]:
    """One MC iteration: the MC_FIELDS read off both inner devices."""
    with tempfile.NamedTemporaryFile(
        mode="w", suffix=".cir", delete=False, encoding="utf-8"
    ) as f:
        f.write(deck)
        deck_path = f.name
    try:
        res = subprocess.run(
            [ngspice, "-b", deck_path],
            capture_output=True,
            text=True,
            timeout=30,
        )
        out = (res.stdout or "") + (res.stderr or "")
    finally:
        try:
            os.unlink(deck_path)
        except OSError:
            pass

    if "no such function" in out:
        raise RuntimeError(f"ngspice errored: {out[-300:]!r}")
    if "MC_BEGIN" not in out or "MC_END" not in out:
        raise RuntimeError(f"missing MC markers: {out[-400:]!r}")
    block = out[out.index("MC_BEGIN"):out.index("MC_END")]
    found = {m.group(1).lower(): float(m.group(2)) for m in FIELD_RE.finditer(block)}
    missing = [k for k in MC_FIELDS if k not in found]
    if missing:
        raise RuntimeError(f"could not parse {missing}: {block!r}")
    return {k: found[k] for k in MC_FIELDS}


def run_probe(ngspice: str, deck: str) -> dict[str, float]:
    """One op point of the single-device bench: Id, gm and the inner device's
    vth, w and l."""
    with tempfile.NamedTemporaryFile(
        mode="w", suffix=".cir", delete=False, encoding="utf-8"
    ) as f:
        f.write(deck)
        deck_path = f.name
    try:
        res = subprocess.run([ngspice, "-b", deck_path], capture_output=True,
                             text=True, timeout=30)
        out = (res.stdout or "") + (res.stderr or "")
    finally:
        try:
            os.unlink(deck_path)
        except OSError:
            pass
    if "MC_BEGIN" not in out or "MC_END" not in out:
        raise RuntimeError(f"sensitivity probe failed: {out[-400:]!r}")
    block = out[out.index("MC_BEGIN"):out.index("MC_END")]
    found = {m.group(1).lower(): float(m.group(2)) for m in FIELD_RE.finditer(block)}
    keys = ("i1", "gm1", "vth1", "w1", "l1")
    if any(k not in found for k in keys):
        raise RuntimeError(f"sensitivity probe did not return {keys}: {block!r}")
    return {k: found[k] for k in keys}


def measure_sensitivities(ngspice: str, lib_uri: str) -> dict[str, float]:
    """Each knob's 1-sigma effect, measured on the bench at z = +-1.

    A knob applies exactly z x the coefficient the AGAUSS draw uses, so its
    measured effect IS that term's intended per-device 1-sigma, with no
    sensitivity, coefficient or sigma convention assumed:
      * "<term>"     d lnI / d z, the term's contribution to sigma(ln Id);
      * "d_vth"      the vth shift per unit Z_VT, read off the inner device;
      * "d_w", "d_l" the relative W, L shift per unit Z_W, Z_L.
    The random path is then checked against these, so a wrong AGAUSS scale
    argument or a term missing from the draw cannot hide behind a coefficient
    read from the same library. On this card the current sensitivities differ
    from textbook first-order values (mobility degradation carries Vth apart
    from Vgs; BSIM3 k3 and dvt0 are active), which is model behaviour that an
    assumed gm/Id would misattribute. Nine op points.
    """
    def probe(knob: str, z: float) -> dict[str, float]:
        return run_probe(ngspice, SENS_TEMPLATE.format(
            lib=lib_uri, w=f"{W_UM:.10g}", l=f"{L_UM:.10g}", knob=knob,
            z=f"{z:.17g}", vgs=VGS, vds=VDS))

    r0 = probe("Z_VT", 0.0)
    out = {"Id": r0["i1"], "gm_over_id": r0["gm1"] / r0["i1"]}
    resp = {}
    for key, (_, knob) in TERMS.items():
        resp[key] = (probe(knob, +1.0), probe(knob, -1.0))
        out[key] = (math.log(resp[key][0]["i1"]) - math.log(resp[key][1]["i1"])) / 2.0
    out["d_vth"] = (resp["vth"][0]["vth1"] - resp["vth"][1]["vth1"]) / 2.0
    out["d_w"] = (resp["w"][0]["w1"] - resp["w"][1]["w1"]) / 2.0 / r0["w1"]
    out["d_l"] = (resp["l"][0]["l1"] - resp["l"][1]["l1"]) / 2.0 / r0["l1"]
    return out

PROC_DECK = """\
* run_mc proc axis: two identical NMOS5V0 under process variation only
.include "{lib}"
Vd1 d1 0 {vds}
Vg1 g1 0 {vgs}
Vd2 d2 0 {vds}
Vg2 g2 0 {vgs}
XM1 d1 g1 0 0 NMOS5V0 W={w}u L={l}u M=1
XM2 d2 g2 0 0 NMOS5V0 W={w}u L={l}u M=1
*@probe i1 -i(Vd1)
*@probe i2 -i(Vd2)
*@probe vth1 @m.xm1.m0[vth]
*@probe vth2 @m.xm2.m0[vth]
*@probe w1 @m.xm1.m0[w]
*@probe w2 @m.xm2.m0[w]
*@probe l1 @m.xm1.m0[l]
*@probe l2 @m.xm2.m0[l]
.end
"""


def proc_axis(lib: Path, n: int) -> int:
    """Process MC through tools/mc_driver.py. Two identical devices on one die must be
    IDENTICAL in every sample -- an exact test, not a statistical one -- while each
    device's own current must actually move.

    Native PROC_ON=1 used to run here. It drew every process variable once per USE
    (ngspice re-evaluates a top-level AGAUSS .param at each reference), so these two
    devices differed by 0.52 %; see docs/DECISIONS.md D-2026-12-21-2.
    """
    import json
    work = Path(tempfile.mkdtemp(prefix="runmc_proc_"))
    try:
        deck = work / "proc.cir"
        deck.write_text(PROC_DECK.format(lib=str(lib).replace("\\", "/"), vds=VDS, vgs=VGS,
                                         w=W_UM, l=L_UM), encoding="utf-8")
        out = work / "proc.json"
        env = dict(os.environ, AUTOHV_PDK_LIB=str(lib))
        r = subprocess.run([sys.executable, str(REPO_ROOT / "tools" / "mc_driver.py"),
                            "--deck", str(deck), "--mode", "process", "--n", str(n),
                            "--seed", "0", "--scheme", "sobol", "--out", str(out)],
                           env=env, capture_output=True, text=True)
        print(r.stdout, end="")
        if r.returncode != 0:
            print(r.stderr, end="")
            print("FAIL: mc_driver exited %d" % r.returncode)
            return 1
        res = json.loads(out.read_text(encoding="utf-8"))
    finally:
        shutil.rmtree(work, ignore_errors=True)
    v = {k: m["values"] for k, m in res["measures"].items()}
    cols = [c["variable"] for c in res["columns"]]
    print("process variables drawn: %s" % ", ".join(cols))
    failed = []
    for a, b in (("i1", "i2"), ("vth1", "vth2"), ("w1", "w2"), ("l1", "l2")):
        worst = max(abs(x - y) / abs(x) for x, y in zip(v[a], v[b]))
        flag = "OK" if worst <= 1e-9 else "FAIL"
        if worst > 1e-9:
            failed.append(a)
        print("  %-5s vs %-5s  max relative difference %.3g  %s" % (a, b, worst, flag))
    rel = res["measures"]["i1"]["sigma_over_mu"]
    print("  per-device sigma(I)/I = %.3f %%" % (100 * rel))
    if rel < 1e-4:
        failed.append("sigma(I1)")
        print("  FAIL: per-device current does not move -- the process inputs are dead")
    if failed:
        print("FAIL: %s" % ", ".join(failed))
        return 1
    print()
    print("ALL PASS")
    return 0


def parse_args(argv: list[str]) -> argparse.Namespace:
    p = argparse.ArgumentParser(
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    p.add_argument(
        "-n", "--iterations", type=int, default=200,
        help="number of MC iterations (default 200)",
    )
    p.add_argument(
        "--axis", choices=("mm", "proc"), default="mm",
        help="statistical axis: 'mm' = MM_ON=1 (native per-instance mismatch), "
             "'proc' = process MC through tools/mc_driver.py",
    )
    p.add_argument(
        "--lib", type=Path, default=LIB_PATH,
        help="library to test (default: the repo's). Used for negative controls.",
    )
    p.add_argument(
        "--tol", type=float, default=None,
        help=(
            "max relative deviation of each measured sigma from its intended "
            "sigma. Default: 4 standard errors of a sample sigma, 4/sqrt(2(N-1)) "
            "(20 %% at N = 200), so a correct model fails about once in 16,000 "
            "runs per comparison while a missing term or a wrong AGAUSS scale "
            "does not pass."
        ),
    )
    return p.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(sys.argv[1:] if argv is None else argv)

    ngspice = find_ngspice()
    if ngspice is None:
        print("ERROR: ngspice_con not found", file=sys.stderr)
        return 2
    lib = args.lib.resolve()
    if not lib.exists():
        print(f"ERROR: lib not found at {lib}", file=sys.stderr)
        return 2

    # ngspice resolves the .lib's relative `.include "..._models.inc"` against the
    # CURRENT DIRECTORY, not the .lib's folder. Run from the library's folder, or a
    # --lib negative control silently loads the repo's .inc instead of its own.
    os.chdir(args.lib.resolve().parent)
    lib_uri = str(lib).replace("\\", "/")
    if args.axis == "proc":
        return proc_axis(lib, args.iterations)
    deck = DECK_TEMPLATE.format(lib=lib_uri, mm=1, axis="mm")
    axis_label = "MM_ON=1"

    print(f"ngspice    : {ngspice}")
    print(f"lib        : {lib}")
    print(f"testbench  : NMOS5V0, W=10u L=1u, Vds=3 V, Vgs=2 V")
    print(f"axis       : {axis_label}")
    print(f"iterations : {args.iterations}")
    print()

    # --- Re-randomization probe: two back-to-back runs at the SAME axis
    # settings. Two identical ngspice invocations should differ if the
    # default RNG re-seeds between processes; if they match exactly
    # there's a problem (e.g. AGAUSS is being constant-folded or the
    # default seed is fixed).
    ra, rb = run_one(ngspice, deck), run_one(ngspice, deck)
    a1, a2, b1, b2 = ra["i1"], ra["i2"], rb["i1"], rb["i2"]
    same_in_run = (a1 == a2) and (b1 == b2)
    same_between_runs = (a1 == b1) and (a2 == b2)
    print(f"probe iter 0 : I1={a1*1e6:.3f} uA  I2={a2*1e6:.3f} uA  delta={(a1-a2)*1e6:+.3f} uA")
    print(f"probe iter 1 : I1={b1*1e6:.3f} uA  I2={b2*1e6:.3f} uA  delta={(b1-b2)*1e6:+.3f} uA")
    if same_in_run:
        print("  ERR: M1 and M2 got identical draws in a single run -- per-instance mismatch broken")
        return 1
    if same_between_runs:
        print("  ERR: two back-to-back runs gave IDENTICAL draws -- AGAUSS not re-randomizing")
        return 1
    else:
        print("  OK: AGAUSS draws differ across runs (re-randomization confirmed)")
    print()

    # --- Full MC sweep
    samples: list[dict[str, float]] = []
    started = time.monotonic()
    progress_every = max(1, args.iterations // 10)
    for i in range(args.iterations):
        samples.append(run_one(ngspice, deck))
        if (i + 1) % progress_every == 0:
            elapsed = time.monotonic() - started
            print(f"  ... {i+1}/{args.iterations} done in {elapsed:.0f}s", flush=True)
    elapsed = time.monotonic() - started

    I1 = [s["i1"] for s in samples]
    I2 = [s["i2"] for s in samples]
    GM1 = [s["gm1"] for s in samples]
    GM2 = [s["gm2"] for s in samples]
    log_ratios = [math.log(s["i1"] / s["i2"]) for s in samples]

    mean_I1 = statistics.mean(I1)
    mean_I2 = statistics.mean(I2)
    mean_gm1 = statistics.mean(GM1)
    mean_gm2 = statistics.mean(GM2)
    sigma_lr = statistics.stdev(log_ratios)
    mean_lr = statistics.mean(log_ratios)

    # Per-instance ID spread (axis-independent: process moves both
    # together, mismatch moves them apart). We report it for context.
    sigma_I1_rel = statistics.stdev(I1) / mean_I1
    sigma_I2_rel = statistics.stdev(I2) / mean_I2

    # --- Intended sigma for the MM axis: per-term 1-sigma responses measured
    # with the deterministic knobs (see measure_sensitivities and the module
    # docstring), so neither a sensitivity nor a sigma convention is assumed.
    coef = read_nmos50_coefficients(lib)
    sig = {k: x / n / math.sqrt(WL_UM2) for k, (x, n) in coef.items()}
    sens = measure_sensitivities(ngspice, lib_uri)
    parts = {k: sens[k] for k in TERMS}
    expected_dev = math.sqrt(sum(v * v for v in parts.values()))
    expected_sigma_lr_mm = math.sqrt(2) * expected_dev
    gm_over_id_emp = ((mean_gm1 / mean_I1) + (mean_gm2 / mean_I2)) / 2

    print()
    print(f"Wall: {elapsed:.1f}s for {args.iterations} iterations  "
          f"({elapsed/args.iterations*1000:.0f} ms each)")
    print()
    print("Per-device drain current:")
    print(f"  I1  mean = {mean_I1*1e6:8.3f} uA   sigma/mean = {sigma_I1_rel*100:6.3f} %")
    print(f"  I2  mean = {mean_I2*1e6:8.3f} uA   sigma/mean = {sigma_I2_rel*100:6.3f} %")
    print()
    print("Pair log-ratio  log(I1/I2):")
    print(f"  mean  = {mean_lr*100:+7.4f} %  (should be near 0; nonzero indicates RNG bias)")
    print(f"  sigma = {sigma_lr*100:7.4f} %")
    print()

    print("Intended sigma for MM axis (1-sigma coefficients read from the .lib):")
    print("  term   AGAUSS X     N   1-sigma at W*L=%g um^2   knob response d lnI/dz" % WL_UM2)
    units = {"vth": ("V.um", 1e3, "mV"), "beta": ("rel.um", 1e2, "%"),
             "w": ("rel.um", 1e2, "%"), "l": ("rel.um", 1e2, "%")}
    for k, (x, n) in coef.items():
        u, scale, su = units[k]
        print(f"  {k:<5} {x:10.5g} {u:<6} {n:3g}   {sig[k]*scale:9.4f} {su:<3}"
              f"             {parts[k]*100:+8.4f} %")
    print(f"  gm/ID at the bench (context only, not used)        = {gm_over_id_emp:.3f} V^-1")
    print(f"  expected per-device sigma(ln I)  = RSS             = {expected_dev*100:.3f} %"
          f"   measured {sigma_I1_rel*100:.3f} / {sigma_I2_rel*100:.3f} %")
    print(f"  expected sigma(log I1/I2) = sqrt(2) x RSS          = "
          f"{expected_sigma_lr_mm*100:.3f} %")
    tol = args.tol if args.tol is not None else 4.0 / math.sqrt(2 * (len(samples) - 1))
    # Intended values come from the deterministic knobs (measure_sensitivities),
    # never from the AGAUSS arguments being tested.
    # Per-term readback, off the inner devices: the pair difference removes
    # the common nominal, so sd(x1 - x2)/sqrt(2) is one instance's draw. vth
    # carries a ~1e-4 relative crosstalk from the L draw (dvt0 roll-off).
    # beta has no readable instance quantity; the total below covers it.
    def rel_sd(a: str, b: str, nominal: float) -> float:
        return statistics.stdev([(x[a] - x[b]) / nominal for x in samples]) / math.sqrt(2)
    w_nom = statistics.mean([x["w1"] for x in samples])
    l_nom = statistics.mean([x["l1"] for x in samples])
    checks = [
        ("vth draw [V]", statistics.stdev([x["vth1"] - x["vth2"] for x in samples])
         / math.sqrt(2), abs(sens["d_vth"])),
        ("W draw [rel]", rel_sd("w1", "w2", w_nom), abs(sens["d_w"])),
        ("L draw [rel]", rel_sd("l1", "l2", l_nom), abs(sens["d_l"])),
        ("log(I1/I2)", sigma_lr, expected_sigma_lr_mm),
    ]
    print()
    print(f"  per-comparison tolerance = {tol*100:.1f} %"
          + ("  (4 standard errors of a sample sigma at this N)" if args.tol is None else ""))
    print("  quantity        measured sigma   intended sigma   deviation")
    failed = []
    for name, meas, want in checks:
        dev = abs(meas - want) / want
        flag = "OK" if dev <= tol else "FAIL"
        if dev > tol:
            failed.append(name)
        print(f"  {name:<14} {meas:14.5g}   {want:14.5g}   {dev*100:7.1f} %  {flag}")
    if failed:
        print(f"  FAIL: {', '.join(failed)} outside {tol*100:.1f} %")
        return 1
    print(f"  OK: every term and the total within {tol*100:.1f} % of intended")
    print()
    print("ALL PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
