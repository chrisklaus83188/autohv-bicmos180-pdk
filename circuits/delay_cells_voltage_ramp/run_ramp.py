#!/usr/bin/env python3
"""run_ramp.py -- re-measure the voltage-ramp delay cells; writes results.json.

Runs the four testbenches in tb/ (one per bias current, all three mirror topologies
in each), parses the printed 1->3 V ramp slopes, and writes results.json with
provenance. The README table is an AUTOGEN fence (`dlyramp_slope`) that
circuits/report_refresh.py fills from this file, so the numbers cannot drift from
the simulation. The cells and testbenches themselves come from gen_delay_cells.py
and are not re-sized here.

Run:  python run_ramp.py        (NGSPICE_BIN to pick the simulator)
"""
import json
import os
import re
import shutil
import subprocess
from pathlib import Path

HERE = Path(__file__).resolve().parent
TB = HERE / "tb"
MODEL_TAG = "v3.0-stats"
CURRENTS = ["100n", "1u", "10u", "100u"]
TOPOS = ["s", "cs", "cw"]
# The previous published re-measure (README, v2-grounded, ngspice-45), V/us, kept so
# the table can show what moved. These are data of record from that run, not inputs.
PREVIOUS = {"model_tag": "v2-grounded",
            "slope_V_per_us": {"100n": {"s": 0.095, "cs": 0.092, "cw": 0.092},
                               "1u": {"s": 0.942, "cs": 0.914, "cw": 0.916},
                               "10u": {"s": 8.79, "cs": 8.51, "cw": 8.68},
                               "100u": {"s": 52.7, "cs": 51.3, "cw": 57.3}}}


def find_ngspice():
    cand = os.environ.get("NGSPICE_BIN")
    if cand and Path(cand).exists():
        return cand
    for name in ("ngspice_con", "ngspice"):
        p = shutil.which(name)
        if p:
            return p
    raise SystemExit("ngspice not found: set NGSPICE_BIN")


def ngspice_version(ng):
    out = subprocess.run([ng, "--version"], capture_output=True, text=True,
                         timeout=60).stdout
    m = re.search(r"ngspice-\d+", out)
    return m.group(0) if m else "unknown"


def main():
    ng = find_ngspice()
    res = {"_provenance": {"model_tag": MODEL_TAG, "ngspice_version": ngspice_version(ng),
                           "conditions": "TT (case=0), 5 V, 27 C; slope = 2 V / (t(3 V) - t(1 V))"},
           "slope_V_per_us": {}, "previous": PREVIOUS}
    for cur in CURRENTS:
        r = subprocess.run([ng, "-b", f"tb_{cur}.cir"], cwd=str(TB), capture_output=True,
                           text=True)
        out = r.stdout + r.stderr
        row = {}
        for t in TOPOS:
            m = re.search(rf"^\s*slope_{t}\s*=\s*([-+0-9.eE]+)", out, re.M)
            if not m:
                raise SystemExit(f"tb_{cur}.cir: no slope_{t} in the output:\n{out[-1500:]}")
            row[t] = float(m.group(1)) / 1e6          # V/s -> V/us
        res["slope_V_per_us"][cur] = row
        print(f"{cur:>5s}  " + "  ".join(f"{t}={row[t]:.4g}" for t in TOPOS) + "  V/us",
              flush=True)
    with open(HERE / "results.json", "w", encoding="utf-8", newline="\n") as f:
        json.dump(res, f, indent=2)
    print(f"wrote results.json  [model={MODEL_TAG}]")


if __name__ == "__main__":
    main()
