#!/usr/bin/env python3
"""
run_sb_check.py -- the self-biased wide-swing cross-check behind MIRROR_CHAR §9.

The primary MIR_CW decks bias the cascode gate from an IDEAL Vdd-referenced source (an
instrument, calibrated per design). This builds the same B_10u mirror with the bias made
by a W/4 diode branch (mirror_lib.build_core "MIR_CW_SB", no ideal source) and compares
the band metrics at nominal (TT / 5.0 V / 27 C). Writes sb_check.json.

Added 2026-12-22: the report quoted this comparison ("gain 1.001, V_out,max 4.50 V") with
no script or data file behind it.
"""
import json, os
import mirror_lib as ML
import analysis as AN

HERE = os.path.dirname(os.path.abspath(__file__))
NAME, Vdd = "B_10u", 5.0


def main():
    g = dict(json.load(open(os.path.join(HERE, "_geoms.json")))[NAME])
    out = {}
    for topo in ("MIR_CW", "MIR_CW_SB"):
        wr = os.path.join(ML.RAW, f"sb_{topo}.dat")
        deck, wr = ML.deck_dc(f"sb_{NAME}_{topo}", topo, g, g["Iin"], Vdd, 0.0, Vdd, 0.01,
                              case=0, temp=27, outfile=wr)
        with open(os.path.join(ML.NETLISTS, f"sb_{NAME}_{topo}.cir"), "w", newline="\n") as f:
            f.write(deck)
        ML.run(deck, f"sb_{topo}")
        v, i = ML.read_wrdata(wr)
        os.remove(wr)
        m = AN.band_metrics(v, i, Vdd, g["Iin"])
        out[topo] = {k: m[k] for k in ("gain_vddhalf", "lambda_eff", "vmax_1pct", "vmax_0p1pct")}
    out["_provenance"] = dict(model_tag=ML.MODEL_TAG, ngspice_version=ML.ngspice_version(),
                              design=NAME, vdd=Vdd, corner="TT", temp_C=27)
    with open(os.path.join(HERE, "sb_check.json"), "w") as f:
        json.dump(out, f, indent=2)
    for t in ("MIR_CW", "MIR_CW_SB"):
        r = out[t]
        print(f"{t:10s} gain {r['gain_vddhalf']:.4f}  lambda {r['lambda_eff']:.2e}  "
              f"Vout,max(1%) {r['vmax_1pct']:.2f} V")


if __name__ == "__main__":
    main()
