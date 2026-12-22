#!/usr/bin/env python3
"""
run_mc.py -- Monte Carlo (brief 5), nominal PVT (TT/5.0V/27C):
  * mismatch : MM_ON=1  (local device-to-device Vth/W/L mismatch --
               the delvto series-shift mechanism inside each PMOS5V0 subckt)

The `procmm` mode (global process + local mismatch) ran native PROC_ON=1, which drew
each process variable once per USE rather than once per die; it is retired
(docs/DECISIONS.md D-2026-12-21-2). Process MC on these mirrors moves to
tools/mc_driver.py --mode both when the results regenerate (Phase 7).

>=500 runs each, on the full V_out grid.  Per run we extract I_out(1.2V) and the
in-band lambda_eff (brief 6.9).  A mirror is a ratio, so global process should
largely cancel -> mismatch dominates.

Reproducible: run k uses `set rndseed=k`.
"""
import json, os, itertools, subprocess
from concurrent.futures import ProcessPoolExecutor
import numpy as np
import mirror_lib as ML
import analysis as AN

HERE = os.path.dirname(os.path.abspath(__file__))
# Reduced 500 -> 200 for the v2.1-circuits re-run (ground rule 4: MC counts may be
# reduced where runtime demands, stated explicitly). 200 gives ~+/-5% on sigma/mu --
# ample to confirm the pre-registered ~x2.4 mismatch widening on the 50 V pair.
NRUN = 200
TOPOS = ["MIR_S", "MIR_CS", "MIR_CW"]
DESIGNS = ["B_10u", "B_100n", "A_100n"]
MODES = {"mismatch": 1}
Vdd = 5.0

with open(os.path.join(HERE, "_geoms.json")) as f:
    GEOMS = json.load(f)


def job(args):
    name, topo, mode, k = args
    g = dict(GEOMS[name]); Iin = g["Iin"]
    mm = MODES[mode]
    tag = f"mc_{name}_{topo}_{mode}_{k}"
    outf = os.path.join(ML.RAW, f"{tag}.dat")
    # build a dc deck but inject the rndseed into its .control block
    deck, outf = ML.deck_dc(tag, topo, g, Iin, Vdd, 0.0, Vdd, 0.1,
                            case=0, mm=mm, temp=27, outfile=outf)
    deck = deck.replace(".control\n", f".control\nset rndseed={k}\n", 1)
    dpath = os.path.join(ML.RAW, f"_{tag}.cir")
    with open(dpath, "w") as f:
        f.write(deck)
    subprocess.run([ML.NGSPICE, "-b", dpath], cwd=ML.RAW, capture_output=True,
                   text=True, timeout=600)
    v, i = ML.read_wrdata(outf)
    m = AN.band_metrics(v, i, Vdd, Iin)
    os.remove(outf); os.remove(dpath)
    return (name, topo, mode, m["I_at_vddhalf"], m["lambda_eff"])


def main():
    jobs = [(n, t, mode, k)
            for n in DESIGNS for t in TOPOS for mode in MODES
            for k in range(1, NRUN+1)]
    print(f"MC: {len(jobs)} runs "
          f"({len(DESIGNS)} designs x {len(TOPOS)} topo x {len(MODES)} modes x {NRUN})")
    acc = {}
    with ProcessPoolExecutor(max_workers=8) as ex:
        for n, res in enumerate(ex.map(job, jobs, chunksize=25), 1):
            name, topo, mode, imid, lam = res
            acc.setdefault((name, topo, mode), {"I": [], "lam": []})
            acc[(name, topo, mode)]["I"].append(imid)
            acc[(name, topo, mode)]["lam"].append(lam)
            if n % 2000 == 0:
                print(f"  {n}/{len(jobs)}")
    out = {}
    for (name, topo, mode), v in acc.items():
        I = np.array(v["I"]); lam = np.array(v["lam"])
        Iin = GEOMS[name]["Iin"]
        rec = dict(
            name=name, topo=topo, mode=mode, nrun=len(I),
            anchor="Vout=Vdd/2",
            I_mid_mean=float(I.mean()), I_mid_std=float(I.std(ddof=1)),
            I_mid_sigma_mu=float(I.std(ddof=1)/I.mean()),
            gain_mean=float(I.mean()/Iin),
            lam_mean=float(lam.mean()), lam_std=float(lam.std(ddof=1)),
            I_runs=I.tolist(), lam_runs=lam.tolist())   # every run (data of record)
        out.setdefault(name, {}).setdefault(topo, {})[mode] = rec
    with open(os.path.join(HERE, "mc_results.json"), "w") as f:
        json.dump(dict(nrun=NRUN, designs=DESIGNS, topos=TOPOS,
                       modes=list(MODES), vdd=Vdd, anchor="Vout=Vdd/2",
                       _provenance=dict(model_tag=ML.MODEL_TAG,
                                        ngspice_version=ML.ngspice_version(), nrun=NRUN),
                       results=out), f)
    # report
    print("\n=== MC summary (sigma/mu of Iout@Vdd/2, and lambda spread) ===")
    print("%-14s %-7s %-9s %10s %10s %12s"%("design","topo","mode","gain","sig/mu(%)","lam sig"))
    for name in DESIGNS:
        for topo in TOPOS:
            for mode in MODES:
                r = out[name][topo][mode]
                print("%-14s %-7s %-9s %10.4f %10.3f %12.2e"%(
                    name, topo, mode, r["gain_mean"], r["I_mid_sigma_mu"]*100,
                    r["lam_std"]))

if __name__ == "__main__":
    main()
