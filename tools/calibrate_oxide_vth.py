#!/usr/bin/env python3
"""Calibrate the vth0 <- TOX coupling so the oxide part of Vth is the analytic value at the bench.

Ruling 1.2: applied = analytic - bsim3_residual. `analytic` is the closed form
k1*sqrt(2 phi_F) * (d tox / tox) per sigma of TOX_<class>; `bsim3_residual` is everything
ELSE the generated model does to |Vth| when the oxide draw moves -- BSIM3's implicit tox
terms (short-channel dvt*, narrow-width k3) and, since D-2026-12-22-2, the k1 <- TOX
coupling acting through the lateral-doping term k1ox*(sqrt(1+nlx/Leff)-1)*sqrt(phi_s).
The residual is measured, never typed, and with the vth0 coupling INCLUDED: the shift is
exactly linear in `applied` (vth0 is additive), so

    residual = (measured d|Vth| per sigma) - applied_current

does not depend on the applied value it was measured with. That is what makes --check
stable after --write, and why one pass suffices.

Bench (unchanged from the Phase 2 validation): each group's classic bench from
models/stat_directions.json -- sizing-guide W, L = Lmin_fab, |Vgs| = |Vds| = supply --
Vth read from the model itself (@m.xm1.m0[vth]), central difference ZP_TOX_<class> = +-1.

USAGE
    python tools/calibrate_oxide_vth.py            # report
    python tools/calibrate_oxide_vth.py --check    # exit 1 if any residual moved > tol
    python tools/calibrate_oxide_vth.py --write    # rewrite stat_model.json coefficients

After --write: gen_models.py, then this tool with --check, which must then also find the
bench total equal to analytic.
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import deckkit  # noqa: E402

STAT = ROOT / "models" / "stat_model.json"
DIRS = ROOT / "models" / "stat_directions.json"
TOL_V = 2e-6          # residual agreement for --check: 2 uV (print precision is 1e-10 V)


def tox_class(model: dict) -> dict[str, str]:
    return {dev: name for name, v in model["global_variables"].items()
            if name.startswith("TOX_") and isinstance(v, dict)
            for dev in v.get("shared_by", [])}


def bench_shift(dev: str, var: str, bench: dict, ngspice: str) -> float:
    """d|Vth| per +1 sigma of `var` at the classic bench, in volts."""
    sg = -1.0 if dev.startswith("P") else 1.0
    v = bench["classic"]
    deck = "\n".join([
        "oxide vth calibration %s" % dev,
        ".include %s" % deckkit.PDK_LIB.name,
        "Vd d 0 %.6g" % (sg * v["Vds"]),
        "Vg g 0 %.6g" % (sg * v["Vgs"]),
        "XM1 d g 0 0 %s W=%.6gu L=%.6gu M=1" % (dev, bench["W_um"], bench["L_classic_um"]),
        ".control", "option numdgt=10",
        "alterparam ZP_%s=-1" % var, "reset", "op", "print @m.xm1.m0[vth]",
        "alterparam ZP_%s=1" % var, "reset", "op", "print @m.xm1.m0[vth]",
        ".endc", ".end", ""])
    with tempfile.TemporaryDirectory() as td:
        f = Path(td) / "cal.cir"
        f.write_text(deck, encoding="utf-8", newline="\n")
        r = subprocess.run([ngspice, "-b", str(f)], cwd=deckkit.PDK_LIB.parent,
                           capture_output=True, text=True, timeout=120)
    vals = [float(x) for x in re.findall(r"vth\]\s*=\s*(\S+)", r.stdout)]
    if len(vals) != 2:
        raise SystemExit("calibrate_oxide_vth: %s: expected 2 Vth values, got %d\n%s"
                         % (dev, len(vals), (r.stdout + r.stderr)[-2000:]))
    return (abs(vals[1]) - abs(vals[0])) / 2.0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    g = ap.add_mutually_exclusive_group()
    g.add_argument("--check", action="store_true")
    g.add_argument("--write", action="store_true")
    args = ap.parse_args(argv)

    model = json.loads(STAT.read_text(encoding="utf-8"))
    benches = json.loads(DIRS.read_text(encoding="utf-8"))["groups"]
    coefs = model["dependent_parameters"]["vth0"]["coefficients_V_per_sigma_TOX"]
    tox = tox_class(model)
    ngspice = deckkit.find_ngspice()

    bad = 0
    print("%-8s %8s %9s %9s %9s %9s %8s" % ("card", "analytic", "applied", "measured",
                                            "residual", "recorded", "total/an"))
    for dev in sorted(coefs):
        c = coefs[dev]
        shift = bench_shift(dev, tox[dev], benches[dev]["bench"], ngspice)
        resid = round(shift - c["applied"], 6)
        drift = abs(resid - c["bsim3_residual"])
        flag = "  <-- moved" if drift > TOL_V else ""
        bad += bool(flag)
        print("%-8s %8.6f %9.6f %9.6f %9.6f %9.6f %8.4f%s"
              % (dev, c["analytic"], c["applied"], shift, resid, c["bsim3_residual"],
                 shift / c["analytic"], flag))
        if args.write:
            c["bsim3_residual"] = resid
            c["applied"] = round(c["analytic"] - resid, 6)

    if args.write:
        STAT.write_text(json.dumps(model, indent=2, ensure_ascii=False) + "\n",
                        encoding="utf-8", newline="\n")
        print("wrote %s; now run gen_models.py, then --check" % STAT.name)
        return 0
    if args.check and bad:
        print("FAIL: %d residual(s) moved by more than %g V" % (bad, TOL_V))
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
