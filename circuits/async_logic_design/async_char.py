"""Re-characterize the async logic cells on the current models WITHOUT re-sizing them.

async_run.py sizes and characterizes in one pass; running it again would re-derive every
width (V_M centring and the Cin budget) on the new models, which is a redesign. This
driver keeps the sizing record in results.json (R, Rideal, cap_limited, W, and each
domain's _meta) and re-measures, on those widths: the input-pin caps, V_M across PVT,
rise/fall across PVT and the area. cells.lib is written from the same widths by
async_lib.cell_netlist, so the library is the netlist characterized here.

Writes results.json (provenance: model_tag = the models simulated, sized_on = the models
the widths were derived on). Then run report.py and summary.py.
"""
import json
import sys

import async_lib as A
import async_run as R

CELLS = R.CELLS


def main(domains=("1v8", "3v3", "5v0")):
    path = A.os.path.join(A.WORK, "results.json")
    with open(path, encoding="utf-8") as f:
        old = json.load(f)
    prov_old = old.get("_provenance", {})
    sized_on = prov_old.get("sized_on", prov_old.get("model_tag"))
    out = {}
    for dkey in domains:
        dom = A.DOMAINS[dkey]
        out[dkey] = {"_meta": old[dkey]["_meta"]}          # sizing record, unchanged
        for cell in CELLS:
            s = old[dkey][cell]
            W = s["W"]
            caps, cmax = R.measure_caps(cell, dom, W)
            ch = R.characterize(cell, dom, W)
            ar = R.area(cell, dom, W)
            out[dkey][cell] = dict(R=s.get("R"), Rideal=s.get("Rideal"),
                                   cap_limited=s.get("cap_limited", False), W=W, caps=caps,
                                   area=ar, vm=ch["vm"], trise=ch["trise"],
                                   tfall=ch["tfall"])
            vmrep = next(iter(ch["vm"].values()))
            vmtxt = (f"{vmrep['min']/dom['vdd']:.2f}-{vmrep['max']/dom['vdd']:.2f}Vdd"
                     if vmrep else "n/a")
            tr = ch["trise"]["max"] * 1e12 if ch["trise"] else float("nan")
            tf = ch["tfall"]["max"] * 1e12 if ch["tfall"] else float("nan")
            print(f"[{dkey}] {cell:6s} Cin<={cmax:.2f}fF VM/Vdd={vmtxt} "
                  f"tr<={tr:.0f}ps tf<={tf:.0f}ps", flush=True)
    out["_provenance"] = dict(prov_old, model_tag=A.MODEL_TAG,
                              ngspice_version=A.ngspice_version(), sized_on=sized_on)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        json.dump(out, f, indent=1, default=str)
    print("saved results.json  [model=%s sized_on=%s]" % (A.MODEL_TAG, sized_on))


if __name__ == "__main__":
    main(tuple(sys.argv[1].split(",")) if len(sys.argv) > 1 else ("1v8", "3v3", "5v0"))
