#!/usr/bin/env python3
"""Phase-3 sizing guide generator.

For each MOS/VDMOS device: sweep width at a set of target currents, find the width
that lands three operating targets (mirror gm/Id 5-8, gm-stage 12-16, low-power >=20),
and report Vov, gm/Id, Vdsat, and matched-pair sigma(dI/I) at the mirror size.
Runs at TT. Writes results/sizing_{bsim,vdmos,depletion}.json; gen_sizing_docs.py then
emits docs/sizing-guide.{md,json}.

sigma(dI/I) is a Monte Carlo through tools/mc_driver.py (mismatch mode, seed 0, scrambled
Sobol, N = 200; brief v3 S9), on a committed deck under decks/sizing_mc/. It replaced an
analytic Vth-only estimate built on typed pre-program 3-sigma coefficients (2026-12-22):
those were up to 2x off the current model, and the estimate ignored beta mismatch.

Generated from harness output, not typed. Uses char_lib for ngspice invocation.
"""
from __future__ import annotations
import sys, math, json, statistics
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import char_lib as cl

VT = cl.K_B * 300.15 / cl.Q

MC_N = 200


def wmin_of(dev):
    """Drawn minimum W (um) from pdk_validation/device_limits.csv."""
    import csv
    with open(HERE.parents[0] / "device_limits.csv", encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f):
            if row["device"] == dev and row["param"] == "W":
                return float(row["min"])
    raise KeyError("no W row for %s in device_limits.csv" % dev)

# device: (name, kind, vto_sign, rated_supply, L policy, ports)
# VDMOS: diode-connected mirror at Ibias, sweep W. BSIM3: same.
VDMOS = ["NDMOS20V","NDMOS40V","NDMOS60V","NDMOS80V","NDMOS120V","NDMOS200V",
         "PDMOS20V","PDMOS40V","PDMOS60V","PDMOS80V","PDMOS120V","PDMOS200V"]
BSIM = ["NMOS1V8","PMOS1V8","NMOS3V3","PMOS3V3","NMOS5V0","PMOS5V0","NMOS12V","PMOS12V"]
SUPPLY = {"1V8":1.8,"3V3":3.3,"5V0":5.0,"12V":12.0}
def supply_of(n):
    """Class-nominal supply from the device name's voltage suffix. It used to match
    endswith("18"/"33"/...), which no name has matched since the 2026-09 rename, so
    every BSIM3 device fell through to a 5.0 V default (NMOS1V8 at 5 V)."""
    for k,v in SUPPLY.items():
        if n.endswith(k): return v
    raise KeyError("no voltage class in device name %s" % n)
def is_p(n): return n.startswith("P")

def vdmos_supply(n):  # HV rail ~ class-nominal; use a safe operating rail
    return 10.0

def measure_point(dev, W, Ibias, vdmos, supply, case=0):
    """Diode-connected device at Ibias; return Vgs, gm, gmid, vdsat proxy, Vov."""
    pol = -1 if is_p(dev) else 1
    L = "L=8u" if dev in ("NDMOS200V","PDMOS200V") else ""
    if vdmos:
        inst = f"X1 dg dg s {dev} W={W:g}u {L}"
        rail = supply
    else:
        Lval = "1u"
        inst = f"X1 dg dg 0 0 {dev} W={W:g}u L={Lval}"
        rail = supply
    src = "s" if vdmos else None
    ib = f"Ib 0 dg {Ibias:g}" if not is_p(dev) else f"Ib dg 0 {Ibias:g}"
    d = cl.header(f"sizing {dev} W={W} I={Ibias}", instruments="Ib ideal current bias",
                  case=case)
    d += ib + "\n"
    if vdmos: d += "Vs s 0 0\n"
    d += inst + "\n"
    d += (".control\nset noaskquit\nop\n"
          "print v(dg)\n"
          "print @m.x1.m0[gm]\n"
          ".endc\n.end\n")
    out,_ = cl.run_deck(d, f"sz_{dev}_W{W:g}_I{Ibias:g}", "sizing")
    vgs = abs(cl.parse_prints(out).get("v(dg)", float("nan")))
    gm = abs(cl.parse_prints(out).get("@m.x1.m0[gm]", float("nan")))
    gmid = gm/Ibias if Ibias>0 else float("nan")
    return vgs, gm, gmid

def find_width(dev, Ibias, vdmos, supply, gmid_target, wlo=1, whi=4000):
    """Bisect width so gm/Id ~ gmid_target."""
    best=None
    for _ in range(9):
        W=math.sqrt(wlo*whi)
        vgs,gm,gmid = measure_point(dev,W,Ibias,vdmos,supply)
        if math.isnan(gmid): return None
        best=(W,vgs,gm,gmid)
        # higher W -> higher gm/Id (weaker inversion). want gmid_target.
        if gmid < gmid_target: wlo=W        # too strong -> widen
        else: whi=W
        if abs(gmid-gmid_target)/gmid_target < 0.08: break
    return best

def _pair_sigma(deck, name, n=MC_N):
    """sigma((I1-I2)/mean) in percent from a driver MC of a deck probing i1, i2."""
    r = cl.driver_mc(deck, {"i1": "abs(i(Vd1))", "i2": "abs(i(Vd2))"}, name, n,
                     subdir="sizing_mc")
    if r.degenerate or r.n < 10:
        return float("nan")
    d = [(x["i1"] - x["i2"]) / ((x["i1"] + x["i2"]) / 2) for x in r.samples]
    return statistics.stdev(d) * 100


def mc_sigma_di(dev, W, Ibias, vdmos, supply, n=MC_N):
    """Matched-pair sigma(dI/I) %: a diode-connected reference X0 at Ibias sets Vgs for two
    identical devices X1, X2 at Vds = supply; every instance draws its own mismatch."""
    L = "L=8u" if dev in ("NDMOS200V","PDMOS200V") else ("L=1u" if not vdmos else "")
    sg = -1 if is_p(dev) else 1
    d = cl.header(f"sizing MC {dev} W={W:g}u I={Ibias:g}",
                  instruments="Ib ideal reference current, Vd1/Vd2 ideal drain sources")
    d += (f"Ib 0 dg {Ibias:g}\n" if not is_p(dev) else f"Ib dg 0 {Ibias:g}\n")
    d += f"Vd1 d1 0 {sg*supply:g}\nVd2 d2 0 {sg*supply:g}\n"
    if vdmos:
        d += (f"X0 dg dg 0 {dev} W={W:g}u {L}\n"
              f"X1 d1 dg 0 {dev} W={W:g}u {L}\nX2 d2 dg 0 {dev} W={W:g}u {L}\n")
    else:
        d += (f"X0 dg dg 0 0 {dev} W={W:g}u {L}\n"
              f"X1 d1 dg 0 0 {dev} W={W:g}u {L}\nX2 d2 dg 0 0 {dev} W={W:g}u {L}\n")
    return _pair_sigma(d, f"mcsz_{dev}_I{Ibias:g}", n)


def mc_sigma_selfbias(dev, W, supply, n=MC_N):
    """Depletion pair at Vgs = 0 (gate tied to source), Vds = supply: sigma(dI/I) %."""
    d = cl.header(f"sizing MC {dev} self-bias W={W:g}u",
                  instruments="Vd1/Vd2 ideal drain sources; gates at source")
    d += (f"Vd1 d1 0 {supply:g}\nVd2 d2 0 {supply:g}\n"
          f"X1 d1 0 0 {dev} W={W:g}u\nX2 d2 0 0 {dev} W={W:g}u\n")
    return _pair_sigma(d, f"mcsz_{dev}_selfbias_W{W:g}", n)

def measure_idss(dev, W, supply):
    """Depletion device (DNMOS20V, vto<0): Idss per um at Vgs=0."""
    d=cl.header(f"idss {dev} W={W}",instruments="Vd drain, Vg=0")
    d+=f"Vd d 0 {supply}\nVg g 0 0\nVs s 0 0\nX1 d g s {dev} W={W:g}u\n"
    d+=".control\nset noaskquit\nop\nprint abs(i(Vd))\n.endc\n.end\n"
    out,_=cl.run_deck(d,f"idss_{dev}_W{W:g}","sizing")
    return 0.0, abs(cl.parse_prints(out).get("abs(i(vd))",float("nan")) or float("nan"))

def run_depletion(dev="DNMOS20V", supply=10.0):
    """DNMOS20V: Idss/um at Vgs=0, and W for 1/10/100 uA self-biased current-source."""
    _,idss1=measure_idss(dev,10.0,supply)         # 10um reference
    idss_per_um=idss1/10.0 if idss1==idss1 else float("nan")
    rows={"supply":supply,"vdmos":True,"idss_per_um_A":idss_per_um,"points":{}}
    WMIN=wmin_of(dev)   # VDMOS fab min gate finger (device_limits [grounded])
    for I in (1e-6,10e-6,100e-6):
        W=I/idss_per_um if idss_per_um and idss_per_um>0 else float("nan")   # self-biased at Vgs=0
        wr = round(W,3) if (W==W and W<1) else (round(W,1) if W==W else None)
        # sigma at the width actually drawn: below the 3 um fab floor it is drawn at 3 um
        sig = mc_sigma_selfbias(dev, max(W, WMIN), supply) if W==W else float("nan")
        note=None
        if W==W and W<WMIN:
            note=f"W<{WMIN:g}um drawn-min: use W={WMIN:g}um + source-degen R to trim Idss to target"
        rows["points"][f"{I:g}"]={"W_um":wr,
            "Vgs":0.0,"gm_id":None,"sigma_dI_pct":round(sig,2) if sig==sig else None,
            **({"note":note} if note else {})}
        print(f"  {dev:9s} I={I*1e6:6.1f}uA (Vgs=0 self-bias)  W={W:7.1f}um  Idss/um={idss_per_um*1e6:.3f}uA/um")
    return rows

def run(devs, vdmos, currents):
    rows={}
    for dev in devs:
        sup = vdmos_supply(dev) if vdmos else supply_of(dev)
        rows[dev]={"supply":sup,"vdmos":vdmos,"points":{}}
        for I in currents:
            m=find_width(dev,I,vdmos,sup,gmid_target=6.0)   # mirror target
            if not m: continue
            W,vgs,gm,gmid=m
            # MC at the width that is drawn: the fab floor if gm/Id ~ 6 lands below it
            Wd=max(W,wmin_of(dev))
            sig=mc_sigma_di(dev,Wd,I,vdmos,sup)
            rows[dev]["points"][f"{I:g}"]={
                "W_um":round(W,1),"Vgs":round(vgs,3),"gm_id":round(gmid,2),
                "sigma_dI_pct":round(sig,2) if sig and not math.isnan(sig) else None,
                "sigma_at_W_um":round(Wd,2)}
            print(f"  {dev:9s} I={I*1e6:7.1f}uA  W={W:7.1f}um  Vgs={vgs:.3f}  gm/Id={gmid:.2f}"
                  + (f"  sig(dI/I)={sig:.1f}%" if sig else ""))
    return rows

if __name__=="__main__":
    which = sys.argv[1] if len(sys.argv)>1 else "vdmos"
    if which=="vdmos":
        print("VDMOS sizing (mirror target gm/Id~6):")
        r=run(VDMOS, True, [10e-6,100e-6,1e-3])
    elif which=="depletion":
        print("DNMOS20V depletion (Vgs=0 self-biased current source):")
        r=run_depletion("DNMOS20V")
    else:
        print("BSIM3 sizing:")
        r=run(BSIM, False, [1e-6,10e-6,100e-6])
    out=HERE/"results"/f"sizing_{which}.json"
    out.write_text(json.dumps(r,indent=1), encoding="utf-8", newline="\n")
    print("->",out)
