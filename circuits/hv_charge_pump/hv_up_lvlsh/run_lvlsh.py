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

This is a PDK qualification: the verdicts say whether the PDK simulates the circuit as
drawn (OP converges with the outputs resolved; the transient completes). Circuit levels
are reported as measured observations, not graded; design calls belong to the designer.
Every number in REPORT.md is computed from the runs. Background: D-2026-12-26-2..4 in
docs/DECISIONS.md.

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
OFF_EDGE = 30e-6      # OFF pulse delay in tb_levelshifter.cir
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
    """The OP verdict is a simulation verdict: every state returned numbers, and in set and
    reset the outputs ON_HS/OFF_HS resolve to opposite rails (SW / BOOT) within `tol` volts.
    Key presence alone passed an empty, non-converged run. The latch's internal low level is
    reported, not graded: the circuit has no element that defines it (D-2026-12-26-2)."""
    sw, boot = prov["vhv"], prov["vhv"] + prov["vboot"]
    keys = ("q", "qb", "onhs", "offhs", "iboot")
    if not all(isinstance(op.get(st, {}).get(k), float)
               for st in ("idle", "set", "reset") for k in keys):
        return False
    near = lambda x, y: abs(x - y) <= tol
    return (near(op["set"]["onhs"], boot) and near(op["set"]["offhs"], sw)
            and near(op["reset"]["onhs"], sw) and near(op["reset"]["offhs"], boot))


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
    print(f"  OP at 200 V (converges, outputs resolve): {'PASS' if op_ok else 'FAIL'}")
    if tr_ok:
        print("  transient (switching):    converged")
    else:
        t = res["transient"]
        why = (f"no result within {TIMEOUT_S} s" if t["timed_out_s"]
               else f"abort t={t['abort_time_s']}, node {t['trouble_node']}")
        print(f"  transient (switching):    DID NOT CONVERGE ({why})")
    write_report(res, op_ok, tr_ok)
    return res


def junction_bv(dev):
    """The drain-junction breakdown the PDK library gives `dev` (D-2026-12-26-5), read
    from the wrapper's JBV parameter so the report never carries a typed copy. Since
    D-2026-12-26-6 JBV is {BV27*exp(sigma*Z_BV_<dev>)}; the leading number is the 27 C
    nominal value, which is the temperature and corner this report runs at."""
    lib = (HERE / "../../../autohv_bicmos180_case.lib").resolve().read_text(encoding="utf-8")
    m = re.search(r"^\.subckt %s .*?^\.param JBV=\{?([\d.eE+-]+)[*}\s].*?^\.ends %s"
                  % (dev, dev), lib, re.M | re.S)
    if not m:
        raise SystemExit("run_lvlsh: no JBV parameter in the %s wrapper" % dev)
    return float(m.group(1))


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
    t = res["transient"]
    L = []
    A = L.append
    A("# High-Side Gate-Driver Level Shifter — PDK Qualification Report")
    A("### AutoHV BiCMOS180 PDK · 200 V class (NDMOS200V / PDMOS200V) · `circuits/hv_charge_pump/hv_up_lvlsh/`\n")
    A(f"<sub>Models: **{p['model_tag']}** · simulator: **{p['ngspice_version']}** · "
      f"V_HV = {p['vhv']} V rail, V_BOOT = {p['vboot']} V bootstrap, V_DDL = {p['vddl']} V logic.</sub>\n")
    A("Purpose: confirm the PDK simulates this circuit as drawn (unchanged design, "
      "`levelshifter_top.spice` default sizes) and record what it measures. Verdicts are "
      "simulation verdicts; circuit levels are observations for the designer, not graded. "
      "Background: D-2026-12-26-2 (circuit observations), D-2026-12-26-3 (MIM-cap transient "
      "fix), D-2026-12-26-4 (DMOS off-state leakage) in `docs/DECISIONS.md`.\n")
    A(f"| Check | Result |\n|---|---|\n"
      f"| DC operating point, idle/set/reset (converges, outputs resolve) | **{'PASS' if op_ok else 'FAIL'}** |\n"
      f"| Switching transient, 0 → {sw} V ramp + set + reset, to {TR_TSTOP*1e6:g} µs | "
      f"**{'PASS' if tr_ok else 'FAIL'}** |\n")

    A("## 1. DC operating point at the 200 V rail\n")
    A(f"SW held at {sw} V, BOOT {p['vboot']} V above it. Voltages relative to SW.\n")
    A("| State | Q − SW (V) | QB − SW (V) | ON_HS − SW (V) | OFF_HS − SW (V) | I_BOOT | I_VDD |")
    A("|---|---|---|---|---|---|---|")
    for st in ("idle", "set", "reset"):
        A(f"| {st} | {v(op,st,'q')-sw:+.2f} | {v(op,st,'qb')-sw:+.2f} | {v(op,st,'onhs')-sw:+.2f} | "
          f"{v(op,st,'offhs')-sw:+.2f} | {v(op,st,'iboot')*1e9:.2f} nA | {v(op,st,'ivdd')*1e9:.2f} nA |")
    A("")
    A("- **Outputs:** " + ("`ON_HS`/`OFF_HS` reach SW and BOOT in set and reset (within 0.5 V)."
      if op_ok else "`ON_HS`/`OFF_HS` do NOT reach SW and BOOT in set and reset (0.5 V band), "
      "or a state returned no solution."))
    low = min(v(op, "set", "q"), v(op, "reset", "qb")) - sw
    bvp, bvn = junction_bv("PMOS5V0"), junction_bv("NMOS5V0")
    at_bv = abs((boot - (low + sw)) - bvp) <= 0.3
    A(f"- **Observation — latch low level {low:+.2f} V from SW** (BOOT − {boot - (low + sw):.2f} V). "
      "No element in the circuit holds Q/QB at SW. "
      + (f"The low side stops where the 5 V PMOS drain junctions on Q/QB, whose n-well is at BOOT, "
         f"reach their {bvp:.2f} V breakdown (D-2026-12-26-5, D-2026-12-27-1): the {p['vboot']} V bootstrap leaves "
         f"{bvp - p['vboot']:.2f} V to that limit."
         if at_bv else
         "The low side settles where the off-state leakages on Q/QB balance and moves with the "
         "leakage model (D-2026-12-26-4)."))
    qi, qbi = v(op, "idle", "q"), v(op, "idle", "qb")
    if abs(qi - qbi) <= 0.5:
        A(f"- **Observation — idle returns the balanced point** (Q = QB = SW {qi - sw:+.2f} V, "
          f"I_BOOT {v(op,'idle','iboot')*1e9:.0f} nA), although the deck seeds the full reset state "
          "(`.nodeset` on Q, QB, Q2, Q2B and both outputs). With ON = OFF = 0 no element pulls the "
          "low latch side down, and the off-state leakages on it pull it up, so the solver finds no "
          "latched DC state to keep. In the transient the latch holds its state between edges.\n")
    else:
        A("- **Idle** converged to the seeded reset state (`.nodeset` on Q, QB, Q2, Q2B and both "
          "outputs); the seed only picks between the circuit's own solutions.\n")

    A(f"## 2. Switching transient\n")
    A(f"SW ramps 0 → {sw} V in 10 µs; ON pulses at 20 µs, OFF at 30 µs.\n")
    if t.get("timed_out_s"):
        A(f"- No result within {t['timed_out_s']} s.")
    elif not tr_ok:
        A(f"- The run aborts with \"timestep too small\" at t = {t['abort_time_s']*1e6:.2f} µs"
          + (f" (reported node `{t['trouble_node']}`)" if t['trouble_node'] else "") + ".")
    else:
        A(f"- Completes to {TR_TSTOP*1e6:g} µs.")
    pre = tm(res, "onhs_pre")
    if pre is not None:
        A(f"- **Power-up state:** the ramp leaves the latch "
          f"{'set' if pre > p['vboot']/2 else 'reset'} (`ON_HS` − SW = {pre:+.2f} V at 19.9 µs).")
    ton = tm(res, "t_on_hs")
    if ton is not None:
        A(f"- **Set delay:** `ON_HS` − SW crosses +{p['vboot']/2:g} V {(ton-ON_EDGE)*1e9:.0f} ns "
          "after ON rises.")
    elif pre is not None and pre > p["vboot"] / 2:
        A("- **Set delay:** not measurable in this run: the latch was already set when ON rose.")
    toff = tm(res, "t_off_hs")
    if toff is not None:
        A(f"- **Reset delay:** `OFF_HS` − SW crosses +{p['vboot']/2:g} V "
          f"{(toff-OFF_EDGE)*1e9:.0f} ns after OFF rises.")
    for key, lab in (("onhs_set", "ON_HS − SW after set (29 µs)"),
                     ("q_set", "Q − SW after set"),
                     ("offhs_rst", "OFF_HS − SW after reset (39 µs)"),
                     ("qb_rst", "QB − SW after reset")):
        x = tm(res, key)
        if x is not None:
            A(f"- {lab}: {x:+.2f} V.")
    pre = [(n, tm(res, f"{n.lower()}_pre")) for n in ("S5", "S6", "S9", "S12")]
    if all(x is not None for _, x in pre):
        A("- **Observation — level-shift leg nodes before the ON edge (19.9 µs):** "
          + ", ".join(f"{n} = {x:.1f} V" for n, x in pre)
          + ". These HV-cascode sources are also 5 V NMOS drains; with ON = OFF = 0 they have no "
          "DC path, so the rail ramp charges them"
          + (f" until the 5 V NMOS drain junction breaks down at {junction_bv('NMOS5V0'):.2f} V "
             "(D-2026-12-26-5, D-2026-12-27-1)." if all(abs(x - junction_bv('NMOS5V0')) <= 0.3 for _, x in pre)
             else f"; the 5 V NMOS drain-junction breakdown is {junction_bv('NMOS5V0'):.2f} V "
             "(D-2026-12-26-5, D-2026-12-27-1)."))
    A("")
    A("## 3. Files\n")
    A("- `tb_levelshifter_op.cir` — DC operating point (§1). `tb_levelshifter.cir` — transient (§2).")
    A("- `run_lvlsh.py` — this harness. `lvlsh_results.json` — machine-readable results + provenance.")
    A("- Design: `levelshifter_top.spice`, `levelshifter.spice`, `buffer.spice`, `delay_cell.spice`, "
      "`inv.spice` (unchanged).")

    (HERE / "REPORT.md").write_text("\n".join(L) + "\n", encoding="utf-8", newline="\n")
    print("wrote REPORT.md")


if __name__ == "__main__":
    main()
