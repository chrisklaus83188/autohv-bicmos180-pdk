#!/usr/bin/env python3
"""Phase 5 liveness gates: the statistical machinery is ALIVE, not merely present.

A Monte Carlo flow can pass every static check and still draw nothing -- the PDK's own
history has three such cases (PROC_ON drawing per use -- retired, D-2026-12-21-2 --
`set rndseed` pinning nothing, the mirror characterization's undeclared knob). Each gate
here runs ngspice and asserts an observable effect.

  L1  native mismatch   MM_ON=1, separate invocations with `.option seed=k`: two identical
                        instances differ within a run, sigma(delvto) > 0 across runs, and a
                        repeated seed reproduces exactly (the C5 pattern).
  L2  driver repeat     mc_driver --n 5 --seed 0 twice -> byte-identical JSON; seed 1 differs.
  L3  driver = JSON     a z = +1 process step through the driver moves each group's bench
                        metric by exactly the 1-sigma lever recorded in
                        models/stat_directions.json, term by term, and the driver and the
                        JSON agree on WHICH terms exist (one group per device kind).
  L4  C5b negative      an in-deck reset loop under a fixed `.option seed` is frozen; the
                        liveness predicate used by L1 must call it DEAD. If it calls it live,
                        the predicate is broken and every other verdict is void.
  L5  case/c_ guard     preflight's static check rejects a deck that sets case != -1 together
                        with a non-zero c_<GROUP> (the .inc would silently ignore the c_), and
                        accepts the legal forms (negative + positive controls).

    python pdk_validation/liveness.py            # all gates; exit 1 on any failure
"""
from __future__ import annotations

import hashlib
import json
import math
import re
import statistics
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "pdk_validation"))
import deckkit  # noqa: E402
import preflight  # noqa: E402

LIB = deckkit.PDK_LIB
DIRS = ROOT / "models" / "stat_directions.json"
DRIVER = ROOT / "tools" / "mc_driver.py"
L3_GROUPS = ("NMOS5V0", "PMOS1V8", "NDMOS20V", "RPOLY_HI")
L3_TOL = 2e-6        # |g_driver - g_json| per sigma; both come from the same ZP path


def ngspice(deck: str) -> str:
    with tempfile.TemporaryDirectory() as td:
        f = Path(td) / "live.cir"
        f.write_text(deck, encoding="utf-8", newline="\n")
        r = subprocess.run([deckkit.find_ngspice(), "-b", str(f)], cwd=LIB.parent,
                           capture_output=True, text=True, timeout=300)
    return r.stdout + r.stderr


def live(samples: list[float]) -> bool:
    """THE liveness predicate: a sampled quantity is live if it takes more than one value."""
    return len(set(samples)) > 1


def pair_deck(seed: int | None, loop: int = 0) -> str:
    body = [".title liveness pair", ".include %s" % LIB.name, ".param MM_ON=1",
            "Vd d 0 2.5", "Vg g 0 1.4",
            "X1 d g 0 0 NMOS5V0 W=4.7u L=1u", "X2 d g 0 0 NMOS5V0 W=4.7u L=1u"]
    if seed is not None:
        body.append(".option seed=%d" % seed)
    body += [".control", "option numdgt=10"]
    if loop:
        body += ["let k=0", "dowhile k < %d" % loop, " reset", " op",
                 " print @m.x1.m0[delvto] @m.x2.m0[delvto]", " let k=k+1", "end"]
    else:
        body += ["op", "print @m.x1.m0[delvto] @m.x2.m0[delvto]"]
    body += [".endc", ".end", ""]
    return "\n".join(body)


def delvtos(out: str) -> list[tuple[float, float]]:
    a = [float(x) for x in re.findall(r"@m\.x1\.m0\[delvto\]\s*=\s*(\S+)", out)]
    b = [float(x) for x in re.findall(r"@m\.x2\.m0\[delvto\]\s*=\s*(\S+)", out)]
    if not a or len(a) != len(b):
        raise SystemExit("liveness: no delvto readback\n" + out[-1500:])
    return list(zip(a, b))


def gate_l1() -> list[str]:
    runs = [delvtos(ngspice(pair_deck(k)))[0] for k in range(1, 6)]
    again = delvtos(ngspice(pair_deck(1)))[0]
    bad = []
    if any(a == b for a, b in runs):
        bad.append("L1: two identical instances drew the same delvto in one run")
    x1 = [a for a, _ in runs]
    if not live(x1):
        bad.append("L1: delvto did not change across 5 seeds")
    if again != runs[0]:
        bad.append("L1: seed 1 did not reproduce (%r vs %r)" % (again, runs[0]))
    print("  L1 native mismatch   delvto(x1) over 5 seeds: sigma %.3f mV; pair differs: %s; "
          "seed repeat exact: %s" % (1e3 * statistics.pstdev(x1),
                                     all(a != b for a, b in runs), again == runs[0]))
    return bad


def driver(deck: Path, out: Path, *args: str) -> bytes:
    r = subprocess.run([sys.executable, str(DRIVER), "--deck", str(deck), "--out", str(out),
                        "--quiet", *args], capture_output=True, text=True, timeout=900)
    if r.returncode != 0:
        raise SystemExit("liveness: mc_driver failed (%d)\n%s" % (r.returncode,
                                                                  r.stdout + r.stderr))
    return out.read_bytes()


def gate_l2(td: Path) -> list[str]:
    deck = ROOT / "examples" / "03_monte_carlo.cir"
    a = driver(deck, td / "a.json", "--mode", "both", "--n", "5", "--seed", "0")
    b = driver(deck, td / "b.json", "--mode", "both", "--n", "5", "--seed", "0")
    c = driver(deck, td / "c.json", "--mode", "both", "--n", "5", "--seed", "1")
    bad = []
    if a != b:
        bad.append("L2: two runs at seed 0 differ")
    if a == c:
        bad.append("L2: seed 1 reproduced seed 0")
    print("  L2 driver repeat     seed 0 x2: %s (sha %s); seed 1 differs: %s"
          % ("identical" if a == b else "DIFFER", hashlib.sha256(a).hexdigest()[:12], a != c))
    return bad


def bench_deck(group: str, rec: dict) -> tuple[str, bool]:
    """The harness's classic bench as a driver deck. Returns (deck, metric_is_resistance)."""
    b = rec["bench"]
    lines = ["* liveness L3 %s" % group, ".include %s" % LIB.as_posix()]
    if rec["kind"] in ("mos", "vdmos"):
        sg = -1.0 if group.startswith("P") else 1.0
        v = b["classic"]
        lines += ["Vd1 d1 0 %.6g" % (sg * v["Vds"]), "Vg1 g1 0 %.6g" % (sg * v["Vgs"])]
        lines.append("XM1 d1 g1 0 0 %s W=%.6gu L=%.6gu M=1" % (group, b["W_um"], b["L_classic_um"])
                     if rec["kind"] == "mos" else
                     "XM1 d1 g1 0 %s W=%.6gu M=1" % (group, b["W_um"]))
        lines.append("*@probe m abs(i(Vd1))")
        res = False
    elif rec["kind"] == "resistor":
        lines += ["Vr p 0 %.6g" % b["V"],
                  "X1 p 0 %s L=%.6gu W=%.6gu" % (group, b["L_um"], b["W_um"]),
                  "*@probe m abs(i(Vr))"]
        res = True
    else:
        raise SystemExit("liveness: no L3 bench for kind %s" % rec["kind"])
    lines += [".op", ".end", ""]
    return "\n".join(lines), res


def gate_l3(td: Path) -> list[str]:
    groups = json.loads(DIRS.read_text(encoding="utf-8"))["groups"]
    bad = []
    for group in L3_GROUPS:
        rec = groups[group]
        text, res = bench_deck(group, rec)
        deck = td / ("l3_%s.cir" % group)
        deck.write_text(text, encoding="utf-8", newline="\n")
        out = json.loads(driver(deck, td / ("l3_%s.json" % group), "--mode", "sensitivity",
                                "--sens-of", "process", "--analysis", "op"))
        m = out["measures"]["m"]
        v, cols = m["values"], [c for c in out["columns"] if c.get("kind") == "process"]
        got = {}
        for j, c in enumerate(cols):
            fp, fm = v[1 + 2 * j], v[2 + 2 * j]
            g = (math.log(fp) - math.log(fm)) / 2.0
            got[c["variable"]] = -g if res else g      # JSON records d ln R = -d ln I
        want = rec["g_classic"]
        floor = 1e-5
        live_got = {k for k, g in got.items() if abs(g) >= floor}
        if live_got != set(want):
            bad.append("L3 %s: driver levers %s vs JSON terms %s"
                       % (group, sorted(live_got), sorted(want)))
        worst = max(abs(got.get(k, 0.0) - g) for k, g in want.items())
        if worst > L3_TOL:
            bad.append("L3 %s: worst |g_driver - g_json| = %.3g > %g" % (group, worst, L3_TOL))
        print("  L3 driver = JSON     %-9s %d terms, worst |dg| %.2g per sigma"
              % (group, len(want), worst))
    return bad


def gate_l4() -> list[str]:
    frozen = [a for a, _ in delvtos(ngspice(pair_deck(1234, loop=6)))]
    called_live = live(frozen)
    print("  L4 C5b negative      in-deck loop + fixed seed: %d distinct of %d -> predicate "
          "says %s (must be DEAD)" % (len(set(frozen)), len(frozen),
                                      "live" if called_live else "DEAD"))
    return ["L4: the liveness predicate called the frozen C5b loop live"] if called_live else []


def gate_l5() -> list[str]:
    cases = {   # deck text -> must be rejected?
        ".param case=1\n.param c_NMOS5V0=2\n": True,
        ".param case = 3 c_RPOLY_HI=1\n": True,
        ".control\nalterparam case=2\nalterparam c_NPN_LV=1\n.endc\n": True,
        ".param case=-1\n.param c_NMOS5V0=2\n": False,
        ".param case=4\n.param c_NMOS5V0=0\n": False,
        ".param case=0\n": False,
        # sequence forms: selectors set only after case=-1 are legal ...
        ".control\nalterparam case=1\nreset\ntran 1n 2n\nalterparam case=-1\n"
        "alterparam c_NMOS5V0=2\nreset\ntran 1n 2n\n.endc\n": False,
        # ... but a case != -1 run after the selectors were set is not
        ".control\nalterparam case=-1\nalterparam c_NMOS5V0=2\nreset\ntran 1n 2n\n"
        "alterparam case=1\nreset\ntran 1n 2n\n.endc\n": True,
    }
    bad = []
    for text, reject in cases.items():
        got = bool(preflight.case_with_group_selectors(text))
        if got != reject:
            bad.append("L5: %r -> %s, expected %s" % (text, "rejected" if got else "accepted",
                                                        "rejected" if reject else "accepted"))
    tracked = preflight.check_case_with_c()
    bad += ["L5: " + t for t in tracked]
    print("  L5 case/c_ guard     %d/%d controls classified correctly; tracked decks: %s"
          % (len(cases) - len([b for b in bad if "->" in b]), len(cases),
             "OK" if not tracked else "%d VIOLATION(S)" % len(tracked)))
    return bad


def main() -> int:
    print("liveness gates (ngspice %s)" % deckkit.ngspice_version(deckkit.find_ngspice()))
    bad = []
    with tempfile.TemporaryDirectory() as t:
        td = Path(t)
        bad += gate_l4()                  # first: if the predicate is broken, say so up front
        bad += gate_l1()
        bad += gate_l2(td)
        bad += gate_l3(td)
        bad += gate_l5()
    if bad:
        print("FAIL (%d):" % len(bad))
        for b in bad:
            print("   ! " + b)
        return 1
    print("OK: all liveness gates pass")
    return 0


if __name__ == "__main__":
    sys.exit(main())
