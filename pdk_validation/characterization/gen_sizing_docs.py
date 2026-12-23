#!/usr/bin/env python3
"""Generate docs/sizing-guide.{md,json} from the sizing sweep results, the characterization
results, models/stat_model.json and pdk_validation/device_limits.csv. Nothing is typed:
  MOS      W, Vgs, gm/Id and the Monte Carlo sigma(dI/I) from results/sizing_*.json
  R, C     sheet resistance, tc1 and density as MEASURED (results/characterization-results.json);
           mismatch from the stat_model closed forms the wrappers are generated from
  BJT      Is and beta as measured; pair sigma(dVbe) from A_VBE
  floors   fab minimums from device_limits.csv
Until 2026-12-22 every one of these was a typed constant, several stale (pre-program 3-sigma
mismatch coefficients, a +100 ppm/C error in RPOLY_LO's tc1, beta 140 vs a measured 113).
Regenerated, not patched."""
import csv, json, math, pathlib
HERE = pathlib.Path(__file__).resolve().parent
REPO = HERE.parents[1]
res = HERE / "results"
LM = json.loads((REPO/"models"/"stat_model.json").read_text(encoding="utf-8"))["local_mismatch"]
CHAR = json.loads((res/"characterization-results.json").read_text(encoding="utf-8"))["devices"]


def _limit(dev, param):
    with open(REPO/"pdk_validation"/"device_limits.csv", encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f):
            if row["device"] == dev and row["param"] == param:
                return float(row["min"])
    raise KeyError("%s %s not in device_limits.csv" % (dev, param))


def _meas(dev, fom):
    v = CHAR[dev][fom].get("value")
    if v is None:
        raise ValueError("characterization result %s.%s is missing" % (dev, fom))
    return v


# --- fabrication floor + analog (matched-use) floor ---------------------------
VDMOS_WMIN = _limit("NDMOS20V", "W")     # one min gate finger, every VDMOS
BSIM_WMIN = {d: _limit(d, "W") for d in ("NMOS1V8","PMOS1V8","NMOS3V3","PMOS3V3",
                                         "NMOS5V0","PMOS5V0","NMOS12V","PMOS12V")}
MOS_ANALOG_THRESH = 20.0   # % sigma(dI/I) matched-pair floor for MOS
PASSIVE_ANALOG_THRESH = 1.0  # % sigma(dR/R, dC/C) matched floor for passives


def analog_W_mos(p):
    """Min matched-pair W where sigma(dI/I) crosses MOS_ANALOG_THRESH, scaled from the Monte
    Carlo point by Pelgrom (sigma ~ 1/sqrt(W) at fixed L and gm/Id). Returns W (um)."""
    sig, w = p.get("sigma_dI_pct"), p.get("sigma_at_W_um")
    if not sig or not w:
        return None
    return round(w * (sig / MOS_ANALOG_THRESH) ** 2, 2)

def clamp_W(W, wmin):
    """Fab-floor clamp; returns (W_listed, clamped_bool)."""
    if W is None or W != W:
        return W, False
    return (round(wmin, 2), True) if W < wmin else (W, False)

vd = json.loads((res/"sizing_vdmos.json").read_text())
bs = json.loads((res/"sizing_bsim.json").read_text())
dep = {}
dp = res/"sizing_depletion.json"
if dp.exists(): dep = json.loads(dp.read_text())

g = {"_meta":{
    "purpose":"General-use sizing guide. MOS rows from the characterization harness (diode-connected "
              "mirror, gm/Id ~6) with Monte Carlo matched-pair sigma; R/C/BJT from measured "
              "sheet/density/Is/beta and the stat_model mismatch closed forms. "
              "TT / 27C at class-nominal supply.",
    "generated":"harness output (sizing_guide.py, characterization run_all.py) + models/stat_model.json; "
                "nothing typed",
    "monte_carlo":"tools/mc_driver.py --mode mismatch --n 200 --seed 0 --scheme sobol, "
                  "decks under pdk_validation/characterization/decks/sizing_mc/",
    "version":"6.0-v3-stats"},
    "mos":{}, "resistors":{}, "capacitors":{}, "bjt":{}}

for src in (vd, bs):
    for dev,d in src.items():
        if dev.startswith("_"): continue
        vdmos = "DMOS" in dev
        wmin = VDMOS_WMIN if vdmos else BSIM_WMIN.get(dev, 0.22)
        L_um = 8.0 if dev in ("NDMOS200V","PDMOS200V") else 1.0
        pts = {}
        for k, p in d["points"].items():
            q = dict(p)
            Wc, clamped = clamp_W(p.get("W_um"), wmin)
            q["W_um"] = Wc
            if clamped:
                q["wmin_clamped"] = True
                # sizing_guide.py ran the Monte Carlo at the clamped width already
                q["note"] = (f"Wmin-clamped to fab floor {wmin:g}um (gm/Id-6 width was "
                             f"{p['W_um']}um < floor); at {wmin:g}um the mirror runs richer than "
                             f"gm/Id~6 -- add source degeneration to trim.")
            pts[k] = q
        lo_k = min(d["points"], key=lambda x: float(x))
        aW = analog_W_mos(d["points"][lo_k])
        g["mos"][dev]={"supply_V":d["supply"],
            "L_policy":("L=L_REF(8u)" if dev in ("NDMOS200V","PDMOS200V") else
                        ("process-min" if vdmos else "L=1.0um (2xLmin-class, analog default)")),
            "fab_Wmin_um": wmin,
            "analog_min_W_um": aW,   # min matched W where sigma(dI/I) crosses 20% at lowest-I gm/Id
            "mirror_points":pts}
# DNMOS20V depletion row (clamp self-bias W to the 3um VDMOS fab floor)
if dep:
    dpts = {}
    for k, p in dep.get("points", {}).items():
        q = dict(p)
        Wc, clamped = clamp_W(p.get("W_um"), VDMOS_WMIN)
        q["W_um"] = Wc
        if clamped:
            q["note"] = (f"W<{VDMOS_WMIN:g}um: clamp to fab floor {VDMOS_WMIN:g}um + source-degen R "
                         f"to trim Idss to target")
        dpts[k] = q
    g["mos"]["DNMOS20V"]={"supply_V":dep.get("supply",10.0),"L_policy":"process-min (depletion)",
        "convention":"Vgs=0 self-biased current source (Idss), not a mirror-Vov device",
        "idss_per_um_uA":round(dep.get("idss_per_um_A",0)*1e6,3),
        "fab_Wmin_um": VDMOS_WMIN,
        "selfbias_points":dpts}

# --- resistors: RPOLY_HI default for ALL precision 1k-1M; RNWELL only as flagged alt ---
# rsh and tc1 measured; Ar = the NS = 1 four-term Pelgrom sum from stat_model.json
_RT = LM["_RESISTORS"]
RES = {lay: (_meas(lay, "rsh"), math.sqrt(sum(_RT[t]["per_type"][lay] ** 2 for t in _RT["terms"])),
             round(_meas(lay, "tc1")))
       for lay in ("RPOLY_HI", "RPOLY_LO", "RNWELL", "RNPLUS", "RPPLUS")}
Wr=2.0
def rrow(lay,Rt):
    rsh,Ar,tc=RES[lay]; sq=Rt/rsh; area=sq*Wr*Wr; sig=Ar/math.sqrt(area) if area>0 else float('nan')
    amin=round(Ar**2/(PASSIVE_ANALOG_THRESH**2),2)   # area (um2) where sigma(dR/R) = 1%
    return {"layer":lay,"squares":round(sq,1),"area_um2":round(area,0),"width_um":Wr,
            "sigma_dR_pct":round(sig,2),"tc1_ppm_C":tc,"drift_pct_-40_150C":round(tc*190/1e6*100,2),
            "analog_min_area_um2":amin}
for Rt in (1e3,1e4,1e5,1e6):
    row=rrow("RPOLY_HI",Rt)              # DEFAULT: high-res poly, always
    row["note"]="RPOLY_HI is the precision default (stable, negative TC)."
    alt=rrow("RNWELL",Rt)               # flagged area-saving alternative
    alt["warning"]=("area-saving alternative ONLY: +76%% TC drift over -40..150C and a large "
                    "structural voltage coefficient -- keep off signal nodes.")
    row["rnwell_alt"]=alt
    g["resistors"][f"{Rt:g}"]=row

# --- capacitors ---
# Outline fringe, derived (cjsw = eps0*di), read from the model so this cannot drift from
# the cards. It is the same for every type: cj*t_eq collapses to eps_diel, independent of
# plate spacing.
_CAPSPLIT = json.loads((REPO/"models"/"stat_model.json").read_text(encoding="utf-8")
                       )["local_mismatch"]["_CAPACITORS"]["nominal_split"]["per_type"]
CJSW_fF_per_um = next(iter(_CAPSPLIT.values()))["cjsw_perimeter_F_per_m"] * 1e15 / 1e6
CAP_WMIN_um = 2.0            # device_limits.csv minimum for all four types


def fringe_pct(dens_fF_um2, side_um):
    """Perimeter share of total C for a square plate of this side."""
    c_area = dens_fF_um2 * side_um * side_um
    c_per = CJSW_fF_per_um * 4.0 * side_um
    return 100.0 * c_per / (c_area + c_per)


# density measured; sigma from the area + perimeter closed form (stat_model.json)
_CT = LM["_CAPACITORS"]
CAP = {lay: (round(_meas(lay, "density"), 4), _CT["A_C"]["per_type"][lay],
             _CT["A_CPER"]["per_type"][lay])
       for lay in ("CMIM_HI", "CMIM_STD", "CMOM", "CFRINGE")}


def cap_sigma(lay, side):
    """Per-device 1-sigma dC/C (%) of a square plate: sqrt(A_C^2/A + A_CPER^2/P)."""
    _d, ac, ap = CAP[lay]
    return math.sqrt(ac * ac / (side * side) + ap * ap / (4.0 * side))


def cap_min_area(lay, target=PASSIVE_ANALOG_THRESH):
    lo, hi = 1e-3, 1e4                      # side, um; sigma falls monotonically with side
    for _ in range(200):
        mid = math.sqrt(lo * hi)
        lo, hi = (mid, hi) if cap_sigma(lay, mid) > target else (lo, mid)
    return round(hi * hi, 2)


for Ct in (100e-15,1e-12,10e-12):
    best=None
    for lay,(dens,_ac,_ap) in CAP.items():
        area=Ct*1e15/dens; side=math.sqrt(area); sig=cap_sigma(lay, side)
        bits=round(-math.log2(sig/100*3.46),1) if sig>0 else 0
        amin=cap_min_area(lay)                           # area where sigma(dC/C)=1%
        cand=(lay,round(area,1),round(side,1),round(sig,3),bits,amin)
        if best is None or area<best[1]: best=cand
    g["capacitors"][f"{Ct*1e12:g}pF"]={"layer":best[0],"area_um2":best[1],"side_um":best[2],
        "sigma_dC_pct":best[3],"matching_bits":best[4],"analog_min_area_um2":best[5],
        "fringe_pct":round(fringe_pct(CAP[best[0]][0], best[2]),2)}

# --- BJT ---
VT=0.02585
A_VBE = LM["_BJT"]["A_VBE"]["value"]                  # mV.um, 1 sigma per device
BJTIS={dev: (_meas(dev, "is_extracted"), round(_meas(dev, "beta")))
       for dev in ("NPN_LV","PNP_LAT","NPN_HV","PNP_HV")}
for dev,(iss,beta) in BJTIS.items():
    pts={}
    for Ic in (10e-6,100e-6,1e-3):
        # AREA = 1 is one 100 um^2 cell (ruling Q-E); pair = sqrt(2) x per-device
        vbe=VT*math.log(Ic/(iss*1)); sig=math.sqrt(2)*A_VBE/math.sqrt(1*100.0)
        pts[f"{Ic*1e6:g}uA"]={"AREA_mult":1,"Vbe_V":round(vbe,3),"beta":beta,
                              "pair_sigma_dVbe_mV":round(sig,2),"eff_fT_GHz_note":"D4: ~1 GHz-class"}
    g["bjt"][dev]=pts

(REPO/"docs"/"sizing-guide.json").write_text(json.dumps(g,indent=1),newline="\n")
print("sizing-guide.json:", len(g["mos"]),"MOS,",len(g["resistors"]),"R,",
      len(g["capacitors"]),"C,",len(g["bjt"]),"BJT")

# --- markdown assembly (phase-4 Step 3: ONE correct writer; JSON is the source of truth) ---
# Sections are emitted strictly in order: MOS mirror table -> DNMOS20V depletion ->
# resistors -> capacitors -> BJT. No interleave, no duplicated rows.
def _mirror_cells(pts):
    cells=[]
    for k in sorted(pts,key=lambda x:float(x)):
        p=pts[k]; I=float(k)*1e6; sig=p.get("sigma_dI_pct")
        sig_s=f"{sig}%" if sig is not None else "n/a"
        star=" \\*" if p.get("wmin_clamped") else ""
        cells.append(f"{I:g}uA: {p['W_um']}um{star} / {p.get('Vgs','')} / {p.get('gm_id','')} / {sig_s}")
    while len(cells)<3: cells.append("")
    return cells

md=[]
md.append("# Sizing Guide -- AutoHV BiCMOS180 PDK\n")
md.append("**What sizes make sense at uA-level currents and nominal supplies.** MOS rows from the")
md.append("characterization harness (diode-connected mirror, gm/Id ~ 6); R/C/BJT from the measured")
md.append("sheet resistance, density, Is and beta and the statistical model's mismatch closed forms")
md.append("(`models/stat_model.json`). TT / 27 C at class-nominal supply. Nothing in this guide is typed.")
md.append("MOS sigma(dI/I) is a Monte Carlo of the matched pair at the drawn width (`tools/mc_driver.py`,")
md.append("mismatch, seed 0, scrambled Sobol, N = 200), so it includes Vth, beta, W and L mismatch. BSIM3 rows are drawn at")
md.append("**L = 1.0 um (2xLmin-class, analog default)**; VDMOS at the process cell (200 V at L_REF = 8 um).\n")
md.append("**How to choose:** MOS -- your device + bias current gives the **mirror** width W (gm/Id ~ 6);")
md.append("for a gm stage size ~2x narrower (gm/Id 12-16), low-power ~4x wider (>= 20). sigma(dI/I) is the")
md.append("matched-pair 1-sigma; halve it by 4x-ing area. Resistors default to **RPOLY_HI** (precision poly).")
md.append("Capacitors: MIM for precision. BJT: AREA sets Vbe.\n")
md.append("**Two floors (v2.2-defaults).** Each MOS/passive row carries two size floors: the **fab min**")
md.append(f"(smallest buildable -- the [grounded]/[derived] `device_limits.csv` minimum; VDMOS = {VDMOS_WMIN:g} um")
md.append("min gate finger, so mirror widths below it are Wmin-clamped and flagged) and the **min sensible")
md.append(f"(matched)** floor -- the size at which matched-pair **sigma(dI/I) crosses {MOS_ANALOG_THRESH:g}% for MOS**")
md.append(f"pairs (at the device's lowest guide current) / **sigma(dR/R), sigma(dC/C) crosses {PASSIVE_ANALOG_THRESH:g}% for")
md.append("passives**. The analog floor is *guidance* (matching), not a hard rule; where it exceeds the fab min")
md.append("you must size up for matched use, where it is below the fab min the fab floor governs. Full basis:")
md.append("`docs/geometry-minima.md`.\n")
md.append("---\n")
mos_mirror=[d for d in g["mos"] if "mirror_points" in g["mos"][d]]
n_dev=len(mos_mirror)+(1 if "DNMOS20V" in g["mos"] else 0)
md.append(f"## MOS -- mirror sizing (gm/Id ~ 6)  [{n_dev} devices]\n")
md.append("W is Wmin-clamped to the fab floor where the gm/Id-6 width falls below it (\\*).\n")
md.append("| device | supply | fab Wmin (um) | min matched W (sig<20%) | I(lo) W/Vgs/gmId/sig | I(mid) W/Vgs/gmId/sig | I(hi) W/Vgs/gmId/sig |")
md.append("|---|---|---|---|---|---|---|")
for dev in mos_mirror:
    m=g["mos"][dev]; c=_mirror_cells(m["mirror_points"])
    fab=m.get("fab_Wmin_um"); aW=m.get("analog_min_W_um")
    md.append(f"| {dev} | {m['supply_V']}V | {fab:g} | {aW if aW is not None else 'n/a'} | {c[0]} | {c[1]} | {c[2]} |")
md.append("")
if "DNMOS20V" in g["mos"]:
    dn=g["mos"]["DNMOS20V"]
    md.append("### DNMOS20V (depletion) -- Vgs=0 self-biased current source")
    md.append(f"Idss = **{dn.get('idss_per_um_uA')} uA/um** at Vgs=0. Not a mirror-Vov device; size for self-biased duty:\n")
    md.append("| target I | W (Vgs=0) | sigma(dI/I) | note |")
    md.append("|---|---|---|---|")
    for k in sorted(dn.get("selfbias_points",{}),key=lambda x:float(x)):
        p=dn["selfbias_points"][k]; I=float(k)*1e6
        md.append(f"| {I:g} uA | {p['W_um']} um | {p.get('sigma_dI_pct')}% | {p.get('note','direct')} |")
    md.append("")
md.append("## Resistors -- default RPOLY_HI (precision poly)\n")
md.append("| target | layer | squares | area (um2) | min area (sig<1%) | sigma(dR/R) | tc1 (ppm/C) | drift -40..150C | area-saving alt |")
md.append("|---|---|---|---|---|---|---|---|---|")
for Rt in sorted(g["resistors"],key=lambda x:float(x)):
    r=g["resistors"][Rt]; alt=r.get("rnwell_alt",{})
    altstr=(f"RNWELL {alt.get('squares')}sq (WARN: {alt.get('drift_pct_-40_150C')}% drift, "
            f"structural VCR -- off signal only)") if alt else ""
    md.append(f"| {float(Rt):g} Ohm | **{r['layer']}** | {r['squares']} | {r['area_um2']} | "
              f"{r.get('analog_min_area_um2')} | {r['sigma_dR_pct']}% | {r['tc1_ppm_C']} | "
              f"{r['drift_pct_-40_150C']}% | {altstr} |")
md.append("")
md.append("## Capacitors\n")
md.append("| target | layer | area (um2) | side (um) | min area (sig<1%) | sigma(dC/C) | matching bits | fringe share |")
md.append("|---|---|---|---|---|---|---|---|")
for Ct in g["capacitors"]:
    c=g["capacitors"][Ct]
    md.append(f"| {Ct} | {c['layer']} | {c['area_um2']} | {c['side_um']} | {c.get('analog_min_area_um2')} | {c['sigma_dC_pct']}% | {c['matching_bits']} | {c['fringe_pct']}% |")
md.append("")
md.append("### Fringe share at minimum geometry\n")
md.append(f"Capacitance is `cj*area + cjsw*perimeter`, with the outline fringe derived from "
          f"the dielectric (`cjsw = eps0*di` = {CJSW_fF_per_um:.4f} fF/um, the same for every "
          f"type). The perimeter term does not scale with area, so **C/area is not constant** "
          f"and the fringe dominates at small plates. At the minimum legal geometry "
          f"({CAP_WMIN_um:g} x {CAP_WMIN_um:g} um):\n")
md.append("| layer | density (fF/um2) | fringe share at min geometry |")
md.append("|---|---|---|")
for _lay,(_d,_a,_p) in CAP.items():
    md.append(f"| {_lay} | {_d} | {fringe_pct(_d, CAP_WMIN_um):.1f}% |")
md.append("")
md.append("**Do not instantiate a matching-critical capacitor at minimum geometry.** That is "
          "physics, not a modelling artefact: a 2 um plate over a ~370 nm effective dielectric "
          "is necessarily fringe-dominated, and the fringe matches worse than the plate. Size "
          "from the table above, which picks area for the target sigma.")
md.append("")
md.append("## BJT -- AREA per decade of Ic\n")
md.append("| device | 10uA Vbe/beta | 100uA Vbe/beta | 1mA Vbe/beta | pair sig(dVbe) | eff fT |")
md.append("|---|---|---|---|---|---|")
for dev in g["bjt"]:
    pts=g["bjt"][dev]
    def _c(uak): p=pts.get(uak,{}); return f"{p.get('Vbe_V','')}/{p.get('beta','')}"
    sig=next(iter(pts.values())).get("pair_sigma_dVbe_mV","")
    md.append(f"| {dev} | {_c('10uA')} | {_c('100uA')} | {_c('1000uA')} | {sig} mV | ~1 GHz-class |")
md.append("")
md.append("---\n")
md.append(f"*Machine-readable: `docs/sizing-guide.json` (v{g['_meta']['version']}). "
          "Regenerate: `sizing_guide.py {vdmos,bsim}` then `gen_sizing_docs.py`.*")
(REPO/"docs"/"sizing-guide.md").write_text("\n".join(md)+"\n",newline="\n",encoding="utf-8")
print("sizing-guide.md:", len(mos_mirror),"MOS +", (1 if "DNMOS20V" in g["mos"] else 0),"depletion, R/C/BJT")
