"""Monte Carlo input offset for the comparator families, through tools/mc_driver.py.

Before Phase 7 each family ran N native MM_ON=1 decks in a loop. ngspice seeds its RNG
from the clock, so those offsets could not be reproduced (the same defect as the mirror
and delay cells; docs/DECISIONS.md D-2026-12-22-9). The driver binds every device's own
local draw (Z_VT, Z_BETA, ...) by hierarchical instance, seed 0, scrambled Sobol, so a
sample re-runs exactly.

The quantity is unchanged: the DC trip point of a slow input sweep about the common
mode, `.meas dc vtrip WHEN v(out)=Vdd/2`, whose standard deviation is the input-referred
1-sigma random offset. Mode is `mismatch` (local only), as the native loop was.

Each family writes its MC deck to <family>/decks/mc_<variant>.cir with relative
includes, so the deck re-runs standalone with the command in its header. A finished
driver result is cached outside the repo, keyed on the deck text, the generated
lib/model files, the driver and the run settings; any change misses the cache.
"""
from __future__ import annotations

import hashlib
import json
import os
import statistics
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DRIVER = ROOT / "tools" / "mc_driver.py"
MC_MODE = "mismatch"
MC_SEED = 0
MC_SCHEME = "sobol"
MC_N = 200          # ~+-5 % on sigma; the native loop used 40 (~+-11 %)
MAX_FAIL = 0.05


def write_deck(family_dir: Path, variant: str, body: str, n: int) -> Path:
    """Write decks/mc_<variant>.cir. `body` is the circuit after the includes (params,
    sources, instance, load, .dc card, .meas cards), ending without `.end`."""
    rel_fam = family_dir.relative_to(ROOT).as_posix()
    deck_dir = family_dir / "decks"
    deck_dir.mkdir(exist_ok=True)
    path = deck_dir / f"mc_{variant}.cir"
    cmd = ("python tools/mc_driver.py --deck %s/decks/mc_%s.cir --mode %s --analysis dc "
           "--n %d --seed %d --scheme %s --max-fail %g --out <out.json>"
           % (rel_fam, variant, MC_MODE, n, MC_SEED, MC_SCHEME, MAX_FAIL))
    text = (f"* {rel_fam} {variant}: Monte Carlo input offset (generated; do not edit)\n"
            f"* Run from the repository root: {cmd}\n"
            '.include "../../../../autohv_bicmos180_case.lib"\n'
            '.include "../../../async_logic_design/cells.lib"\n'
            + body.rstrip() + "\n.end\n")
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    return path


def run(deck: Path, n: int, measure: str = "vtrip") -> dict:
    """Run (or reuse) the driver on `deck`; return {'values': [...], 'n': ok count,
    'failed': [sample ids], 'sigma': population std of the measure}."""
    text = deck.read_bytes()
    h = hashlib.sha256(text)
    for f in ("autohv_bicmos180_case.lib", "autohv_bicmos180_case_models.inc",
              "tools/mc_driver.py", "tools/deckkit.py"):
        h.update((ROOT / f).read_bytes())
    # the deck inlines the family .lib and cells.lib: key on them too
    for inc in sorted(deck.parent.parent.glob("*.lib")) + [ROOT / "circuits" /
                                                          "async_logic_design" / "cells.lib"]:
        h.update(inc.read_bytes())
    h.update(repr((MC_MODE, n, MC_SEED, MC_SCHEME, measure)).encode())
    cache = Path(tempfile.gettempdir()) / "autohv_cmp_mc_cache"
    cache.mkdir(exist_ok=True)
    out = cache / f"{deck.parent.parent.name}_{deck.stem}_{h.hexdigest()[:16]}.json"
    if not out.exists():
        part = out.with_suffix(".part")
        r = subprocess.run([sys.executable, str(DRIVER), "--deck", str(deck),
                            "--mode", MC_MODE, "--analysis", "dc", "--n", str(n),
                            "--seed", str(MC_SEED), "--scheme", MC_SCHEME,
                            "--max-fail", str(MAX_FAIL), "--out", str(part), "--quiet"],
                           capture_output=True, text=True)
        if r.returncode != 0:
            raise RuntimeError(f"mc_driver failed on {deck}:\n{r.stdout}\n{r.stderr}")
        os.replace(part, out)
    d = json.loads(out.read_text(encoding="utf-8"))
    vals = d["measures"][measure]["values"]
    ok = [float(v) for v in vals if v is not None]
    return {"values": ok, "n": len(ok), "failed": [f["sample"] for f in d.get("failed", [])],
            "sigma": statistics.pstdev(ok) if len(ok) > 2 else None}
