#!/usr/bin/env python3
"""B10: corners (brief v3 S10).

  a. preset regression green after regeneration (pdk_validation/regression/run_corners.py).
  b. `corner_sweep.py --exhaustive` on a comparator deck runs exactly 3^k runs for the k
     groups it instantiates, and its worst |offset| is >= the worst over every preset.
  c. two selected groups that pull a shared variable opposite ways (NMOS5V0 fast wants
     TOX_50 thin, NDMOS20V slow wants it thick) produce the documented conflict message,
     AND the model really holds the variable at typical: each device's current in the
     conflicting run equals its own single-group corner with that variable's pull cancelled
     through the ZP hook (exact).
"""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
from pathlib import Path

from _accept import LIB, ROOT, SWEEP, Check, main_for, op_runs

COMPARATOR = ["Vdd vdd 0 3.3", "Vinn inn 0 1.65", "Vinp inp 0 PWL(0 1.60 1m 1.70)",
              "Ib vdd nb 10u", "XMB nb nb 0 0 NMOS3V3 W=4u L=2u",
              "XMT tail nb 0 0 NMOS3V3 W=8u L=2u",
              "XM1 x inp tail 0 NMOS3V3 W=10u L=1u", "XM2 o1 inn tail 0 NMOS3V3 W=10u L=1u",
              "XM3 x x vdd vdd PMOS3V3 W=10u L=1u", "XM4 o1 x vdd vdd PMOS3V3 W=10u L=1u",
              "XM5 out o1 vdd vdd PMOS3V3 W=2u L=0.35u", "XM6 out o1 0 0 NMOS3V3 W=1u L=0.35u",
              ".tran 1u 1m", ".meas tran vtrip FIND v(inp) WHEN v(out)=1.65 CROSS=1"]
PAIR = ["Vd1 d1 0 2.5", "Vg1 g1 0 2.5", "XA d1 g1 0 0 NMOS5V0 W=10u L=0.5u",
        "Vd2 d2 0 10", "Vg2 g2 0 5", "XB d2 g2 0 NDMOS20V W=3u"]


def sweep(lines: list[str], tag: str, td: Path, *args: str) -> tuple[dict, str, int]:
    deck = td / ("%s.cir" % tag)
    deck.write_text("\n".join(["* B10 %s" % tag, ".include \"%s\"" % LIB.as_posix(), *lines,
                               ".end", ""]), encoding="utf-8", newline="\n")
    out = td / ("%s.json" % tag)
    r = subprocess.run([sys.executable, str(SWEEP), "--deck", str(deck), "--out", str(out),
                        *args], capture_output=True, text=True, timeout=3600)
    return json.loads(out.read_text(encoding="utf-8")), r.stdout + r.stderr, r.returncode


def run() -> list[Check]:
    rows = []
    td = Path(tempfile.mkdtemp())

    # a. preset regression
    r = subprocess.run([sys.executable, str(ROOT / "pdk_validation" / "regression" /
                                            "run_corners.py")],
                       capture_output=True, text=True, timeout=3600)
    last = [ln for ln in (r.stdout + r.stderr).splitlines() if ln.strip()][-1:]
    rows.append(Check("B10", "preset regression run_corners.py (%s)"
                      % (last[0].strip()[:70] if last else "no output"),
                      "exit %d" % r.returncode, "exit 0", r.returncode == 0))

    # b. exhaustive vs presets on a comparator offset
    ex, log, rc = sweep(COMPARATOR, "b10_ex", td,
                        "--analysis", "tran", "--exhaustive", "--quiet")
    k = len(ex["metadata"]["groups_instantiated"])
    rows.append(Check("B10", "exhaustive: groups %s -> runs"
                      % ",".join(ex["metadata"]["groups_instantiated"]),
                      "%d" % ex["metadata"]["runs"], "3^%d = %d, 0 failed" % (k, 3 ** k),
                      ex["metadata"]["runs"] == 3 ** k and not ex["failed"]))
    pr, log, rc = sweep(COMPARATOR, "b10_pre", td, "--analysis", "tran", "--preset", "0-16",
                        "--quiet")

    def worst(d):
        vals = [(abs(row["values"]["vtrip"] - 1.65), row["run"]) for row in d["rows"]
                if row["ok"]]
        return max(vals)
    we, wp = worst(ex), worst(pr)
    rows.append(Check("B10", "comparator worst abs(offset): exhaustive %.3f mV (%s) vs presets "
                      "%.3f mV (%s)" % (1e3 * we[0], we[1], 1e3 * wp[0], wp[1]),
                      "%.3f mV" % (1e3 * (we[0] - wp[0])), "exhaustive >= presets",
                      we[0] >= wp[0] - 1e-9 and not pr["failed"]))

    # c. conflict message + the model really holds TOX_50 at typical
    cf, log, rc = sweep(PAIR + ["*@probe ia abs(i(Vd1))", "*@probe ib abs(i(Vd2))", ".op"],
                        "b10_conf", td, "--groups", "NMOS5V0=fast,NDMOS20V=slow")
    msg = [ln.strip() for ln in log.splitlines() if "conflict in" in ln]
    row = cf["rows"][0]
    rows.append(Check("B10", "conflict message: %s" % (msg[0][:110] if msg else "(none)"),
                      "conflicts=%s" % sorted(row["shared_variable_conflicts"]),
                      "TOX_50 named, held at typical",
                      bool(msg) and "TOX_50" in msg[0] and "held at typical" in msg[0]
                      and sorted(row["shared_variable_conflicts"]) == ["TOX_50"]))
    zc = json.loads((ROOT / "models" / "corners.json").read_text(encoding="utf-8"))["per_group"]
    t_fast_n = zc["NMOS5V0"]["z_corner"]["TOX_50"]          # NMOS5V0 fast
    t_slow_d = -zc["NDMOS20V"]["z_corner"]["TOX_50"]        # NDMOS20V slow
    alone = op_runs(PAIR, {"ia": "abs(i(Vd1))", "ib": "abs(i(Vd2))"},
                    [{"case": -1, "c_NMOS5V0": 1, "ZP_TOX_50": -t_fast_n},
                     {"case": -1, "c_NDMOS20V": 2, "ZP_TOX_50": -t_slow_d}])
    ea = abs(row["values"]["ia"] / alone[0]["ia"] - 1)
    eb = abs(row["values"]["ib"] / alone[1]["ib"] - 1)
    rows.append(Check("B10", "conflict run = each group's own corner with TOX_50 cancelled "
                      "(pulls %+g / %+g)" % (t_fast_n, t_slow_d),
                      "NMOS5V0 %.1e, NDMOS20V %.1e rel" % (ea, eb), "<= 1e-9",
                      ea <= 1e-9 and eb <= 1e-9))
    return rows


if __name__ == "__main__":
    sys.exit(main_for(run))
