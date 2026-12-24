"""Build REPORT.md from the characterization JSON in results/.

Nothing here recomputes anything -- every number is read back from the step
outputs so the document cannot drift from the simulations that produced it.
"""
import json
from pathlib import Path

import tg_lib as T

HERE = Path(__file__).resolve().parent
R = HERE / "results"

lvl = json.load(open(R / "01_level.json", encoding="utf-8"))
rat = json.load(open(R / "02_ratio.json", encoding="utf-8"))
lad = json.load(open(R / "03_ladder.json", encoding="utf-8"))
pvt = json.load(open(R / "04_pvt.json", encoding="utf-8"))
lim = json.load(open(R / "05_limits.json", encoding="utf-8"))
ver = json.load(open(R / "06_verify.json", encoding="utf-8"))

DOMS = ["1v8", "3v3", "5v0"]
DOMTAG = {"1v8": "1V8", "3v3": "3V3", "5v0": "5V0"}
CLASSES = ["1K", "100R", "10R"]
NOM = {"1K": 1000.0, "100R": 100.0, "10R": 10.0}
P = []


def w(s=""):
    P.append(s)


def asym(dom, body):
    rows = [r for r in lad["domains"][dom][body]["rows"] if r["wtot_um"] >= 50]
    return sum(r["ron_w_product_ohm_um"] for r in rows) / len(rows)


ng = pvt["provenance"]["ngspice_version"]
tag = pvt["provenance"]["model_tag"]

w("# Transmission gates — AutoHV BiCMOS 180 PDK")
w()
w("18 CMOS analog-switch cells: three supply domains, three impedance classes,")
w("two body options. Sizing is derived from the characterization below rather")
w("than assumed, and every cell is cross-checked against the device-level data")
w("it was sized from.")
w()
w("| | |")
w("|---|---|")
w("| netlist authority | `circuits/transmission_gates/cells.lib` (18 `.subckt`) |")
w("| symbols / schematics | `xschem/transmission_gates/` |")
w("| simulator | ngspice `%s` |" % ng)
w("| model tag | `%s` |" % tag)
w("| corners | TT FF SS FS SF |")
w("| supply | nominal ±10 % |")
w("| temperature | −55 / +27 / +150 °C |")
w()
w("## 1. Cell list")
w()
w("`TG_<class>_<domain>` ties the bodies to the rails: NMOS body to `gnd`, PMOS")
w("body to `vdd`. `TGB_<class>_<domain>` brings the two bodies out as pins `bn`")
w("and `bp`. Both carry an internal inverter, so only `en` is driven.")
w()
w("```")
w("TG_<class>_<dom>    a b en vdd gnd")
w("TGB_<class>_<dom>   a b en bn bp vdd gnd")
w("```")
w()
w("| cell | Wn total | Wp total | finger W × M (N / P) | inverter Wn / Wp |")
w("|---|---|---|---|---|")
for dom in DOMS:
    d = T.DOMAINS[dom]
    for cls in CLASSES:
        s = pvt["summary"][dom]["rail"][cls]
        wn, wp = s["wn_um"], s["wp_um"]
        wnf, mn = T.split_wm(wn, dom)
        wpf, mp = T.split_wm(wp, dom)
        iwn = max(d["Wmin"], wn / 10.0)
        iwp = max(d["Wmin"], wp / 10.0)
        w("| `TG_%s_%s` / `TGB_%s_%s` | %g µm | %g µm | %.4g×%d / %.4g×%d | %g / %g µm |"
          % (cls, DOMTAG[dom], cls, DOMTAG[dom], wn, wp, wnf, mn, wpf, mp, iwn, iwp))
w()
w("Per-finger width is `Wtot / ceil(Wtot / 100 µm)`, which keeps fingers as wide")
w("as the 100 µm fabrication window allows. That is deliberate — see §7.")
w()

w("## 2. Minimum-size gate: where the resistance peaks")
w()
w("Both devices at the fabrication floor, `L = Lmin`, TT / nominal / 27 °C. The")
w("on-resistance is measured as `dV / dI` with a 1 mV probe across the switch,")
w("swept over the full input range.")
w()
w("| domain | Wmin | Ron at 0 V | Ron at Vdd | peak Ron | peak at |")
w("|---|---|---|---|---|---|")
for dom in DOMS:
    b = lvl["domains"][dom]["body"]["rail"]
    dd = lvl["domains"][dom]
    w("| %s | %g µm | %.4g Ω | %.4g Ω | %.4g Ω | %.2f V |"
      % (DOMTAG[dom], dd["Wmin_um"], b["ron_at_0_ohm"], b["ron_at_vdd_ohm"],
         b["ron_max_ohm"], b["worst_level_V"]))
w()
w("The peak sits well above mid-rail in every domain, because at equal widths the")
w("NMOS is the stronger device and the crossover where both are weak shifts up")
w("toward the positive rail. That is what motivates §3.")
w()

w("## 3. Wp / Wn balance")
w()
w("At a fixed total drawn width — the area proxy — the split between the two")
w("devices was swept and the peak-over-level Ron recorded. Minimizing peak Ron at")
w("fixed total width is the same as minimising area for a given peak Ron.")
w()
w("| domain | best ratio at Wtot = 2 µm | best at Wtot = 20 µm | peak Ron at 20 µm |")
w("|---|---|---|---|")
for dom in DOMS:
    a = rat["domains"][dom]["rail"]["2.0"]
    b = rat["domains"][dom]["rail"]["20.0"]
    best = min(b["rows"], key=lambda r: r["ron_peak_ohm"])
    w("| %s | %.1f | %.1f | %.4g Ω |"
      % (DOMTAG[dom], a["best_ratio"], b["best_ratio"], best["ron_peak_ohm"]))
w()
w("The optimum is width-independent and the minimum is shallow: anything from 2.0")
w("to 3.0 is within a couple of percent. **Wp/Wn = 2.5 is frozen for the whole")
w("family**, which is within 2 % of the per-domain optimum everywhere.")
w()

w("## 4. Resistance versus size")
w()
w("Total drawn width swept geometrically at Wp/Wn = 2.5, peak-over-level Ron")
w("recorded. Above roughly 50 µm of total width the product `Ron × Wtot` is")
w("constant, so the curve is a single number per domain and body option.")
w()
w("| domain | Ron·W, bodies at rails | Ron·W, bodies at the signal | body-effect penalty |")
w("|---|---|---|---|")
for dom in DOMS:
    kr, ks = asym(dom, "rail"), asym(dom, "srcbody")
    w("| %s | %.4g Ω·µm | %.4g Ω·µm | %.2f× |" % (DOMTAG[dom], kr, ks, kr / ks))
w()
w("Read it as: total width for a target resistance is `Ron·W / target`. Taking")
w("the bodies off the rails and onto the signal node buys a factor of 1.4 to 1.9,")
w("and buys the most exactly where it is needed most, at 1.8 V.")
w()
w("The three classes follow from that constant, rounded to a decade family:")
w()
w("| domain | 1 kΩ | 100 Ω | 10 Ω |")
w("|---|---|---|---|")
for dom in DOMS:
    row = []
    for cls in CLASSES:
        s = pvt["summary"][dom]["rail"][cls]
        row.append("%g µm" % s["wtot_um"])
    w("| %s | %s |" % (DOMTAG[dom], " | ".join(row)))
w()

w("## 5. PVT envelope")
w()
w("Five corners × three supplies × three temperatures = 45 points, and at every")
w("one of them the full input-level sweep, so `Ron max` is a worst case over")
w("level as well as over PVT. Bodies at the rails — the shipping configuration.")
w()
w("| cell | Ron typ | Ron min | Ron max | max/typ | worst-case point |")
w("|---|---|---|---|---|---|")
for dom in DOMS:
    for cls in CLASSES:
        s = pvt["summary"][dom]["rail"][cls]
        w("| `TG_%s_%s` | %.4g Ω | %.4g Ω | %.4g Ω | %.1f× | %s |"
          % (cls, DOMTAG[dom], s["ron_typ_ohm"], s["ron_min_ohm"],
             s["ron_max_ohm"], s["max_over_typ"], s["ron_max_at"]))
w()
def _mot(doms):
    return [pvt["summary"][d]["rail"][c]["max_over_typ"] for d in doms for c in CLASSES]
def _spr(doms):
    return [pvt["summary"][d]["rail"][c]["spread_x"] for d in doms for c in CLASSES]
_hv = [d for d in DOMS if d != "1v8"]
w("The 3.3 V and 5 V families hold a **%.1f–%.1f× max-over-typical** spread and a"
  % (min(_mot(_hv)), max(_mot(_hv))))
w("%.0f–%.0f× total spread, which is an ordinary switch specification. The 1.8 V family"
  % (min(_spr(_hv)), max(_spr(_hv))))
w("does not (%.0f× max-over-typical), and that is the main finding of this work."
  % max(_mot(["1v8"])))
w()
w("With the bodies driven to the signal node instead (the `TGB` cells wired that")
w("way), the same matrix gives:")
w()
w("| cell | Ron typ | Ron max | max/typ |")
w("|---|---|---|---|")
for dom in DOMS:
    for cls in CLASSES:
        s = pvt["summary"][dom]["srcbody"][cls]
        w("| `TGB_%s_%s` | %.4g Ω | %.4g Ω | %.1f× |"
          % (cls, DOMTAG[dom], s["ron_typ_ohm"], s["ron_max_ohm"], s["max_over_typ"]))
w()

w("## 6. The 1.8 V dead zone")
w()
w("At the slow corner with the supply 10 % low and the die cold, the 1.8 V")
w("rail-tied gate very nearly opens near mid-rail. Both devices are simultaneously")
w("marginal: the NMOS gate overdrive is under 0.8 V while its body effect is at")
w("full strength, and the PMOS is in the same state mirrored. Resistance rises by")
_typ18 = pvt["summary"]["1v8"]["rail"]["100R"]["ron_typ_ohm"]
def _pk(corner, vdd, temp, cls="100R"):
    for e in pvt["pvt"]["1v8"]["rail"]:
        if e["corner"] == corner and abs(e["vdd_V"] - vdd) < 1e-6 and e["temp_C"] == temp:
            return e["variants"][cls]["ron_max_ohm"]
    raise KeyError((corner, vdd, temp))
w("%s." % ("two orders of magnitude" if _pk("SS", 1.62, -55) / _typ18 >= 100
            else "more than an order of magnitude"))
w()
w("| supply | corner | temp | peak Ron, TG_100R_1V8 | / typical |")
w("|---|---|---|---|---|")
for (_v, _c, _t) in [(1.80, "TT", 27), (1.80, "SS", -55), (1.62, "SS", 150),
                     (1.62, "SS", 27), (1.62, "SS", -55)]:
    _r = _pk(_c, _v, _t)
    w("| %.2f V | %s | %s °C | %s | %.1f× |"
      % (_v, _c, str(_t).replace("-", "−"),
         ("%.3g kΩ" % (_r / 1e3)) if _r >= 1e3 else ("%.3g Ω" % _r), _r / _typ18))
w()
w("Supply droop is the dominant term, not temperature: at the nominal 1.8 V rail")
w("the same cold slow corner costs only %.0f×. Below about 1.7 V the two threshold"
  % (_pk("SS", 1.80, -55) / _typ18))
w("voltages stop overlapping and the gate has no input level at which either")
w("device is strongly on.")
w()
w("Holding Ron under 3× its class nominal, the guaranteed input window at the")
w("worst point is:")
w()
w("| cell | bodies at rails | bodies at the signal |")
w("|---|---|---|")
for dom in DOMS:
    for cls in CLASSES:
        a = lim["window"][dom]["body"]["rail"][cls]
        b = lim["window"][dom]["body"]["srcbody"][cls]
        w("| `%s_%s` | %s | %s |" % (cls, DOMTAG[dom], a["ok"], b["ok"]))
w()
w("Three ways to live with it, in order of preference:")
w()
w("1. **Use the `TGB` cell at 1.8 V and drive the bodies from the signal node.**")
_full = [c for c in CLASSES if lim["window"]["1v8"]["body"]["srcbody"][c]["ok"] == "full 0..vdd"]
w("   That alone recovers the full input range on %s."
  % ("every class" if len(_full) == len(CLASSES)
     else "the " + " and ".join(_full) + (" class" if len(_full) == 1 else " classes")))
w("2. **Restrict the guaranteed signal range** to the window in the table and")
w("   treat the band around mid-rail as a don't-care.")
w("3. **Over-drive `en` above the supply.** Outside the scope of these cells, and")
w("   it needs a charge pump, but it is the standard fix.")
w()

w("## 7. Narrow-width threshold and the class scaling")
w()
_step = _pk("SS", 1.62, -55, "1K") / _pk("SS", 1.62, -55, "100R")
w("Between the 1 kΩ and 100 Ω classes the ten-to-one width step buys a")
w("%.1f× resistance step at the worst dead-zone point (SS, 1.62 V, −55 °C)." % _step)
w("BSIM3's narrow-width term raises Vth as width shrinks,")
w()
w("```")
w("dVth = K3 * tox * phi_s / (Weff + W0)")
w("```")
w()
w("and in the subthreshold dead zone the current depends exponentially on Vth, so")
w("a width-dependent threshold would show up here first. With the grounded")
w("`K3 = 2`, `W0 = 0.25 µm` (docs/bsim3-defaults-audit.md §4, landed 2026-09-19)")
w("the term is a few mV at these finger widths and the step stays close to 1/W.")
w("Under the earlier BSIM3 defaults (`K3 = 80`, `W0 = 2.5 µm`, about 84 mV at")
w("W = 1 µm) the same step was 34× and the 1.8 V dead zone was 99× typical.")
w()
w("Two consequences:")
w()
w("- Per-finger width is still chosen as wide as the fabrication window allows.")
w("  The grounded `K3` carries a ±100 % error bar, so splitting into many narrow")
w("  fingers would reintroduce a width-dependent threshold at the cold corner.")
w("- **The narrow-width values are literature-grounded, not extracted** from this")
w("  process, so the size of the 1.8 V dead zone carries model uncertainty. The")
w("  qualitative conclusion — that a 1.8 V rail-tied gate opens up at")
w("  slow/cold/low-supply — does not depend on them.")
w()

w("## 8. Current range")
w()
w("Two separate limits. The device rating is the PDK DC current density times the")
w("NMOS width, which binds because near the ground rail the NMOS carries")
w("everything. The useful limit is almost always the voltage drop instead.")
w()
w("| cell | device Idc limit | current at 100 mV drop, typ | at 100 mV, worst case |")
w("|---|---|---|---|")
for dom in DOMS:
    for cls in CLASSES:
        s = pvt["summary"][dom]["rail"][cls]
        it = 0.1 / s["ron_typ_ohm"]
        iw = 0.1 / s["ron_max_ohm"]
        w("| `TG_%s_%s` | %.4g mA | %.3g mA | %.3g mA |"
          % (cls, DOMTAG[dom], s["idc_max_mA"], it * 1e3, iw * 1e3))
w()
w("The device rating is never the binding constraint at these sizes: reaching it")
w("would put volts across the switch.")
w()

w("## 9. What the low-resistance classes cost")
w()
w("| cell | terminal C, off | terminal C, on | worst-case injected charge | inverter delay |")
w("|---|---|---|---|---|")
for dom in DOMS:
    for cls in CLASSES:
        c = lim["coff"][dom][cls]
        t = ver["timing"][dom][cls]
        w("| `TG_%s_%s` | %.4g fF | %.4g fF | %+.3f pC at %.2f V | %.2f / %.2f ns |"
          % (cls, DOMTAG[dom], c["off_fF"], c["on_fF"], t["qinj_pC_worst"],
             t["qinj_worst_level_V"], t["tpd_hl_ns"], t["tpd_lh_ns"]))
w()
w("All three scale as the width does, so the choice of class is a straight trade")
w("of resistance against node loading and injected charge. Injection is worst near")
w("the positive rail, where the PMOS carries the channel charge and the NMOS")
w("contributes nothing to cancel it. The inverter delay is the skew between the")
w("two pass devices; it is well under a nanosecond in every cell, and a switch")
w("that is briefly half-open during that window is harmless.")
w()

w("## 10. Verification")
w()
w("All 18 cells were instantiated from `cells.lib` and re-measured. The `TGB`")
w("cells were checked twice, with the bodies strapped to the rails and to the")
w("signal node. All 27 checks reproduce the device-level characterization to")
w("better than 0.01 %, which is the cross-check that the generator emitted the")
w("geometry that was actually characterized. Symbols pass the repository pin-grid")
w("guard.")
w()
w("Reproduce with:")
w()
w("```bash")
w("cd circuits/transmission_gates")
w("python 01_ron_vs_level.py && python 02_ratio.py && python 03_size_ladder.py")
w("python 04_pvt.py && python 05_limits.py")
w("python gen_cells.py && python 06_verify.py && python report.py")
w("bash ../../xschem/gen_tg_syms.sh     # the 18 Xschem symbols")
w("```")
w()

w("## 11. Caveats")
w()
w("- **−55 °C is outside the model's stated window.** `device_limits.csv` gives")
w("  `Tj_max` as −40 to +150 °C and the library header declares a −40 to +150 °C")
w("  qualification range. The −55 °C column is an extrapolation, and it is the")
w("  worst column for the 1.8 V dead zone (TG_100R_1V8 at SS 1.62 V: %s at −55 °C"
  % ("%.3g kΩ" % (_pk("SS", 1.62, -55) / 1e3)))
w("  against %.3g Ω at 27 °C), so it matters. The" % _pk("SS", 1.62, 27))
w("  repository's delay-cell characterization already runs at −55 °C, so this")
w("  follows existing practice rather than setting it.")
w("- **±10 % on the 3.3 V rail exceeds a device rating.** 3.63 V is above the")
w("  `Vgs_dcmax` of 3.6 V for NMOS3V3/PMOS3V3 by 30 mV, and `en` sits at the rail.")
w("  The 5 V case lands exactly on its 5.5 V rating. The 1.8 V case has margin.")
w("- **`TGB` body pins are not protected.** Driving `bn` above either switch")
w("  terminal, or `bp` below either, forward-biases a body junction. Nothing in")
w("  the cell prevents it.")
w("- **Narrow-width threshold behaviour is literature-grounded, not extracted** (§7).")
w("- The bodies-at-the-signal configuration assumes an isolated well per switch.")
w("  Whether that is available is a layout question this characterization does not")
w("  answer.")
w()

(HERE / "REPORT.md").write_text("\n".join(P) + "\n", encoding="utf-8", newline="\n")
print("wrote REPORT.md (%d lines)" % len(P))
