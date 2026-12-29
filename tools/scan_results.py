#!/usr/bin/env python3
"""Warning-sign scan of every published result: the checks a reviewer does by eye.

Two problems in the v3.0-stats close-out were found only by someone looking: a cascode
mirror sitting on a 48 pA zero-current solution among 100 nA neighbours, and a comparator
bias pin driven to -8 V by an ideal current source. This script looks for that kind of
signature mechanically, so the monthly audit (D-2026-12-28-2) does not depend on a reader.

Layer 1, results (no simulator, seconds): walks every committed results JSON under
circuits/ and pdk_validation/characterization/results/ and flags
  R1 nonfinite     NaN/inf numbers, or numeric-looking strings that say nan/inf
  R2 error         a non-empty error/errors/failures field, or text naming a solver failure
  R3 dropped       a PVT summary with n < n_total (points that did not produce a value)
  R4 outlier       within a PVT grid (records differing only in corner/temp/supply), a
                   metric more than 100x from the group median: a degenerate solution
  R5 voltage       a key that names a voltage holding |V| > 300 V (no circuit here has one)
  R6 provenance    a model_tag other than the tag the runners currently write

Layer 2, operating points (--ops, needs ngspice): re-runs every committed testbench deck as
a DC operating point and flags
  R7 rail          a node more than 0.3 V outside the deck's own source range, i.e. a pin
                   an ideal source has driven out of compliance. --pvt repeats it at the five
                   corners x (-40, 27, 150) C.

Findings already explained are listed, with the reason, in pdk_validation/scan/accepted.json;
they are reported but do not count. Exit code = number of findings NOT accepted, so a new
signature fails the run. The report is pdk_validation/scan/scan-report.md.

Usage:
  python tools/scan_results.py                 # layer 1
  python tools/scan_results.py --ops           # + layer 2 at each deck's own corner
  python tools/scan_results.py --ops --pvt     # + layer 2 at 5 corners x 3 temperatures
"""
from __future__ import annotations

import argparse
import json
import math
import os
import re
import statistics
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
OUT_DIR = REPO / "pdk_validation" / "scan"
ACCEPTED = OUT_DIR / "accepted.json"
REPORT = OUT_DIR / "scan-report.md"

RESULT_GLOBS = ("circuits/**/*.json", "pdk_validation/characterization/results/*.json")
SKIP_PARTS = ("baselines", "__pycache__", "plots")
SKIP_NAMES = ("designs.json", "_geoms.json")           # inputs, not results

CURRENT_MODEL_TAG = "v3.0-stats"
AXIS_KEYS = {"case", "corner", "temp", "temp_c", "t", "vdd", "vdd_v", "vsup", "supply",
             "process"}
MC_KEYS = {"seed", "sample"}           # Monte Carlo draws: a spread, not a PVT grid
OUTLIER_FACTOR = 100.0
# R4 compares LEVEL quantities (currents, voltages, delays, gains). Error-like metrics
# (nonlinearity, offset, residual, mismatch delta) legitimately span decades across
# supply/temperature and are skipped, as is any metric that changes sign in the group.
NOT_LEVEL = re.compile(r"nonlin|err|offset|vos|resid|pct|ppm|delta|sigma|^d\d|slope|"
                       r"lambda|tempco|tc\d|spread|margin", re.I)
VOLT_KEY = re.compile(r"(_v$|^v(rest|oh|ol|out|in|dd|ss|cm|ref|bias|pin|nin|node|sup)$)", re.I)
PROSE_KEYS = {"note", "notes", "method", "basis", "doc", "comment", "statement", "question"}
VOLT_LIMIT = 300.0
SOLVER_FAIL = re.compile(r"timestep too small|singular matrix|iteration limit|"
                         r"no convergence|nonconverg|gmin stepping failed", re.I)
ERROR_KEYS = {"error", "errors", "failures", "failed", "module_failures"}
RAIL_MARGIN = 0.3


# ---------------------------------------------------------------- findings

def finding(rule: str, where: str, detail: str) -> dict:
    """A finding's id is stable across runs: rule + file + JSON path (or deck + corner)."""
    return {"id": f"{rule}:{where}", "rule": rule, "where": where, "detail": detail}


def load_accepted() -> dict:
    if not ACCEPTED.exists():
        return {}
    data = json.loads(ACCEPTED.read_text(encoding="utf-8"))
    out = {}
    for a in data.get("accepted", []):
        if not a.get("reason"):
            raise SystemExit(f"accepted.json: entry {a.get('id')!r} has no reason")
        out[a["id"]] = a
    return out


def is_accepted(fid: str, acc: dict) -> dict | None:
    """Exact id, or an accepted id ending in '*' used as a prefix."""
    if fid in acc:
        return acc[fid]
    for k, a in acc.items():
        if k.endswith("*") and fid.startswith(k[:-1]):
            return a
    return None


# ---------------------------------------------------------------- layer 1

def result_files() -> list[Path]:
    tracked = subprocess.run(["git", "ls-files", "--", *RESULT_GLOBS], cwd=REPO,
                             capture_output=True, text=True, check=True).stdout.split()
    files = []
    for t in tracked:
        p = Path(t)
        if any(s in p.parts for s in SKIP_PARTS) or p.name in SKIP_NAMES:
            continue
        files.append(REPO / p)
    return sorted(files)


def _num(x) -> bool:
    return isinstance(x, (int, float)) and not isinstance(x, bool)


def scan_json(rel: str, obj, path: str, out: list) -> None:
    if isinstance(obj, dict):
        n, nt = obj.get("n"), obj.get("n_total")
        if _num(n) and _num(nt) and n < nt:
            out.append(finding("R3", f"{rel}:{path}", f"n = {n} of n_total = {nt}"))
        for k, v in obj.items():
            p = f"{path}.{k}" if path else k
            kl = k.lower()
            if kl in ERROR_KEYS and v not in (None, "", [], {}, 0, False):
                out.append(finding("R2", f"{rel}:{p}", f"{str(v)[:160]}"))
                continue
            if kl == "model_tag" and isinstance(v, str) and v != CURRENT_MODEL_TAG:
                out.append(finding("R6", f"{rel}:{p}",
                                   f"model_tag {v!r}, runners now write {CURRENT_MODEL_TAG!r}"))
            if kl in PROSE_KEYS:
                continue
            if (_num(v) and rel.startswith("circuits/") and VOLT_KEY.search(k)
                    and math.isfinite(v) and abs(v) > VOLT_LIMIT):
                out.append(finding("R5", f"{rel}:{p}", f"{k} = {v:g} V"))
            scan_json(rel, v, p, out)
        return
    if isinstance(obj, list):
        recs = [r for r in obj if isinstance(r, dict)]
        if len(recs) >= 6:
            outliers(rel, path, recs, out)
        for i, v in enumerate(obj):
            if isinstance(v, (dict, list)) or (isinstance(v, float) and not math.isfinite(v)):
                scan_json(rel, v, f"{path}[{i}]", out)
        return
    if isinstance(obj, float) and not math.isfinite(obj):
        out.append(finding("R1", f"{rel}:{path}", repr(obj)))
    elif isinstance(obj, str):
        if obj.strip().lower() in ("nan", "inf", "-inf", "+inf"):
            out.append(finding("R1", f"{rel}:{path}", repr(obj)))
        elif SOLVER_FAIL.search(obj):
            out.append(finding("R2", f"{rel}:{path}", obj[:160]))


def _flat_metrics(r: dict) -> dict:
    """Scalar numbers of a record, one level of nesting flattened (r['metrics']['x'])."""
    m = {}
    for k, v in r.items():
        if _num(v):
            m[k] = v
        elif isinstance(v, dict):
            for k2, v2 in v.items():
                if _num(v2):
                    m[f"{k}.{k2}"] = v2
    return m


def outliers(rel: str, path: str, recs: list, out: list) -> None:
    """R4. Records are a PVT grid when they carry axis keys. The group identity is every
    string field plus every number that is NOT an axis and takes few values (e.g. Iin), so
    only records that differ in corner/temp/supply are compared."""
    if not any(k.lower() in AXIS_KEYS for k in recs[0]) or \
            any(k.lower() in MC_KEYS for k in recs[0]):
        return
    keys = set().union(*(r.keys() for r in recs))
    ident = []
    for k in keys:
        if k.lower() in AXIS_KEYS:
            continue
        vals = [r.get(k) for r in recs]
        if all(isinstance(v, str) or v is None for v in vals):
            ident.append(k)
        elif all(_num(v) for v in vals) and len(set(vals)) <= max(2, len(recs) // 6):
            ident.append(k)
    groups: dict = {}
    for i, r in enumerate(recs):
        groups.setdefault(tuple(str(r.get(k)) for k in sorted(ident)), []).append(i)
    for gid, idx in groups.items():
        if len(idx) < 6:
            continue
        flat = [_flat_metrics(recs[i]) for i in idx]
        for mk in set().union(*flat):
            if mk in ident or mk.lower() in AXIS_KEYS or NOT_LEVEL.search(mk.split(".")[-1]):
                continue
            vals = [(i, f[mk]) for i, f in zip(idx, flat) if mk in f and math.isfinite(f[mk])]
            if len(vals) < 6:
                continue
            mags = [abs(v) for _, v in vals if v != 0]
            if len(mags) < 6 or (any(v > 0 for _, v in vals) and any(v < 0 for _, v in vals)):
                continue
            med = statistics.median(mags)
            if med == 0:
                continue
            for i, v in vals:
                if v == 0 or abs(v) / med > OUTLIER_FACTOR or med / abs(v) > OUTLIER_FACTOR:
                    if v == 0 and len(mags) < len(vals) // 2:
                        continue          # a mostly-zero metric: zero is its normal value
                    r = recs[i]
                    at = ",".join(f"{k}={r.get(k)}" for k in r if k.lower() in AXIS_KEYS)
                    name = ",".join(f"{k}={r.get(k)}" for k in sorted(ident)
                                    if isinstance(r.get(k), str))
                    out.append(finding("R4", f"{rel}:{path}[{i}].{mk}",
                                       f"{mk} = {v:.4g} against a group median of "
                                       f"{med:.4g} ({name} @ {at})"))


def layer1() -> tuple[list, int]:
    out: list = []
    files = result_files()
    for f in files:
        rel = f.relative_to(REPO).as_posix()
        try:
            obj = json.loads(f.read_text(encoding="utf-8"))
        except json.JSONDecodeError as e:
            out.append(finding("R1", rel, f"not valid JSON: {e}"))
            continue
        scan_json(rel, obj, "", out)
    return out, len(files)


# ---------------------------------------------------------------- layer 2

ANALYSIS = re.compile(r"^\s*\.(tran|ac|dc|op|noise|meas|measure|print|plot|save|four|"
                      r"probe|step|end)\b", re.I)
VSRC = re.compile(r"^\s*v\S*\s+(\S+)\s+(\S+)\s+(.*)$", re.I)
GND = {"0", "gnd", "gnd!"}
NUM = r"[-+]?(?:\d+\.?\d*|\.\d+)(?:e[-+]?\d+)?[a-z]*"
SCALE = {"t": 1e12, "g": 1e9, "meg": 1e6, "k": 1e3, "m": 1e-3, "u": 1e-6, "n": 1e-9,
         "p": 1e-12, "f": 1e-15}


def spice_num(tok: str) -> float | None:
    m = re.fullmatch(r"([-+]?(?:\d+\.?\d*|\.\d+)(?:e[-+]?\d+)?)([a-z]*)", tok.lower())
    if not m:
        return None
    v = float(m.group(1))
    suf = m.group(2)
    for s in ("meg", "t", "g", "k", "m", "u", "n", "p", "f"):
        if suf.startswith(s):
            return v * SCALE[s]
    return v


def _eval(expr: str, params: dict) -> float | None:
    """A SPICE parameter expression as a number, or None if it uses anything unknown."""
    e = expr.strip().strip("{}'\"")
    toks = re.findall(r"[A-Za-z_]\w*|(?:\d+\.?\d*|\.\d+)(?:e[-+]?\d+)?[a-z]*|\*\*|[-+*/()^.,]",
                      e, re.I)
    if "".join(toks).replace(" ", "") != e.replace(" ", ""):
        return None
    out = []
    for t in toks:
        if re.fullmatch(r"[A-Za-z_]\w*", t):
            if t.lower() not in params:
                return None
            out.append(repr(params[t.lower()]))
        elif re.match(r"[\d.]", t):
            v = spice_num(t)
            if v is None:
                return None
            out.append(repr(v))
        else:
            out.append("**" if t == "^" else t)
    try:
        return float(eval("".join(out), {"__builtins__": {}}, {}))
    except Exception:
        return None


def deck_params(text: str) -> dict:
    params, pend = {}, []
    for ln in text.splitlines():
        m = re.match(r"^\s*\.param\s+(.*)$", ln, re.I)
        if m:
            pend += re.findall(r"(\w+)\s*=\s*('[^']*'|\{[^}]*\}|\S+)", m.group(1))
    for _ in range(5):                       # resolve params that use earlier params
        for k, v in pend:
            if k.lower() not in params:
                x = _eval(v, params)
                if x is not None:
                    params[k.lower()] = x
    return params


def source_levels(text: str) -> list[float] | None:
    """Every level a top-level V source can sit at: the DC value, PULSE V1/V2, PWL
    values, SIN offset +- amplitude. Times are not levels. A source between two
    non-ground nodes (BOOT stacked on SW) is floating: its largest |level| widens both
    ends of the range, returned as the two extra entries lo - F and hi + F. None when
    any source level cannot be resolved (the deck is then skipped, not guessed at)."""
    params = deck_params(text)
    lv, floating = [], 0.0
    for ln in text.splitlines():
        m = VSRC.match(ln)
        if not m or ln.lstrip().startswith("*"):
            continue
        float_src = m.group(1).lower() not in GND and m.group(2).lower() not in GND
        start = len(lv)
        body = re.sub(r"\bac\b.*$", "", m.group(3).split(";")[0], flags=re.I).strip()
        f = re.match(r"^(?:dc\s+(\S+)\s+)?(pulse|pwl|sin)\s*\((.*)\)", body, re.I)
        if f:
            args = [a for a in re.split(r"[\s,]+", f.group(3).strip()) if a]
            kind = f.group(2).lower()
            if kind == "pulse":
                pick = args[:2]
            elif kind == "pwl":
                pick = args[1::2]
            else:
                o, a = (_eval(x, params) for x in (args + ["0", "0"])[:2])
                if o is None or a is None:
                    return None
                lv += [o - a, o + a]
                pick = []
            if f.group(1):
                pick.append(f.group(1))
        else:
            d = re.match(r"^(?:dc\s+)?(\S+)", body, re.I)
            pick = [d.group(1)] if d else []
        for p in pick:
            v = _eval(p, params)
            if v is None:
                return None
            lv.append(v)
        if float_src:
            floating += max((abs(x) for x in lv[start:]), default=0.0)
            del lv[start:]
    if floating and lv:
        lv += [min(min(lv), 0.0) - floating, max(max(lv), 0.0) + floating]
    return lv


def deck_files() -> list[Path]:
    tracked = subprocess.run(["git", "ls-files", "--", "circuits/**/*.cir"], cwd=REPO,
                             capture_output=True, text=True, check=True).stdout.split()
    return [REPO / t for t in tracked if "baselines" not in t]


def op_deck(deck: Path, case: int | None, temp: float | None) -> str:
    """The deck as an operating point: analyses and .control removed, includes absolute."""
    src = deck.read_text(encoding="utf-8", errors="replace")
    keep, inctl = [], False
    for ln in src.splitlines()[1:]:          # line 1 is the title, whatever it says
        s = ln.strip().lower()
        if s.startswith(".control"):
            inctl = True
            continue
        if s.startswith(".endc"):
            inctl = False
            continue
        if inctl or ANALYSIS.match(ln):
            continue
        m = re.match(r'^(\s*\.(?:include|lib)\s+)"?([^"\s]+)"?(.*)$', ln, re.I)
        if m and not os.path.isabs(m.group(2)):
            ln = f'{m.group(1)}"{(deck.parent / m.group(2)).resolve().as_posix()}"{m.group(3)}'
        if case is not None and re.match(r"^\s*\.param\s+case\s*=", ln, re.I):
            ln = f".param case={case}"
        keep.append(ln)
    if temp is not None:
        keep.append(f".options temp={temp}")
    keep += [".control", "op", "print all", ".endc", ".end"]
    return "* op audit\n" + "\n".join(keep) + "\n"


def run_op(ng: str, deck: Path, case, temp) -> tuple[dict | None, str]:
    text = op_deck(deck, case, temp)
    with tempfile.TemporaryDirectory() as td:
        p = Path(td) / "op.cir"
        p.write_text(text, encoding="utf-8")
        try:
            r = subprocess.run([ng, "-b", str(p)], capture_output=True, text=True,
                               timeout=300, cwd=deck.parent)
        except subprocess.TimeoutExpired:
            return None, "timeout"
    nodes = {}
    for ln in r.stdout.splitlines():
        m = re.match(r"^\s*(\S+)\s*=\s*([-+0-9.eE]+)\s*$", ln)
        if m and not m.group(1).lower().startswith(("i(", "@")) and "#branch" not in m.group(1):
            try:
                nodes[m.group(1)] = float(m.group(2))
            except ValueError:
                pass
    if not nodes:
        tail = (r.stdout + r.stderr).strip().splitlines()[-3:]
        return None, " | ".join(tail)[:200]
    return nodes, ""


def layer2(pvt: bool, workers: int) -> tuple[list, int]:
    ng = os.environ.get("NGSPICE_BIN") or "ngspice"
    decks = deck_files()
    points = [(None, None)]
    if pvt:
        points = [(c, t) for c in range(5) for t in (-40.0, 27.0, 150.0)]
    jobs = [(d, c, t) for d in decks for (c, t) in points]

    def one(job):
        d, c, t = job
        rel = d.relative_to(REPO).as_posix()
        at = "own" if c is None else f"case{c},{t:g}C"
        lv = source_levels(d.read_text(encoding="utf-8", errors="replace"))
        if lv is None:
            skipped.add(rel)
            return []
        if not lv:
            return []
        lo, hi = min(min(lv), 0.0), max(max(lv), 0.0)
        nodes, err = run_op(ng, d, c, t)
        if nodes is None:
            return [finding("R7", f"{rel}@{at}", f"no operating point: {err}")]
        bad = {n: v for n, v in nodes.items()
               if v < lo - RAIL_MARGIN or v > hi + RAIL_MARGIN}
        if not bad:
            return []
        worst = sorted(bad.items(), key=lambda kv: -max(lo - kv[1], kv[1] - hi))[:4]
        return [finding("R7", f"{rel}@{at}",
                        f"{len(bad)} node(s) outside the source range [{lo:g}, {hi:g}] V: "
                        + ", ".join(f"{n} = {v:.3g}" for n, v in worst))]

    out, skipped = [], set()
    with ThreadPoolExecutor(max_workers=workers) as ex:
        for res in ex.map(one, jobs):
            out.extend(res)
    if skipped:
        print(f"layer 2: {len(skipped)} deck(s) skipped, a source level did not resolve: "
              + ", ".join(sorted(skipped)[:8]) + (" ..." if len(skipped) > 8 else ""))
    return out, len(decks) - len(skipped)


# ---------------------------------------------------------------- self-test

CONTROL_BAD = "pdk_validation/baselines/v2_2/circuits/current_mirror_char/results.json"
CONTROL_GOOD = "pdk_validation/baselines/v3_0/circuits/current_mirror_char/results.json"


def selftest() -> None:
    """Known answers, run before every scan. The frozen v2.2 mirror results hold the
    degenerate B_100n MIR_CW solutions (tens of pA among 100 nA neighbours) that were found
    by eye; R4 must flag them. The v3.0 freeze of the same file has none and must be clean.
    A rule edit that blunts R4 fails here instead of passing silently."""
    for rel, want in ((CONTROL_BAD, True), (CONTROL_GOOD, False)):
        p = REPO / rel
        if not p.exists():
            raise SystemExit(f"self-test: control file {rel} is missing")
        out: list = []
        scan_json(rel, json.loads(p.read_text(encoding="utf-8")), "", out)
        hit = any(f["rule"] == "R4" and "B_100n" in f["detail"] and "MIR_CW" in f["detail"]
                  for f in out)
        if hit != want or (not want and out):
            raise SystemExit(f"self-test FAILED on {rel}: expected "
                             f"{'the B_100n MIR_CW outliers' if want else 'no findings'}, "
                             f"got {len(out)} finding(s)")


# ---------------------------------------------------------------- report

def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--ops", action="store_true", help="layer 2: operating-point audit")
    ap.add_argument("--pvt", action="store_true", help="layer 2 at 5 corners x 3 temps")
    ap.add_argument("--workers", type=int, default=max(1, (os.cpu_count() or 2) // 2))
    ap.add_argument("--no-report", action="store_true", help="exit code only")
    a = ap.parse_args()

    selftest()
    acc = load_accepted()
    f1, nfiles = layer1()
    f2, ndecks = layer2(a.pvt, a.workers) if a.ops else ([], 0)
    allf = f1 + f2
    seen, uniq = set(), []
    for f in allf:
        if f["id"] not in seen:
            seen.add(f["id"])
            uniq.append(f)
    new = [f for f in uniq if not is_accepted(f["id"], acc)]
    old = [f for f in uniq if is_accepted(f["id"], acc)]
    # An R7 entry can only be judged by the run that can see it: the full PVT op audit.
    stale = [k for k in acc if (not k.startswith("R7:") or (a.ops and a.pvt))
             and not any(f["id"] == k or (k.endswith("*") and f["id"].startswith(k[:-1]))
                         for f in uniq)]

    if not a.no_report:
        L = ["# Results scan", "",
             "<!-- Generated by tools/scan_results.py -- do not edit by hand. -->", "",
             f"Layer 1: {nfiles} results files. "
             + (f"Layer 2: {ndecks} decks{' at 5 corners x 3 temperatures' if a.pvt else ''}."
                if a.ops else "Layer 2 not run (`--ops`)."), "",
             f"**New findings: {len(new)}.** Accepted: {len(old)}. "
             f"Accepted entries no longer seen: {len(stale)}.", ""]
        for title, rows in (("New findings", new), ("Accepted findings", old)):
            if not rows:
                continue
            L += [f"## {title}", "", "| rule | where | detail | reason accepted |",
                  "|---|---|---|---|"]
            for f in rows:
                why = (is_accepted(f["id"], acc) or {}).get("reason", "")
                L.append(f"| {f['rule']} | `{f['where']}` | {f['detail']} | {why} |"
                         .replace("\n", " "))
            L.append("")
        if stale:
            L += ["## Accepted entries no longer seen", "",
                  "Remove these from accepted.json once confirmed gone.", ""]
            L += [f"- `{k}`" for k in stale] + [""]
        OUT_DIR.mkdir(parents=True, exist_ok=True)
        REPORT.write_text("\n".join(L), encoding="utf-8", newline="\n")
        print(f"scan -> {REPORT.relative_to(REPO).as_posix()}")
    print(f"findings: {len(uniq)} ({len(new)} new, {len(old)} accepted, "
          f"{len(stale)} stale acceptances)")
    for f in new[:40]:
        print(f"  NEW {f['rule']} {f['where']}: {f['detail']}")
    return len(new)


if __name__ == "__main__":
    sys.exit(main())
