"""Render CHARACTERIZATION.md from char.json (PVT envelopes + Monte Carlo)."""
import json
import dp_lib as D

DOMTAG = {"1v8": "1.8 V", "3v3": "3.3 V", "5v0": "5.0 V"}
TAG = {"1v8": "1V8", "3v3": "3V3", "5v0": "5V0"}
METRIC_NAME = {"DLYR": "rise delay", "DLYF": "fall delay",
               "DLY": "delay (both edges)",
               "PHI": "HIGH-pulse width", "PLO": "LOW-pulse width"}


def ns(x): return f"{x*1e9:.2f}" if isinstance(x, (int, float)) else "n/a"
def ps(x): return f"{x*1e12:.0f}" if isinstance(x, (int, float)) else "n/a"


def cell(dk, a): return f"{a}_{TAG[dk]}"


def pvt_dir(res):
    """Dominant slowest/fastest corner + relative spread, from char.json pvt['m'].
    Tracks the actual models (RPOLY_HI tc1 sign-flip moved slowest hot->cold)."""
    from collections import Counter
    slow, fast, sproc, los, his = Counter(), Counter(), Counter(), [], []
    span = {}
    for dk in ("1v8", "3v3", "5v0"):
        for a in D.ARCHES:
            pm = res[dk][a]["pvt"]["m"]; nomv = res[dk][a]["nominal"].get("m")
            if not pm or not nomv:
                continue
            slow[pm["max_at"].split(",")[-1]] += 1
            fast[pm["min_at"].split(",")[-1]] += 1
            sproc[pm["max_at"].split(",")[0]] += 1
            los.append(pm["min"] / nomv - 1); his.append(pm["max"] / nomv - 1)
            span[dk] = max(span.get(dk, 0), (pm["max"] - pm["min"]) / nomv)
    return dict(lo_pct=min(los) * 100, hi_pct=max(his) * 100,
                slow=slow.most_common(1)[0][0], fast=fast.most_common(1)[0][0],
                slow_proc=sproc.most_common(1)[0][0],
                widest=DOMTAG[max(span, key=span.get)])


def area_exact(arch, dkey, lr, cl, cw):
    """Area = sum over every device of (length x width), in um^2.
    Transistors contribute W*L (channel area); the poly resistor and MIM cap
    contribute their drawn L*W. Device inventory per archetype:
      delay core (9 FETs): 4xPMOS(wp) + 4xNMOS(wn) + 1 bypass(wbp)
      pulse cells add 8 FETs: 4xPMOS(wp) + 4xNMOS(wn)
    plus 1 resistor (lr x WR) and 1 MIM cap (cl x cw)."""
    dom = D.DOMAINS[dkey]
    Lg, wn, wp, wbp = dom["Lg"], dom["wn"], dom["wp"], dom["wbp"]
    if arch == "DLY":                       # two-sided: no bypass FET
        nwp, nwn, nbp, n_fet = 4, 4, 0, 8
    elif arch in ("DLYR", "DLYF"):
        nwp, nwn, nbp, n_fet = 4, 4, 1, 9
    else:
        nwp, nwn, nbp, n_fet = 8, 8, 1, 17
    a_fet = Lg * (nwp * wp + nwn * wn + nbp * wbp)
    a_res = lr * D.WR
    a_cap = cl * cw
    return dict(fet=a_fet, res=a_res, cap=a_cap, total=a_fet + a_res + a_cap,
                n_fet=n_fet, n_dev=n_fet + 2)


def histogram(samples, width=46, bins=14):
    """Compact ASCII histogram of MC samples (values in s)."""
    if not samples:
        return ["(no data)"]
    v = [x * 1e9 for x in samples]      # ns
    lo, hi = min(v), max(v)
    if hi - lo < 1e-9:
        return [f"all samples ~ {lo:.2f} ns"]
    bw = (hi - lo) / bins
    counts = [0] * bins
    for x in v:
        k = min(bins - 1, int((x - lo) / bw))
        counts[k] += 1
    cmax = max(counts)
    out = []
    for k in range(bins):
        c = counts[k]
        bar = "#" * round(width * c / cmax) if cmax else ""
        out.append(f"{lo + k*bw:6.2f} | {bar} {c}")
    return out


def dly_section(res):
    """Dedicated section for the two-sided DLY cells: both edges are real RC
    delays (no fast passthrough, no pulse), so rise and fall are reported as
    two independent delays. Rendered only when char.json carries DLY data."""
    doms = ("1v8", "3v3", "5v0")
    if not all("DLY" in res.get(dk, {}) for dk in doms):
        return []
    L = []; A = L.append
    A("## 8. Two-sided delay cells (DLY)\n")
    A("`DLY_<D>` is the delay core with the capacitor's shunt/bypass FET "
      "removed, so **both** the rising and the falling edge are RC-delayed -- "
      "there is no fast passthrough edge. The resistor is centered between the "
      "`DLYR` rise-tuned and `DLYF` fall-tuned values so each edge lands near "
      "20 ns at nominal. Identical ngspice flow, PDK models and PVT/MC matrix "
      "as the cells above; rise and fall are reported as two real delays.\n")

    A("### 8.1  Nominal both-edge delay & area\n")
    A("| Cell | R L (um) | rise delay | fall delay | # devices | FETs (um^2) "
      "| resistor (um^2) | MIM cap (um^2) | **total (um^2)** |")
    A("|---|---|---|---|---|---|---|---|---|")
    for dk in doms:
        r = res[dk]["DLY"]; nom = r["nominal"]
        ar = area_exact("DLY", dk, float(r["lr_um"]), float(r["cl_um"]),
                        float(r["cw_um"]))
        A(f"| {cell(dk,'DLY')} | {float(r['lr_um']):.2f} | {ns(nom.get('m'))} ns "
          f"| {ns(nom.get('fe'))} ns | {ar['n_dev']} ({ar['n_fet']} FET + R + C) "
          f"| {ar['fet']:.2f} | {ar['res']:.1f} | {ar['cap']:.1f} "
          f"| **{ar['total']:.1f}** |")
    A("\n<sub>One fewer transistor than `DLYR`/`DLYF` (the bypass FET is gone); "
      "area is otherwise identical -- still RC-bound at ~55 um^2.</sub>\n")

    A("### 8.2  PVT envelope (both edges, 63 points/cell)\n")
    A("| Cell | edge | nominal | min (corner) | max (corner) | t_rise/fall max |")
    A("|---|---|---|---|---|---|")
    for dk in doms:
        r = res[dk]["DLY"]; nom = r["nominal"]
        tr = r["pvt"]["tr"]; tf = r["pvt"]["tf"]
        for edge, key, et in (("rise", "m", tr), ("fall", "fe", tf)):
            pm = r["pvt"][key]
            A(f"| {cell(dk,'DLY')} | {edge} delay | {ns(nom.get(key))} ns "
              f"| {ns(pm['min'])} ns ({pm['min_at']}) "
              f"| {ns(pm['max'])} ns ({pm['max_at']}) "
              f"| {ps(et['max']) if et else '-'} ps |")
    A("")

    A("### 8.3  Monte Carlo (TT, process + mismatch, "
      f"{res['1v8']['DLY']['mc']['m']['n']} runs)\n")
    A("| Cell | edge | mean | sigma | sigma/mean | min | max | 1%..99% |")
    A("|---|---|---|---|---|---|---|---|")
    for dk in doms:
        r = res[dk]["DLY"]
        for edge, key in (("rise", "m"), ("fall", "fe")):
            m = r["mc"][key]
            if not m:
                A(f"| {cell(dk,'DLY')} | {edge} | n/a |"); continue
            A(f"| {cell(dk,'DLY')} | {edge} delay | {ns(m['mean'])} ns "
              f"| {m['std']*1e12:.0f} ps | {m['rel']*100:.2f}% | {ns(m['min'])} "
              f"| {ns(m['max'])} | {ns(m['p1'])}..{ns(m['p99'])} |")
    A("")

    A("### 8.4  Rising-edge delay distribution (Monte Carlo)\n")
    for dk in doms:
        m = res[dk]["DLY"]["mc"]["m"]
        if not m or "samples" not in m:
            continue
        samp = [float(x) for x in m["samples"]]
        A(f"**{cell(dk,'DLY')}** (rise delay): mean {ns(m['mean'])} ns, "
          f"sigma {m['std']*1e12:.0f} ps ({m['rel']*100:.2f}%)")
        A("```")
        for ln in histogram(samp):
            A(ln)
        A("```\n")
    return L


def report(res):
    L = []; A = L.append
    A("# Delay & Pulse-Generator Cell Characterization Report")
    A("### AutoHV BiCMOS 180 PDK | 12 edge-asymmetric + 3 two-sided delay cells "
      "(5 archetypes x 3 voltage domains)\n")
    _p = res.get("_provenance", {})
    A(f"<sub>Models: **{_p.get('model_tag','v2-grounded')}** (frozen) · simulator: "
      f"**{_p.get('ngspice_version','ngspice-45')}** · {_p.get('n_mc',200)}-run MC.</sub>\n")
    A(f"Full PVT corner characterization plus {_p.get('n_mc', 200)}-sample Monte Carlo for the "
      "edge-asymmetric delay and pulse cells in "
      "`circuits/delay_pulse_design/cells.lib`. All results are from ngspice "
      "transient analysis on the unmodified PDK device models (BSIM3 core "
      "MOSFETs, behavioral-source poly resistor and MIM capacitor) -- no model "
      "simplifications, no behavioral stand-ins for the cells.\n")

    A("## 1. Cells under test\n")
    A("| Cell | Function |")
    A("|---|---|")
    A("| `DLYR_<D>` | rising-edge delay, falling-edge passthrough |")
    A("| `DLYF_<D>` | falling-edge delay, rising-edge passthrough |")
    A("| `PHI_<D>`  | HIGH pulse on rising edge, falling-edge passthrough |")
    A("| `PLO_<D>`  | LOW pulse on falling edge, rising-edge passthrough |")
    A("| `DLY_<D>`  | two-sided delay: BOTH edges RC-delayed (no bypass) -- see section 8 |")
    A("\n`<D>` = `1V8`/`3V3`/`5V0`. Each cell was sized for ~20 ns at nominal; "
      "this report measures how that timing moves over PVT and statistics.\n")

    A("## 2. Conditions\n")
    A("**Measured quantities** (every transient): `delay`/`width` = the cell's "
      "primary metric (input-edge -> output-edge for delays; output pulse "
      "high/low duration for pulse cells), at the 50% level; `passthrough` = "
      "the fast (non-delayed) edge, input->output at 50% (delay cells); "
      "`t_rise`/`t_fall` = output 10-90% / 90-10% edge rate into a 5 fF load.\n")
    A("**PVT matrix** (63 points/cell):")
    A("")
    A("| Axis | Values |")
    A("|---|---|")
    A("| Process | TT, FF, SS, FS, SF (PDK presets 0-4) + SS_RC, FF_RC (per-group: slow/fast MOS of the domain with RPOLY_HI and CMIM_HI hi/lo) |")
    A("| Temperature | -55, 27, 150 C |")
    A("| Supply (1.8 V) | 1.62, 1.80, 1.98 V (+-10%) |")
    A("| Supply (3.3 V) | 2.97, 3.30, 3.63 V (+-10%) |")
    A("| Supply (5.0 V) | 3.20, 5.00, 5.50 V |")
    A("")
    A("Since the v3 corner table, presets 1-4 move only the MOS groups (and the poly "
      "resistor through the shared poly CD); v2's FF/SS also moved Rsh (-10/+12 %) "
      "and the MIM Cj (+3/-3 %). These cells are RC-timed, so the two RC-extremal "
      "points are added with `case=-1` per-group control "
      "(`dp_lib.corner_params`).\n")
    A("**Monte Carlo**: typical corner (TT, nominal supply, 27 C), "
      f"**{res['1v8']['DLYR']['mc']['m']['n']} samples**, through "
      "`tools/mc_driver.py --mode both`: one die-to-die process draw per sample plus "
      "every device's own local mismatch, seed 0, scrambled Sobol, so every sample "
      "re-runs exactly. The BSIM3 core devices, the poly resistor and the MIM cap all "
      "carry their process and matching terms. The command is in each "
      "`decks/mc_*.cir` header.\n")

    # ------------------------------------------------------------ AREA
    A("## 3. Area\n")
    A("**Definition**: area = the sum over every device in the cell of "
      "(length x width). Transistors contribute their channel area W x L; the "
      "poly resistor (`RPOLY_HI`, W = 0.5 um) and the MIM capacitor "
      "(`CMIM_HI`, 5.36 x 5.36 um) contribute their drawn L x W. This is a "
      "device-area sum, not a placed-and-routed layout figure.\n")
    A("| Cell | # devices | FETs (um^2) | resistor (um^2) | MIM cap (um^2) | "
      "**total (um^2)** |")
    A("|---|---|---|---|---|---|")
    for dk in ("1v8", "3v3", "5v0"):
        for a in D.ARCHES:
            r = res[dk][a]
            ar = area_exact(a, dk, float(r["lr_um"]), float(r["cl_um"]),
                            float(r["cw_um"]))
            A(f"| {cell(dk,a)} | {ar['n_dev']} ({ar['n_fet']} FET + R + C) "
              f"| {ar['fet']:.2f} | {ar['res']:.1f} | {ar['cap']:.1f} "
              f"| **{ar['total']:.1f}** |")
    A("\n<sub>The poly resistor + MIM cap set the ~20 ns RC and dominate the "
      "area (~55 um^2); the 9-17 transistors add only ~1-3 um^2. Resistor and "
      "cap areas are deliberately balanced near the analytic minimum for a fixed "
      "RC. Pulse cells (PHI/PLO) carry 8 extra transistors (inverter + output "
      "gate) versus the delay cells.</sub>\n")

    # ------------------------------------------------------------ PVT
    A("## 4. PVT corner results\n")
    for dk in ("1v8", "3v3", "5v0"):
        A(f"### 4.{('1v8','3v3','5v0').index(dk)+1}  {DOMTAG[dk]} domain\n")
        A("| Cell | metric | nominal | min (corner) | max (corner) | "
          "passthrough max | t_rise max | t_fall max |")
        A("|---|---|---|---|---|---|---|---|")
        for a in D.ARCHES:
            r = res[dk][a]; pm = r["pvt"]["m"]; nomv = r["nominal"].get("m")
            fe = r["pvt"]["fe"]; tr = r["pvt"]["tr"]; tf = r["pvt"]["tf"]
            fetxt = f"{ns(fe['max'])} ns" if (a in ("DLYR", "DLYF") and fe) else "-"
            A(f"| {cell(dk,a)} | {METRIC_NAME[a]} | {ns(nomv)} ns "
              f"| {ns(pm['min'])} ns ({pm['min_at']}) "
              f"| {ns(pm['max'])} ns ({pm['max_at']}) "
              f"| {fetxt} | {ps(tr['max']) if tr else '-'} ps "
              f"| {ps(tf['max']) if tf else '-'} ps |")
        # spread summary
        A("")
        sp = []
        for a in D.ARCHES:
            pm = res[dk][a]["pvt"]["m"]; nomv = res[dk][a]["nominal"].get("m")
            if pm and nomv:
                sp.append((pm["min"]/nomv - 1)*100); sp.append((pm["max"]/nomv - 1)*100)
        if sp:
            A(f"<sub>Delay/width PVT spread vs nominal across this domain: "
              f"{min(sp):+.0f}% .. {max(sp):+.0f}%.</sub>\n")

    # ------------------------------------------------------------ MC
    A(f"## 5. Monte Carlo results (process + mismatch, TT, {_p.get('n_mc', 200)} samples)\n")
    for dk in ("1v8", "3v3", "5v0"):
        A(f"### 5.{('1v8','3v3','5v0').index(dk)+1}  {DOMTAG[dk]} domain\n")
        A("| Cell | mean | sigma | sigma/mean | min | max | 1%..99% | +-3sigma band |")
        A("|---|---|---|---|---|---|---|---|")
        for a in D.ARCHES:
            m = res[dk][a]["mc"]["m"]
            if not m:
                A(f"| {cell(dk,a)} | n/a |"); continue
            lo3 = (m["mean"] - 3*m["std"]); hi3 = (m["mean"] + 3*m["std"])
            _nn = "" if m["n"] == _p.get("n_mc", m["n"]) else f" (n={m['n']})"
            A(f"| {cell(dk,a)}{_nn} | {ns(m['mean'])} ns | {m['std']*1e12:.0f} ps "
              f"| {m['rel']*100:.2f}% | {ns(m['min'])} | {ns(m['max'])} "
              f"| {ns(m['p1'])}..{ns(m['p99'])} | {ns(lo3)}..{ns(hi3)} ns |")
        A("")

    # ------------------------------------------------------------ histograms
    A("## 6. Monte Carlo distributions (delay / pulse width)\n")
    A(f"Each histogram: {_p.get('n_mc', 200)} samples unless marked (a sample whose "
      "transient fails to converge is dropped and counted; the driver aborts above "
      "5%), x-axis bins in ns, bar length proportional to count.\n")
    for dk in ("1v8", "3v3", "5v0"):
        for a in D.ARCHES:
            m = res[dk][a]["mc"]["m"]
            if not m or "samples" not in m:
                continue
            samp = [float(x) for x in m["samples"]]
            _nn = "" if m["n"] == _p.get("n_mc", m["n"]) else f", n={m['n']}"
            A(f"**{cell(dk,a)}** ({METRIC_NAME[a]}{_nn}): mean {ns(m['mean'])} ns, "
              f"sigma {m['std']*1e12:.0f} ps ({m['rel']*100:.2f}%)")
            A("```")
            for ln in histogram(samp):
                A(ln)
            A("```\n")

    # ------------------------------------------------------------ observations
    A("## 7. Observations\n")
    # compute some cross-cell aggregates
    _DOMS = ("1v8", "3v3", "5v0")
    def allmc(stat):
        return [res[dk][a]["mc"]["m"][stat] for dk in _DOMS for a in D.ARCHES
                if res[dk][a]["mc"]["m"]]
    rels = [res[dk][a]["mc"]["m"]["rel"]*100 for dk in _DOMS for a in D.ARCHES
            if res[dk][a]["mc"]["m"]]
    A(f"- **MC spread is set by the RC, die to die**: 1-sigma on the delay/width is "
      f"{min(rels):.1f}-{max(rels):.1f}% of the mean across the 12 edge-"
      f"asymmetric cells (the two-sided DLY family is in section 8). The "
      "timing is an RC product, and the per-die process terms dominate: "
      "RPOLY_HI sheet 6.7% (20% 3-sigma), MIM density 4.0% (12% 3-sigma) and the "
      "poly CD on the 0.26 um effective resistor width 1.3% give sigma(RC) ~ 7.9% "
      "by root-sum-square. Local mismatch of R and C at these sizes is ~0.2% and "
      "~0.1%; the Schmitt trip adds a little, most at 1.8 V. See docs/stat-model.md "
      "sections 2.5-2.8.")
    _pd = pvt_dir(res)
    A(f"- **PVT dominates over statistics**: the corner-to-corner delay swing "
      f"(roughly {_pd['lo_pct']:.0f}%/+{_pd['hi_pct']:.0f}% of nominal, worst case "
      f"{_pd['slow_proc']} / {_pd['slow']} / low-Vdd) is much larger than the "
      f"+-3-sigma MC band. For a fixed-corner design the MC band is what matters; for "
      f"a multi-corner design, budget the PVT envelope.")
    A(f"- **Temperature & supply**: the `RPOLY_HI` tc1 is negative, so poly Rsh is "
      f"*highest at cold* and the slowest corner is **{_pd['slow']} / low-supply** "
      f"(the resistor's cold increase outweighs the opposing device tempco). The "
      f"widest PVT envelope is the {_pd['widest']} domain.")
    A("- **Output edges stay sharp**: the Schmitt output drives clean 10-90% "
      "edges (tens to a few hundred ps into 5 fF) regardless of the slow RC "
      "ramp, so downstream timing sees a real digital edge, not the RC slope.")
    A("- **Passthrough preserved over PVT**: the fast (non-delayed) edge stays "
      "far shorter than the timed edge at every corner, so the asymmetry holds.")
    A("- **Area is RC-bound**: each cell is ~56-64 um^2, of which ~55 um^2 is "
      "the poly resistor + MIM cap that set the time constant; the transistors "
      "are ~1-3 um^2. Area scales with the target delay (longer delay -> larger "
      "RC -> more area), essentially independent of voltage domain.")
    # ------------------------------------------------------------ two-sided DLY
    L.extend(dly_section(res))

    A("\n## 9. Files\n")
    A("- `char.json` - full numeric results (PVT envelopes, MC stats, raw MC "
      "samples). `dp_char.py` - characterization driver for the 12 edge-"
      "asymmetric cells; `dp_char_dly.py` - the two-sided DLY driver (merges "
      "into `char.json`). `char_report.py` - this report. `decks/pvt_*`, "
      "`decks/mc_*` - the generated ngspice decks.")
    return "\n".join(L) + "\n"


if __name__ == "__main__":
    res = json.load(open(D.WORK / "char.json", encoding="utf-8"))
    with open(D.WORK / "CHARACTERIZATION.md", "w", encoding="utf-8", newline="\n") as f:
        f.write(report(res))
    print("wrote CHARACTERIZATION.md")
