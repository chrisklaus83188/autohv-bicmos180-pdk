#!/usr/bin/env python3
"""Safe-operating-area (overstress) check of a simulation against device_limits.csv.

Every PDK device instance in a deck -- including those inside the deck's own subcircuits --
has its terminal-pair voltages compared, over the whole analysis, with the abs-max / dc-max
ratings in pdk_validation/device_limits.csv (the v2 SOA schema; docs/device-limits-v2-proposal.md).
This is the check a real PDK's SOA/reliability flow runs; ngspice has none built in.

Usage:
  python tools/soa_check.py deck.cir                  # runs the deck's analysis, checks it
  python tools/soa_check.py deck.cir --raw run.raw    # checks a raw file you wrote yourself
                                                      # (ngspice: set filetype=ascii; write run.raw)
  python tools/soa_check.py deck.cir --temp 150       # temperature for the Tj check if not in deck
  python tools/soa_check.py --selftest

Rules (D-2027-01-02-1):
  ERROR  a terminal-pair voltage outside its abs-max window at any time point;
  WARN   outside its dc-max window for longer than --dc-time (default 100 ns, the schema's
         continuous reference) in a transient, or at all in a DC / operating point;
  ERROR  analysis temperature outside Tj_max.
Pairs (the limits file's sign convention):
  BSIM3 MOS (symmetric): |Vds| vs the Vds window's magnitude; gate oxide = V(g)-V(s),
    V(g)-V(d) and V(g)-V(b), each vs the Vgs window.
  VDMOS: Vds = V(d)-V(s), Vgs = V(g)-V(s), Vgd = V(d)-V(g). Vds may go 1.0 V past 0 the
    other way (body-diode forward drop) before it counts.
  BJT: Vce = V(c)-V(e), Vcb = V(c)-V(b), reverse base-emitter (NPN V(e)-V(b), PNP V(b)-V(e)).
  Diode: reverse V(c)-V(a) vs Vr_absmax. Zeners are meant to sit in breakdown: their
    reverse voltage is reported as a note, never an error.
  R/C: V(p)-V(n) vs Vop_max (WARN) and Vabs_max (ERROR).
Currents (Idc_dens) are not checked yet. Exit code = number of ERROR findings.
"""
from __future__ import annotations

import argparse
import csv
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
LIMITS = REPO / "pdk_validation" / "device_limits.csv"
PDK_LIB = REPO / "autohv_bicmos180_case.lib"
TOL = 0.010          # V: ignore exceedances smaller than this (solver noise)
BODY_DIODE = 1.0     # V: VDMOS reverse Vds allowance


# ------------------------------------------------------------------ limits / PDK pins

def load_limits() -> dict:
    lim: dict = {}
    with open(LIMITS, newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            try:
                lo, hi = float(r["min"]), float(r["max"])
            except ValueError:
                continue
            lim.setdefault(r["device"].upper(), {})[r["param"]] = (lo, hi)
    return lim


def pdk_pins() -> dict:
    pins = {}
    for ln in PDK_LIB.read_text(encoding="utf-8", errors="replace").splitlines():
        m = re.match(r"^\s*\.subckt\s+(\S+)\s+(.*)$", ln, re.I)
        if m:
            toks = [t for t in m.group(2).split() if t.lower() != "params:" and "=" not in t]
            pins[m.group(1).upper()] = [t.lower() for t in toks]
    return pins


def family(dev: str) -> str:
    if re.match(r"^[NP]MOS\d", dev):
        return "mos"
    if re.search(r"DMOS\d+V$", dev):
        return "vdmos"
    if re.match(r"^(NPN|PNP)_", dev):
        return "bjt"
    if dev.startswith("DZ_"):
        return "zener"
    if dev.startswith("DIO_"):
        return "diode"
    if re.match(r"^(R|C)", dev):
        return "passive"
    return "other"


# ------------------------------------------------------------------ netlist expansion

def logical_lines(text: str) -> list[str]:
    out: list[str] = []
    for ln in text.splitlines():
        s = ln.strip()
        if not s or s.startswith("*"):
            continue
        s = re.split(r"\s;|\$ ", s)[0]
        if s.startswith("+") and out:
            out[-1] += " " + s[1:].strip()
        else:
            out.append(s)
    return out


def read_deck(deck: Path) -> tuple[list[str], dict]:
    """Top-level lines and user subckt definitions, following .include/.lib except the PDK."""
    subckts: dict = {}
    top: list[str] = []

    def visit(path: Path, is_top: bool):
        lines = logical_lines(path.read_text(encoding="utf-8", errors="replace"))
        if is_top:
            lines = lines[1:]                      # title line
        cur = None
        for ln in lines:
            low = ln.lower()
            m = re.match(r'^\.(include|inc|lib)\s+"?([^"\s]+)"?', ln, re.I)
            if m and cur is None:
                p = Path(m.group(2))
                p = p if p.is_absolute() else (path.parent / p)
                if p.exists() and p.resolve() != PDK_LIB.resolve():
                    visit(p.resolve(), False)
                continue
            if low.startswith(".subckt"):
                t = ln.split()
                cur = t[1].upper()
                ports = [x.lower() for x in t[2:] if "=" not in x and x.lower() != "params:"]
                subckts[cur] = {"ports": ports, "body": []}
                continue
            if low.startswith(".ends"):
                cur = None
                continue
            if cur is not None:
                subckts[cur]["body"].append(ln)
            elif is_top:
                top.append(ln)

    visit(deck.resolve(), True)
    return top, subckts


def x_instance(ln: str):
    t = [x for x in re.sub(r"\s*=\s*", "=", ln).split()]
    pos = [x for x in t[1:] if "=" not in x and x.lower() != "params:"]
    return t[0].lower(), [n.lower() for n in pos[:-1]], pos[-1].upper()


def expand(top: list[str], subckts: dict, pins: dict) -> list[dict]:
    """PDK device instances with hierarchical ngspice node names."""
    found: list[dict] = []
    in_ctl = False

    def walk(lines, prefix, portmap):
        nonlocal in_ctl
        for ln in lines:
            low = ln.lower()
            if low.startswith(".control"):
                in_ctl = True
            if low.startswith(".endc"):
                in_ctl = False
                continue
            if in_ctl or not low.startswith("x"):
                continue
            name, nodes, sub = x_instance(ln)

            def full(n):
                if n in ("0", "gnd", "gnd!"):
                    return "0"
                if n in portmap:
                    return portmap[n]
                return prefix + n
            nodes = [full(n) for n in nodes]
            iname = prefix + name
            if sub in pins:
                found.append({"inst": iname, "dev": sub,
                              "pins": dict(zip(pins[sub], nodes))})
            elif sub in subckts:
                sc = subckts[sub]
                walk(sc["body"], iname + ".", dict(zip(sc["ports"], nodes)))

    walk(top, "", {})
    return found


# ------------------------------------------------------------------ run / raw

ANALYSIS = re.compile(r"^\s*\.?(tran|op|dc)\b(.*)$", re.I)


def run_deck(deck: Path, ng: str) -> tuple[Path, float | None]:
    text = deck.read_text(encoding="utf-8", errors="replace").splitlines()
    keep, ctl, inctl, temp = [], [], False, None
    for ln in text[1:]:
        s = ln.strip().lower()
        if s.startswith(".control"):
            inctl = True
            continue
        if s.startswith(".endc"):
            inctl = False
            continue
        if inctl:
            ctl.append(ln)
            continue
        if s.startswith(".end") and not s.startswith(".ends"):
            continue
        m = re.match(r'^(\s*\.(?:include|inc|lib)\s+)"?([^"\s]+)"?(.*)$', ln, re.I)
        if m and not os.path.isabs(m.group(2)):
            ln = f'{m.group(1)}"{(deck.parent / m.group(2)).resolve().as_posix()}"{m.group(3)}'
        t = re.search(r"\btemp\s*=\s*([-+0-9.eE]+)", ln, re.I) if s.startswith((".temp", ".option")) else None
        if s.startswith(".temp"):
            t = re.search(r"\.temp\s+([-+0-9.eE]+)", ln, re.I)
        if t:
            temp = float(t.group(1))
        keep.append(ln)
    note = None
    if not any(ANALYSIS.match(x) and x.strip().startswith(".") for x in keep):
        a = next((x for x in ctl if ANALYSIS.match(x) and not x.strip().startswith(".")), None)
        if a is not None and not re.search(r"[$&]", a):
            keep.append("." + a.strip())
        else:                                # AC-only, or a sweep driven by .control variables
            keep.append(".op")
            note = ("operating point only at the deck's own parameters: its analysis "
                    + ("uses .control variables" if a is not None else "is not tran/op/dc"))
    td = Path(tempfile.mkdtemp(prefix="soa_"))
    raw = td / "run.raw"
    (td / "run.cir").write_text("* soa run\n" + "\n".join(keep) + "\n.control\nset filetype=ascii\nrun\n"
                                f"write {raw.as_posix()} all\n.endc\n.end\n", encoding="utf-8")
    r = subprocess.run([ng, "-b", str(td / "run.cir")], capture_output=True, text=True, cwd=deck.parent)
    if not raw.exists():
        raise SystemExit("ngspice wrote no raw file:\n" + (r.stdout + r.stderr)[-1500:])
    return raw, temp, note


def read_raw(raw: Path) -> list[dict]:
    """ASCII raw: every plot as {name: [values]}, plus 'time' or the sweep."""
    plots, lines, i = [], raw.read_text(encoding="utf-8", errors="replace").splitlines(), 0
    while i < len(lines):
        if not lines[i].startswith("Plotname:"):
            i += 1
            continue
        nv = npnt = 0
        names = []
        while not lines[i].startswith("Variables:"):
            if lines[i].startswith("No. Variables:"):
                nv = int(lines[i].split(":")[1])
            if lines[i].startswith("No. Points:"):
                npnt = int(lines[i].split(":")[1])
            i += 1
        i += 1
        for _ in range(nv):
            names.append(lines[i].split()[1].lower())
            i += 1
        if not lines[i].startswith("Values:"):
            raise SystemExit(f"{raw}: binary raw? write it with 'set filetype=ascii'")
        i += 1
        data = {n: [] for n in names}
        vals: list[str] = []
        for _ in range(npnt):
            while len(vals) < nv + 1:
                vals += lines[i].split()
                i += 1
            for n, v in zip(names, vals[1:nv + 1]):
                data[n].append(float(v.split(",")[0]))
            vals = vals[nv + 1:]
        plots.append(data)
    return plots


def vname(n: str) -> list[str]:
    return [n, f"v({n})"]


# ------------------------------------------------------------------ the check

def pairs(fam: str, dev: str, p: dict) -> list[tuple]:
    """(label, (node+, node-), limit params, mode) per terminal pair."""
    if fam == "mos":
        return [("|Vds|", (p["d"], p["s"]), ("Vds_dcmax", "Vds_absmax"), "abs"),
                ("Vgs", (p["g"], p["s"]), ("Vgs_dcmax", "Vgs_absmax"), "sym"),
                ("Vgd(ox)", (p["g"], p["d"]), ("Vgs_dcmax", "Vgs_absmax"), "sym"),
                ("Vgb(ox)", (p["g"], p["b"]), ("Vgs_dcmax", "Vgs_absmax"), "sym")]
    if fam == "vdmos":
        return [("Vds", (p["d"], p["s"]), ("Vds_dcmax", "Vds_absmax"), "diode"),
                ("Vgs", (p["g"], p["s"]), ("Vgs_dcmax", "Vgs_absmax"), "win"),
                ("Vgd", (p["d"], p["g"]), (None, "Vgd_absmax"), "gate")]
    if fam == "bjt":
        rev = (p["e"], p["b"]) if dev.startswith("NPN") else (p["b"], p["e"])
        return [("Vce", (p["c"], p["e"]), (None, "Vce_max"), "win"),
                ("Vcb", (p["c"], p["b"]), (None, "Vcb_max"), "win"),
                ("Vbe(rev)", rev, (None, "Vbe_rev"), "upper")]
    if fam in ("diode", "zener"):
        return [("Vr", (p["c"], p["a"]), (None, "Vr_absmax"), "upper")]
    if fam == "passive":
        return [("V", (p["p"], p["n"]), ("Vop_max", "Vabs_max"), "win")]
    return []


def window(lo, hi, mode, gate=7.0):
    if mode == "gate":                       # VDMOS Vgd: the gate may sit above (N) or below (P)
        return (lo - gate, hi) if hi > 0 else (lo, hi + gate)   # the drain by its own rating
    if mode == "abs":
        m = max(abs(lo), abs(hi))
        return -m, m
    if mode == "sym":
        m = max(abs(lo), abs(hi))
        return -m, m
    if mode == "diode":                      # one-sided device: allow the body-diode drop
        return (lo - BODY_DIODE, hi) if hi > 0 else (lo, hi + BODY_DIODE)
    if mode == "upper":
        return -1e30, hi
    return lo, hi


def check(insts, plots, lim, temp, dc_time) -> list[tuple]:
    out = []
    if temp is not None:
        seen = set()
        for it in insts:
            tj = lim.get(it["dev"], {}).get("Tj_max")
            if tj and it["dev"] not in seen and not tj[0] <= temp <= tj[1]:
                seen.add(it["dev"])
                out.append(("ERROR", it["dev"], "Tj", f"analysis at {temp:g} C outside Tj_max "
                            f"[{tj[0]:g}, {tj[1]:g}] C"))
    for data in plots:
        t = data.get("time")
        npts = len(next(iter(data.values()))) if data else 0
        for it in insts:
            fam, dl = family(it["dev"]), lim.get(it["dev"], {})
            for label, (a, b), (pdc, pabs), mode in pairs(fam, it["dev"], it["pins"]):
                def wave(n):
                    if n == "0":
                        return [0.0] * npts
                    for k in vname(n):
                        if k in data:
                            return data[k]
                    return None
                va, vb = wave(a), wave(b)
                if va is None or vb is None:
                    out.append(("NOTE", it["inst"], label, f"node {a if va is None else b} not in the raw"))
                    continue
                v = [x - y for x, y in zip(va, vb)]
                vmin, vmax = min(v), max(v)
                if fam == "zener":
                    vz = dl.get("Vz_nom", (None, None))[1]
                    if vz and vmax > vz - 0.5:
                        out.append(("NOTE", it["inst"], label, f"{it['dev']} reaches {vmax:.2f} V reverse "
                                    f"(Vz {vz:g} V): in breakdown, as a clamp is meant to be"))
                    continue
                gate = max(abs(x) for x in dl.get("Vgs_absmax", (7.0, 7.0)))
                if pabs and pabs in dl:
                    lo, hi = window(*dl[pabs], mode, gate)
                    if vmax > hi + TOL or vmin < lo - TOL:
                        out.append(("ERROR", it["inst"], label, f"{it['dev']} {label} spans "
                                    f"[{vmin:.3f}, {vmax:.3f}] V, abs-max window [{lo:g}, {hi:g}] V"))
                        continue
                if pdc and pdc in dl:
                    lo, hi = window(*dl[pdc], mode, gate)
                    bad = [(x > hi + TOL or x < lo - TOL) for x in v]
                    if any(bad):
                        if t is None:
                            dur = None
                        else:
                            dur, run = 0.0, 0.0
                            for k in range(1, len(t)):
                                run = run + (t[k] - t[k - 1]) if bad[k] and bad[k - 1] else 0.0
                                dur = max(dur, run)
                        if dur is None or dur > dc_time:
                            when = "in DC" if dur is None else f"for {dur * 1e9:.0f} ns continuous"
                            out.append(("WARN", it["inst"], label, f"{it['dev']} {label} spans "
                                        f"[{vmin:.3f}, {vmax:.3f}] V, dc-max [{lo:g}, {hi:g}] V {when}"))
    # one line per (instance, pair, severity): keep the first (plots repeat in sweeps)
    uniq, seen = [], set()
    for f in out:
        k = f[:3]
        if k not in seen:
            seen.add(k)
            uniq.append(f)
    return uniq


def report(deck, insts, finds, full=False) -> int:
    """Default: one line per (severity, device, pair) with the worst excursion and the
    instance count; --all lists every instance."""
    n_err = sum(f[0] == "ERROR" for f in finds)
    print(f"soa_check {deck}: {len(insts)} PDK device instance(s); "
          f"{n_err} error(s), {sum(f[0] == 'WARN' for f in finds)} warning(s), "
          f"{sum(f[0] == 'NOTE' for f in finds)} note(s)")
    if full:
        for sev, inst, label, msg in finds:
            print(f"  {sev:5s} {inst:28s} {label:9s} {msg}")
        return n_err
    groups: dict = {}
    for sev, inst, label, msg in finds:
        m = re.search(r"spans \[([-0-9.]+), ([-0-9.]+)\] V, (.*\[([-0-9.e]+), ([-0-9.e]+)\] V.*)$", msg)
        dev = msg.split()[0]
        g = groups.setdefault((sev, dev, label), {"n": 0, "worst": -1.0, "lim": "", "inst": inst,
                                                  "msg": msg, "val": 0.0})
        g["n"] += 1
        if m:
            vlo, vhi, llo, lhi = (float(m.group(k)) for k in (1, 2, 4, 5))
            over, val = max((vhi - lhi, vhi), (llo - vlo, vlo))
            if over > g["worst"]:
                g.update(worst=over, val=val, lim=m.group(3), inst=inst)
    order = {"ERROR": 0, "WARN": 1, "NOTE": 2}
    for (sev, dev, label), g in sorted(groups.items(), key=lambda kv: (order[kv[0][0]], kv[0][1], kv[0][2])):
        if g["lim"]:
            print(f"  {sev:5s} {dev:10s} {label:9s} reaches {g['val']:+.2f} V ({g['lim']}) "
                  f"in {g['n']} instance(s), e.g. {g['inst']}")
        else:
            print(f"  {sev:5s} {dev:10s} {label:9s} {g['n']} instance(s), e.g. {g['inst']}: {g['msg']}")
    return n_err


# ------------------------------------------------------------------ self-test

SELFTEST = """* soa selftest
.include "{lib}"
.param case=0
Vg  g  0 {vg}
Vd  d  0 5
X1  d g 0 0 NMOS5V0 W=1u L=0.5u
Vhv hv 0 {vhv}
X2  hv g 0 NDMOS200V W=10u
.op
.end
"""


def selftest(ng: str) -> None:
    lim = load_limits()
    with tempfile.TemporaryDirectory() as td:
        for vg, vhv, expect in ((5.0, 200.0, 0), (8.0, 200.0, 3), (5.0, 240.0, 2)):
            p = Path(td) / "t.cir"
            p.write_text(SELFTEST.format(lib=PDK_LIB.as_posix(), vg=vg, vhv=vhv), encoding="utf-8")
            top, subs = read_deck(p)
            insts = expand(top, subs, pdk_pins())
            raw, temp, _ = run_deck(p, ng)
            finds = check(insts, read_raw(raw), lim, temp, 100e-9)
            n = sum(f[0] == "ERROR" for f in finds)
            if n != expect:
                for f in finds:
                    print("   ", f)
                raise SystemExit(f"selftest FAILED: Vg={vg} Vhv={vhv} gave {n} errors, expected {expect}")
    print("selftest ok: clean bias clean; Vg 8 V caught on NMOS5V0 (Vgs, Vgb) and NDMOS200V (Vgs); Vd 240 V caught (Vds, Vgd)")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("deck", nargs="?")
    ap.add_argument("--raw")
    ap.add_argument("--temp", type=float)
    ap.add_argument("--dc-time", type=float, default=100e-9)
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--all", action="store_true", help="list every instance, not the summary")
    a = ap.parse_args()
    ng = os.environ.get("NGSPICE_BIN") or "ngspice"
    if a.selftest:
        selftest(ng)
        return 0
    if not a.deck:
        ap.error("deck required")
    deck = Path(a.deck)
    top, subs = read_deck(deck)
    insts = expand(top, subs, pdk_pins())
    if a.raw:
        raw, temp = Path(a.raw), a.temp
    else:
        raw, temp, note = run_deck(deck, ng)
        temp = a.temp if a.temp is not None else (temp if temp is not None else 27.0)
        if note:
            print(f"soa_check {deck}: {note}")
    return report(deck, insts, check(insts, read_raw(raw), load_limits(), temp, a.dc_time), a.all)


if __name__ == "__main__":
    sys.exit(main())
