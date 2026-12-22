#!/usr/bin/env python3
"""B11: the Phase 5 liveness gates pass, and the C5b negative test is called DEAD.

Runs pdk_validation/liveness.py (gates L1-L5, each with its own negative or positive
control) and reports each gate's line.
"""
from __future__ import annotations

import subprocess
import sys

from _accept import ROOT, Check, main_for


def run() -> list[Check]:
    r = subprocess.run([sys.executable, str(ROOT / "pdk_validation" / "liveness.py")],
                       cwd=ROOT, capture_output=True, text=True, timeout=3600)
    out = r.stdout + r.stderr
    rows = []
    for ln in out.splitlines():
        s = ln.strip()
        if s.startswith("L") and s[1:2].isdigit():
            rows.append(Check("B11", s[:150].replace("|", "/"), "see line", "pass", None))
    l4 = [c for c in rows if c.name.startswith("L4")]
    rows.append(Check("B11", "C5b negative test (L4): frozen in-deck loop called DEAD",
                      "DEAD" if l4 and "must be DEAD" in l4[0].name and "says DEAD" in l4[0].name
                      else "LIVE or missing", "DEAD",
                      bool(l4) and "says DEAD" in l4[0].name))
    rows.append(Check("B11", "liveness.py overall", "exit %d" % r.returncode, "exit 0",
                      r.returncode == 0))
    return rows


if __name__ == "__main__":
    sys.exit(main_for(run))
