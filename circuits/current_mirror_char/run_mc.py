#!/usr/bin/env python3
"""
run_mc.py -- Monte Carlo on the mirrors (brief 5), nominal PVT (TT/5.0V/27C), through
tools/mc_driver.py --analysis dc (Phase 7 of the MC-realism program):

  * mismatch : --mode mismatch  (each device draws its own local Z_VT/Z_BETA/Z_W/Z_L)
  * procmm   : --mode both      (one global process draw per die + local mismatch)

Before Phase 7 this ran native MM_ON=1 / PROC_ON=1 decks seeded with `set rndseed=k`.
That seed never reached the .param AGAUSS draws (so the runs were not reproducible), and
PROC_ON drew each process variable once per USE rather than once per die (retired,
docs/DECISIONS.md D-2026-12-21-2). The driver draws once per die, reproducibly
(--seed 0, scrambled Sobol, D-2026-12-22-9).

Metrics are the deck's own .meas cards (mirror_lib.deck_mc): i_mid = I_out at Vdd/2 and
lam_eff, which reproduces analysis.band_metrics' in-band least-squares lambda exactly.

Secondary, deterministic: the DIFFERENTIAL Z_VT pair (ruled 2026-10-16) -- the reference
device at +k and the output device at -k, and the reverse, with k = 3/sqrt(2) so the
pair's Vth difference is 3 sigma of the difference distribution. It is directly
comparable with 3x the Monte-Carlo sigma/mu when Vth mismatch dominates the gain.

Decks are kept in netlists/ (relative .include, portable) so every number re-runs:
    python tools/mc_driver.py --deck circuits/current_mirror_char/netlists/mc_B_10u_MIR_S.cir \
        --mode mismatch --analysis dc --n 200 --seed 0 --scheme sobol
"""
import json, os, re, subprocess, sys, math
from concurrent.futures import ProcessPoolExecutor
import numpy as np
import mirror_lib as ML

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
DRIVER = os.path.join(ROOT, "tools", "mc_driver.py")
# 200 gives ~+/-5 % on sigma/mu (ground rule 4: MC counts may be reduced where runtime
# demands, stated explicitly).
NRUN = 200
SEED = 0
SCHEME = "sobol"
TOPOS = ["MIR_S", "MIR_CS", "MIR_CW"]
DESIGNS = ["B_10u", "B_100n", "A_100n"]
MODES = {"mismatch": "mismatch", "procmm": "both"}     # result key -> driver --mode
K_PAIR = 3.0 / math.sqrt(2.0)
Vdd = 5.0


with open(os.path.join(HERE, "_geoms.json")) as f:
    GEOMS = json.load(f)


def mc_deck(name, topo):
    g = dict(GEOMS[name])
    path = os.path.join(ML.NETLISTS, f"mc_{name}_{topo}.cir")
    with open(path, "w", newline="\n") as f:
        f.write(ML.deck_mc(f"mc_{name}_{topo}", topo, g, g["Iin"], Vdd))
    return path


def job(args):
    name, topo, mode = args
    deck = os.path.join(ML.NETLISTS, f"mc_{name}_{topo}.cir")
    out = os.path.join(ML.RAW, f"mc_{name}_{topo}_{mode}.json")
    cmd = [sys.executable, DRIVER, "--deck", deck, "--mode", MODES[mode],
           "--analysis", "dc", "--n", str(NRUN), "--seed", str(SEED),
           "--scheme", SCHEME, "--out", out]
    p = subprocess.run(cmd, capture_output=True, text=True, timeout=3600)
    if p.returncode != 0:
        raise RuntimeError(f"mc_driver failed on {name} {topo} {mode}:\n{p.stdout}\n{p.stderr}")
    with open(out) as f:
        d = json.load(f)
    os.remove(out)
    return name, topo, mode, d


def pair(args):
    """Deterministic differential pair: returns (name, topo, gain at -k, 0, +k)."""
    name, topo = args
    g = dict(GEOMS[name])
    res = {}
    for k in (-K_PAIR, 0.0, K_PAIR):
        deck = ML.deck_mc(f"pair_{name}_{topo}", topo, g, g["Iin"], Vdd,
                          diff=True, mms=k)
        txt = ML.run(deck, f"pair_{name}_{topo}_{k:+.3f}")
        m = re.search(r"^i_mid\s*=\s*([-+0-9.eE]+)", txt, re.M)
        if not m:
            raise RuntimeError(f"pair {name} {topo} k={k}: no i_mid\n{txt[-2000:]}")
        res[k] = float(m.group(1)) / g["Iin"]
    for f in os.listdir(ML.RAW):
        if f.startswith(f"_pair_{name}_{topo}_"):
            os.remove(os.path.join(ML.RAW, f))
    return name, topo, res[-K_PAIR], res[0.0], res[K_PAIR]


def main():
    for n in DESIGNS:
        for t in TOPOS:
            mc_deck(n, t)
    jobs = [(n, t, m) for n in DESIGNS for t in TOPOS for m in MODES]
    print(f"MC: {len(jobs)} driver runs x {NRUN} samples "
          f"({len(DESIGNS)} designs x {len(TOPOS)} topo x {len(MODES)} modes), "
          f"seed {SEED}, scheme {SCHEME}")
    out = {}
    with ProcessPoolExecutor(max_workers=8) as ex:
        for name, topo, mode, d in ex.map(job, jobs):
            I = [v for v in d["measures"]["i_mid"]["values"] if v is not None]
            lam = [v for v in d["measures"]["lam_eff"]["values"] if v is not None]
            I = np.array(I); lam = np.array(lam)
            Iin = GEOMS[name]["Iin"]
            rec = dict(
                name=name, topo=topo, mode=mode, driver_mode=MODES[mode],
                nrun=int(len(I)), nfail=len(d["failed"]),
                anchor="Vout=Vdd/2",
                I_mid_mean=float(I.mean()), I_mid_std=float(I.std(ddof=1)),
                I_mid_sigma_mu=float(I.std(ddof=1)/I.mean()),
                gain_mean=float(I.mean()/Iin),
                lam_mean=float(lam.mean()), lam_std=float(lam.std(ddof=1)),
                I_runs=I.tolist(), lam_runs=lam.tolist())   # every run (data of record)
            out.setdefault(name, {}).setdefault(topo, {})[mode] = rec
        pairs = {}
        for name, topo, gm, g0, gp in ex.map(pair, [(n, t) for n in DESIGNS for t in TOPOS]):
            pairs.setdefault(name, {})[topo] = dict(
                k=K_PAIR, gain_minus=gm, gain_nom=g0, gain_plus=gp,
                shift_pct=100.0 * max(abs(gm - g0), abs(gp - g0)) / g0)
    with open(os.path.join(HERE, "mc_results.json"), "w") as f:
        json.dump(dict(nrun=NRUN, designs=DESIGNS, topos=TOPOS,
                       modes=list(MODES), driver_modes=MODES, vdd=Vdd,
                       anchor="Vout=Vdd/2", seed=SEED, scheme=SCHEME,
                       _provenance=dict(model_tag=ML.MODEL_TAG,
                                        ngspice_version=ML.ngspice_version(),
                                        nrun=NRUN, tool="tools/mc_driver.py"),
                       results=out, diff_pair=pairs), f)
    # report
    print("\n=== MC summary (sigma/mu of Iout@Vdd/2, and lambda spread) ===")
    print("%-8s %-7s %-9s %10s %10s %12s %10s %10s" % (
        "design", "topo", "mode", "gain", "sig/mu(%)", "lam sig", "3sig(%)", "pair(%)"))
    for name in DESIGNS:
        for topo in TOPOS:
            for mode in MODES:
                r = out[name][topo][mode]
                print("%-8s %-7s %-9s %10.4f %10.3f %12.2e %10.3f %10.3f" % (
                    name, topo, mode, r["gain_mean"], r["I_mid_sigma_mu"]*100,
                    r["lam_std"], 300*r["I_mid_sigma_mu"],
                    pairs[name][topo]["shift_pct"]))


if __name__ == "__main__":
    main()
