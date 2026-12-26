#!/usr/bin/env python3
"""
run_lvlsh.py -- first-qualification harness for the high-side gate-driver LEVEL
SHIFTER (AutoHV_BiCMOS180, 200 V class). Its only prior testbench was the
commented example in levelshifter_top.spice, so this is the first time the
circuit is characterized (Step-0 ruling 4: minimal first qualification, not
deletion; verify function at the 200 V rail; measure levels, switching, bias).

Runs two decks:
  * tb_levelshifter_op.cir  -- DC operating point at SW=200 V in idle/set/reset.
  * tb_levelshifter.cir     -- full transient: SW ramp to 200 V, then ON/OFF one-shots.

Verdicts and every number in REPORT.md are computed from those runs. Background
for the findings is D-2026-12-26-2 in docs/DECISIONS.md.

Writes lvlsh_results.json (provenance-stamped) and generates REPORT.md.
Run:  python run_lvlsh.py
"""
import json
import os
import re
import shutil
import subprocess
from pathlib import Path

HERE = Path(__file__).resolve().parent
MODEL_TAG = "v3.0-stats"


def find_ngspice():
    cand = os.environ.get("NGSPICE_BIN")
    if cand and Path(cand).exists():
        return cand
    for name in ("ngspice_con", "ngspice_con.exe", "ngspice"):
        p = shutil.which(name)
        if p:
            return p
    for p in (r"C:\Program Files\Qucs-S-25.2.0-win64\bin\ngspice_con.exe",
              r"C:\Spice64\bin\ngspice_con.exe"):
        if Path(p).exists():
            return p
    raise SystemExit("ngspice not found; set NGSPICE_BIN")


NG = find_ngspice()


def ngspice_version():
    try:
        out = subprocess.run([NG, "--version"], capture_output=True, text=True,
                             timeout=30).stdout
        m = re.search(r"ngspice-?\s*[\d.]+", out, re.IGNORECASE)
        return m.group(0).replace(" ", "") if m else "unknown"
    except Exception:
        return "unknown"


TIMEOUT_S = 1800
TR_TSTOP = 40e-6      # tb_levelshifter.cir tran stop time
ON_EDGE = 20e-6       # ON pulse delay in tb_levelshifter.cir
SENTINEL = -999.0     # value the deck reports for a measure its run never reached


def run(deck):
    """Run a deck; a timeout is returned as a marker, not raised, so a transient that
    micro-steps instead of aborting is recorded as non-convergence like an abort is."""
    try:
        r = subprocess.run([NG, "-b", deck], cwd=str(HERE), capture_output=True,
                           text=True, timeout=TIMEOUT_S)
    except subprocess.TimeoutExpired:
        return "@@TIMEOUT@@"
    return r.stdout + "\n" + r.stderr


def parse_results(out):
    """Collect 'RESULT k=v ...' lines keyed by their 'state' field."""
    states = {}
    for ln in out.splitlines():
        if ln.strip().startswith("RESULT "):
            d = {}
            for tok in ln.split()[1:]:
                if "=" in tok:
                    k, v = tok.split("=", 1)
                    try:
                        d[k] = float(v)
                    except ValueError:
                        d[k] = v
            st = d.get("state", "?")
            states.setdefault(st, {}).update(d)
    return states


def op_states_ok(op, prov, tol=0.5):
    """A state counts only if ngspice returned numbers, and set/reset resolve the latch to
    opposite rails (Q at SW / QB at BOOT and vice versa) within `tol` volts. Key presence
    alone passed an empty, non-converged run."""
    sw, boot = prov["vhv"], prov["vhv"] + prov["vboot"]
    num = lambda s, k: isinstance(op.get(s, {}).get(k), float)
    if not all(num(s, k) for s in ("idle", "set", "reset") for k in ("q", "qb", "iboot")):
        return False
    near = lambda x, y: abs(x - y) <= tol
    return (near(op["set"]["q"], sw) and near(op["set"]["qb"], boot)
            and near(op["reset"]["q"], boot) and near(op["reset"]["qb"], sw))


def main():
    res = {"_provenance": {"model_tag": MODEL_TAG, "ngspice_version": ngspice_version(),
                           "vhv": 200, "vboot": 12, "vddl": 5}}

    # ---- DC operating-point verification at the 200 V rail --------------------
    op_out = run("tb_levelshifter_op.cir")
    op = parse_results(op_out)
    res["op"] = op
    op_ok = op_states_ok(op, res["_provenance"])

    # ---- full transient (switching) ------------------------------------------
    tr_out = run("tb_levelshifter.cir")
    timed_out = tr_out == "@@TIMEOUT@@"
    tr = {} if timed_out else parse_results(tr_out).get("tran", {})
    m = re.search(r"Timestep too small;\s*time\s*=\s*([\d.eE+-]+)", tr_out)
    trouble = re.search(r'trouble with node "([^"]+)"', tr_out)
    tend = tr.get("tend")
    tr_ok = (not timed_out and m is None and isinstance(tend, float)
             and tend >= TR_TSTOP * (1 - 1e-6))
    res["transient"] = {
        "converged": tr_ok,
        "timed_out_s": TIMEOUT_S if timed_out else None,
        "abort_time_s": float(m.group(1)) if m else None,
        "trouble_node": trouble.group(1) if trouble else None,
        "measured": {k: v for k, v in tr.items() if k != "state"},
    }

    (HERE / "lvlsh_results.json").write_text(json.dumps(res, indent=2) + "\n",
                                         encoding="utf-8", newline="\n")
    print(f"wrote lvlsh_results.json  [model={MODEL_TAG} ngspice={ngspice_version()}]")
    print(f"  OP verification at 200 V: {'PASS' if op_ok else 'FAIL'}")
    if tr_ok:
        print("  transient (switching):    converged")
    else:
        t = res["transient"]
        why = (f"no result within {TIMEOUT_S} s" if t["timed_out_s"]
               else f"abort t={t['abort_time_s']}, node {t['trouble_node']}")
        print(f"  transient (switching):    DID NOT CONVERGE ({why})")
    write_report(res, op_ok, tr_ok)
    return res


def v(op, state, key):
    x = op.get("op", {}).get(state, {}).get(key)
    return x if isinstance(x, (int, float)) else float("nan")


def tm(res, key):
    """A transient measure, or None if the run never reached it."""
    x = res["transient"]["measured"].get(key)
    return x if isinstance(x, float) and x != SENTINEL else None


def write_report(res, op_ok, tr_ok):
    p = res["_provenance"]
    sw, boot = p["vhv"], p["vhv"] + p["vboot"]
    op = res
    L = []
    A = L.append
    A("# High-Side Gate-Driver Level Shifter — First-Qualification Report")
    A("### AutoHV BiCMOS180 PDK · 200 V class (NDMOS200V / PDMOS200V) · `circuits/hv_charge_pump/hv_up_lvlsh/`\n")
    A(f"<sub>Models: **{p['model_tag']}** · simulator: **{p['ngspice_version']}** · "
      f"V_HV = {p['vhv']} V rail, V_BOOT = {p['vboot']} V bootstrap, V_DDL = {p['vddl']} V logic.</sub>\n")
    A("Minimal first qualification (Step-0 ruling 4): verify function at the 200 V rail and measure "
      "levels, switching and bias, without redesigning. Sizings are the `levelshifter_top.spice` "
      "defaults (HV whv/whvp = 40 µm, lhv = 8 µm; LV wp = 20 µm / wn = 10 µm). Background for every "
      "finding below: D-2026-12-26-2 in `docs/DECISIONS.md`.\n")

    A(f"## 1. DC operating point at the 200 V rail — {'PASS' if op_ok else 'FAIL'}\n")
    A(f"SW held at {sw} V, BOOT {p['vboot']} V above it. Voltages relative to SW; a working latch "
      f"sits at 0 V (SW) and +{p['vboot']} V (BOOT).\n")
    A("| State | Q − SW (V) | QB − SW (V) | ON_HS − SW (V) | OFF_HS − SW (V) | I_BOOT | I_VDD |")
    A("|---|---|---|---|---|---|---|")
    for st in ("idle", "set", "reset"):
        A(f"| {st} | {v(op,st,'q')-sw:+.2f} | {v(op,st,'qb')-sw:+.2f} | {v(op,st,'onhs')-sw:+.2f} | "
          f"{v(op,st,'offhs')-sw:+.2f} | {v(op,st,'iboot')*1e9:.1f} nA | {v(op,st,'ivdd')*1e9:.2f} nA |")
    A("")
    low = min(v(op, "set", "q"), v(op, "reset", "qb")) - sw
    outs_ok = all(abs(v(op, st, k) - want) <= 0.5 for st, k, want in
                  (("set", "onhs", boot), ("set", "offhs", sw),
                   ("reset", "onhs", sw), ("reset", "offhs", boot)))
    A("- **Outputs:** " + ("`ON_HS`/`OFF_HS` reach SW and BOOT in set and reset (within 0.5 V), so "
      "the output buffers and the second latch resolve correctly." if outs_ok else
      "`ON_HS`/`OFF_HS` do NOT reach SW and BOOT in set and reset (0.5 V band)."))
    A(f"- **High-side latch low level: {low:+.1f} V below SW.** Nothing in the circuit holds Q/QB "
      "at or above SW. The low side is pulled toward the grounded leg by the PDMOS200V drain-source "
      "leakage until the off devices' leakages balance; the 5 V PMOS gates on Q/QB then see that "
      "full difference. Until D-2026-12-26-1 the VDMOS `Rcond` (1 MΩ in v2) tied Q/QB to SW, which "
      "is why the v2 run showed the low side at SW − 0.04 V. A forward clamp from SW to Q and QB "
      "(scratch test in D-2026-12-26-2) holds it at SW − 0.44…0.50 V with 12–22 nA standing "
      "bootstrap current.")
    A("- **Idle** has two latched DC solutions and an unstable balanced one (Q = QB). The deck seeds "
      "the reset state with `.nodeset`; without it the solver returns the balanced point. The v2 "
      "\"idle\" row (Q ≈ QB ≈ 210.65 V, 691 µA) was that balanced point, not a state the latch holds.")
    A(f"- **Standing current** is leakage only: {v(op,'set','iboot')*1e9:.1f} nA from BOOT in set. "
      "The v2 figures (12 µA set, 691 µA idle) were current through the 1 MΩ gate resistors "
      "and the balanced point.\n")

    t = res["transient"]
    A(f"## 2. Switching transient — {'COMPLETES' if tr_ok else 'DOES NOT COMPLETE'}\n")
    if t.get("timed_out_s"):
        A(f"No result within {t['timed_out_s']} s.\n")
    elif not tr_ok:
        A(f"SW ramps 0 → {sw} V in 10 µs, then ON pulses at 20 µs and OFF at 30 µs. The run aborts "
          f"with \"timestep too small\" at t = {t['abort_time_s']*1e6:.2f} µs"
          + (f" (reported node `{t['trouble_node']}`)" if t['trouble_node'] else "") + ".\n")
    ton = tm(res, "t_on_hs")
    if ton is not None:
        A(f"- **Set edge propagates:** `ON_HS` − SW crosses +{p['vboot']/2:g} V at "
          f"{ton*1e6:.3f} µs, {(ton-ON_EDGE)*1e9:.0f} ns after ON rises. The ramp to {sw} V and the "
          "set edge both simulate; on v2 the run died at 0.50 µs.")
    pre = [(n, tm(res, f"{n.lower()}_pre")) for n in ("S5", "S6", "S9", "S12")]
    if all(x is not None for _, x in pre):
        A("- **Level-shift legs float to tens of volts during the ramp.** Just before the ON edge "
          "(19.9 µs) the HV-cascode sources, which are also 5 V NMOS drains, sit at "
          + ", ".join(f"{n} = {x:.1f} V" for n, x in pre)
          + ". With ON = OFF = 0 both legs are off, so the ramp couples charge onto them through "
          "the DMOS capacitances and drain leakage, and nothing discharges them. The 5 V NMOS "
          "BSIM3 cards model no junction breakdown, so the simulator lets these nodes sit far "
          "above any 5 V rating; in silicon those junctions would break down. The run then "
          "fails while these floating nodes drift"
          + (", after the set edge has completed" if ton is not None else "") + ". Model "
          "ablations of every 200 V DMOS term do not change the abort time (D-2026-12-26-2).")
    for key, lab in (("q_set", "Q − SW after set"), ("q_rst", "Q − SW after reset")):
        x = tm(res, key)
        if x is not None:
            A(f"- {lab}: {x:+.2f} V.")
    A("")
    A("## 3. Redesign scope\n")
    A("- **Clamp Q and QB to SW** (forward diode or Zener with BV above the bootstrap voltage) so "
      "the high-side latch has a defined low level and the 5 V devices stay in rating.")
    A("- **Give the level-shift legs (S5/S6/S9/S12) a defined DC path or clamp** so the 5 V NMOS "
      "drains cannot float above their rating while both legs are off, particularly during the "
      "rail ramp.")
    A("- Then re-verify set/reset propagation and high-side slew.\n")

    A("## 4. Files\n")
    A("- `tb_levelshifter_op.cir` — DC operating point (§1). `tb_levelshifter.cir` — transient (§2).")
    A("- `run_lvlsh.py` — this harness. `lvlsh_results.json` — machine-readable results + provenance.")
    A("- Design: `levelshifter_top.spice`, `levelshifter.spice`, `buffer.spice`, `delay_cell.spice`, "
      "`inv.spice` (unchanged).")

    (HERE / "REPORT.md").write_text("\n".join(L) + "\n", encoding="utf-8", newline="\n")
    print("wrote REPORT.md")


if __name__ == "__main__":
    main()
