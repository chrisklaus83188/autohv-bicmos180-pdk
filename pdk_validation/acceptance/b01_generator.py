#!/usr/bin/env python3
"""B1: the generator (brief v3 S10).

  a. every --check gate is green: inc_parse unit tests, gen_models, gen_wrappers,
     build_corners, expected_terms, stat_model_inventory, calibrate_oxide_vth.
  b. every preset (case 0..N-1 from corners.json) and every per-group state (case=-1, c_<GROUP> = 1 fast/hi and
     2 slow/lo, for all 40 groups) resolves EVERY Z_<VAR> in ngspice to exactly the
     z-vector models/corners.json stores for it (absent = 0). Read back through one
     B-source per variable, so it is ngspice's own evaluation of the case/c_ ternaries,
     not a re-parse of the text. Together with (a) -- the .inc is the closed form of the
     JSON in those Z, and inc_parse round-trips every card line -- each card parameter at
     each corner is its closed form.
  c. negative control: in a scratch copy of the generator inputs, editing one sigma in
     stat_model.json turns `gen_models.py --check` red.
"""
from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from _accept import INC, ROOT, Check, main_for, ngspice

GATES = [("tools/test_inc_parse.py", []), ("tools/gen_models.py", ["--check"]),
         ("tools/gen_wrappers.py", ["--check"]), ("tools/build_corners.py", ["--check"]),
         ("tools/expected_terms.py", ["--check"]), ("tools/stat_model_inventory.py", ["--check"]),
         ("tools/calibrate_oxide_vth.py", ["--check"])]


def z_vars() -> list[str]:
    return sorted(set(re.findall(r"^\.param\s+Z_(\w+)\s*=", INC.read_text(encoding="utf-8"),
                                 re.M)))


def resolve(runs: list[dict[str, float]], names: list[str]) -> list[dict[str, float]]:
    lines = ["* B1 Z readback", ".include \"%s\"" % INC.as_posix()]
    lines += ["Bz%d nz%d 0 V={Z_%s}" % (i, i, v) for i, v in enumerate(names)]
    lines += [".control", "option numdgt=12"]
    for k, a in enumerate(runs):
        for p, v in a.items():
            lines.append("alterparam %s=%g" % (p, v))
        lines += ["reset", "op"]
        for i in range(len(names)):
            lines.append("print v(nz%d)" % i)
        lines.append("echo B1END %d" % k)
        for p in a:
            lines.append("alterparam %s=0" % p)
    lines += [".endc", ".end", ""]
    out = ngspice("\n".join(lines), timeout=1800)
    blocks = re.split(r"^B1END \d+\s*$", out, flags=re.M)
    res = []
    for k in range(len(runs)):
        got = dict(re.findall(r"^v\(nz(\d+)\)\s*=\s*(\S+)", blocks[k], re.M))
        if len(got) != len(names):
            raise SystemExit("B1: run %d read %d of %d Z values\n%s"
                             % (k, len(got), len(names), out[-2000:]))
        res.append({names[int(i)]: float(v) for i, v in got.items()})
    return res


def run() -> list[Check]:
    rows = []
    bad = []
    for script, args in GATES:
        r = subprocess.run([sys.executable, str(ROOT / script), *args], cwd=ROOT,
                           capture_output=True, text=True, timeout=1800)
        if r.returncode != 0:
            bad.append("%s (exit %d)" % (Path(script).name, r.returncode))
    rows.append(Check("B1", "static --check gates (%d): %s" % (len(GATES), ", ".join(
        Path(s).stem for s, _ in GATES)), "%d red" % len(bad) + (": " + "; ".join(bad)
                                                               if bad else ""),
                      "all green", not bad))

    cj = json.loads((ROOT / "models" / "corners.json").read_text(encoding="utf-8"))
    names = z_vars()
    runs, want, label = [], [], []
    npre = len(cj["presets"])
    for c in range(npre):
        runs.append({"case": c})
        want.append(cj["presets"].get(str(c), {}).get("z", {}) if c else {})
        label.append("case %d" % c)
    for g in sorted(cj["per_group"]):
        zc = cj["per_group"][g]["z_corner"]
        for state, sgn in ((1, 1.0), (2, -1.0)):
            runs.append({"case": -1, "c_%s" % g: state})
            want.append({k: sgn * v for k, v in zc.items()})
            label.append("%s=%d" % (g, state))
    got = resolve(runs, names)
    worst, where, unknown = 0.0, "", set()
    for lab, w, g in zip(label, want, got):
        unknown |= set(w) - set(names)
        for v in names:
            e = abs(g[v] - w.get(v, 0.0))
            if e > worst:
                worst, where = e, "%s %s" % (lab, v)
    rows.append(Check("B1", "every Z_<VAR> (%d) resolved by ngspice = corners.json z, "
                      "%d presets + %d group states" % (len(names), npre, len(runs) - npre),
                      "worst %.1e%s" % (worst, " at " + where if where else ""),
                      "exact (<= 1e-12); no unknown variable",
                      worst <= 1e-12 and not unknown))

    with tempfile.TemporaryDirectory() as t:
        tmp = Path(t)
        shutil.copytree(ROOT / "tools", tmp / "tools",
                        ignore=shutil.ignore_patterns("__pycache__"))
        shutil.copytree(ROOT / "models", tmp / "models")
        for f in ("autohv_bicmos180_case_models.inc", "autohv_bicmos180_case_models.inc.in"):
            shutil.copy2(ROOT / f, tmp / f)
        base = subprocess.run([sys.executable, str(tmp / "tools" / "gen_models.py"), "--check"],
                              cwd=tmp, capture_output=True, text=True, timeout=600)
        p = tmp / "models" / "stat_model.json"
        m = json.loads(p.read_text(encoding="utf-8"))
        gv = m["global_variables"]["RSH_RPOLY_HI"]
        gv["sigma"] = gv["sigma"] * 1.1
        p.write_text(json.dumps(m, indent=2, ensure_ascii=False) + "\n", encoding="utf-8",
                     newline="\n")
        red = subprocess.run([sys.executable, str(tmp / "tools" / "gen_models.py"), "--check"],
                             cwd=tmp, capture_output=True, text=True, timeout=600)
    rows.append(Check("B1", "negative control: scratch copy green, then RSH_RPOLY_HI sigma "
                      "x1.1 -> gen_models --check", "exit %d -> exit %d"
                      % (base.returncode, red.returncode), "0 -> non-zero",
                      base.returncode == 0 and red.returncode != 0))
    return rows


if __name__ == "__main__":
    sys.exit(main_for(run))
