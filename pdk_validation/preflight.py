#!/usr/bin/env python3
"""device_limits.csv pre-flight reader (phase-4 Step 2.6).

Closes the phase-0 finding that `device_limits.csv` had ZERO code readers: this
module parses the v2 schema (geometry + V/I/P/T abs-max ratings) and validates
that testbench bias points sit inside the rated safe-operating area. The
characterization orchestrator calls `preflight_report()` at startup, so every
harness run now reads the file.

CLI:
    python pdk_validation/preflight.py            # summary + self-consistency check
    python pdk_validation/preflight.py --check    # + check the rated operating points
"""
from __future__ import annotations
import csv, re, sys
import re
from pathlib import Path

CSV_PATH = Path(__file__).resolve().parent / "device_limits.csv"
LIB_PATH = Path(__file__).resolve().parents[1] / "autohv_bicmos180_case.lib"

# v2.2-defaults: which wrapper `params:` defaults must equal a device_limits minimum.
# (M / Z_* are not size floors; not asserted.)
_DEFAULT_PARAMS = ("W", "L", "AREA")


def _um(tok: str):
    """Parse a SPICE default value token ('0.40u', '3u', '5.4u', '0.04') -> float
    in the CSV's unit (um for W/L, unitless for AREA)."""
    m = re.match(r"^([-+0-9.eE]+)\s*([a-zA-Z]*)$", tok.strip())
    if not m:
        return None
    v = float(m.group(1))
    suf = m.group(2).lower()
    scale = {"": 1.0, "u": 1.0, "um": 1.0, "n": 1e-3, "m": 1e3}.get(suf)
    return v * scale if scale is not None else None


def parse_wrapper_defaults(path: Path = LIB_PATH) -> dict[str, dict[str, float]]:
    """device -> {param: default_value} from every `.subckt NAME ... params: ...` line."""
    out: dict[str, dict[str, float]] = {}
    for line in path.read_text().splitlines():
        m = re.match(r"\.subckt\s+(\S+)\s+.*params:(.*)$", line)
        if not m:
            continue
        dev, tail = m.group(1), m.group(2)
        d = {}
        for p in _DEFAULT_PARAMS:
            mm = re.search(rf"\b{p}=(\S+)", tail)
            if mm:
                val = _um(mm.group(1))
                if val is not None:
                    d[p] = val
        if d:
            out[dev] = d
    return out


def check_defaults_equal_minima(lim: dict, defaults: dict | None = None) -> list[str]:
    """Assert every wrapper `params:` default equals its device_limits minimum
    (the v2.2-defaults contract: placing a device yields the smallest buildable one)."""
    defaults = defaults if defaults is not None else parse_wrapper_defaults()
    out = []
    for dev, params in defaults.items():
        dl = lim.get(dev, {})
        for p, dval in params.items():
            row = dl.get(p)
            if row is None or not isinstance(row["min"], (int, float)):
                out.append(f"{dev}.{p}: default {dval:g} but no device_limits minimum row")
                continue
            if abs(dval - row["min"]) > 1e-9 * max(1.0, abs(row["min"])):
                out.append(f"{dev}.{p}: default {dval:g} != device_limits min {row['min']:g} {row['unit']}")
    return out


def load_limits(path: Path = CSV_PATH) -> dict[str, dict[str, dict]]:
    """device -> param -> {min,max,unit,basis,note} (min/max as float where numeric)."""
    lim: dict[str, dict[str, dict]] = {}
    with path.open(newline="") as fh:
        for r in csv.DictReader(fh):
            def num(x):
                try:
                    return float(x)
                except (TypeError, ValueError):
                    return x
            lim.setdefault(r["device"], {})[r["param"]] = dict(
                min=num(r["min"]), max=num(r["max"]),
                unit=r.get("unit", ""), basis=r.get("basis", ""), note=r.get("note", ""))
    return lim


# param used to bound each terminal-pair voltage, most-conservative first
_VOLT_LIMIT = {
    "vds": ("Vds_dcmax", "Vds_absmax"), "vgs": ("Vgs_dcmax", "Vgs_absmax"),
    "vgd": ("Vgd_absmax",), "vce": ("Vce_max",), "vcb": ("Vcb_max",),
    "vr": ("Vr_absmax",), "vop": ("Vop_max", "Vabs_max"),
}


def check_bias(device: str, biases: dict[str, float],
               lim: dict | None = None) -> list[str]:
    """biases e.g. {'vds': 5.0, 'vgs': 5.0}. Return a list of violation strings."""
    lim = lim or load_limits()
    dl = lim.get(device, {})
    out: list[str] = []
    for term, v in biases.items():
        params = _VOLT_LIMIT.get(term.lower())
        if not params:
            continue
        rng = next((dl[p] for p in params if p in dl), None)
        if rng is None or not isinstance(rng["min"], (int, float)):
            continue
        if v < rng["min"] or v > rng["max"]:
            out.append(f"{device}: {term}={v:g} outside [{rng['min']:g},{rng['max']:g}] {rng['unit']}")
    return out


def self_consistency(lim: dict) -> list[str]:
    """dcmax must be inside absmax; min < max on every numeric row."""
    problems = []
    for dev, params in lim.items():
        for p, r in params.items():
            if isinstance(r["min"], (int, float)) and isinstance(r["max"], (int, float)):
                if r["min"] > r["max"]:
                    problems.append(f"{dev}.{p}: min {r['min']} > max {r['max']}")
        if "Vds_dcmax" in params and "Vds_absmax" in params:
            d, a = params["Vds_dcmax"], params["Vds_absmax"]
            if isinstance(d["max"], (int, float)) and isinstance(a["max"], (int, float)):
                if abs(d["max"]) > abs(a["max"]) + 1e-9:
                    problems.append(f"{dev}: |Vds_dcmax| {d['max']} > |Vds_absmax| {a['max']}")
    return problems


# rated operating points the characterization harness actually drives (Vds=Vds_dcmax's
# rating source): these MUST sit inside abs-max. A representative sanity set.
_RATED = {
    "NMOS5V0": {"vds": 5.0, "vgs": 5.0}, "PMOS5V0": {"vds": -5.0, "vgs": -5.0},
    "NMOS12V": {"vds": 12.0, "vgs": 12.0}, "NDMOS200V": {"vds": 200.0, "vgs": 5.0},
    "PDMOS200V": {"vds": -200.0, "vgs": -5.0}, "NDMOS40V": {"vds": 40.0, "vgs": 5.0},
    "NPN_HV": {"vce": 20.0}, "DZ_24V": {"vr": 22.0},
}



def declared_params() -> dict:
    """{subckt: set of declared parameter names} from EVERY tracked .lib.

    Not just the PDK library: the cell libraries under circuits/ declare their own subckts,
    and checking instances against the PDK list alone would report every cell instance as
    undeclared.
    """
    import subprocess
    root = Path(__file__).resolve().parents[1]
    files = subprocess.run(["git", "ls-files", "*.lib"], cwd=str(root),
                           capture_output=True, check=True).stdout.decode().split()
    out = {}
    for rel in files:
        if rel.endswith(".lib.in"):
            continue
        try:
            txt = (root / rel).read_text(encoding="utf-8")
        except Exception:
            continue
        for m in re.finditer(r"^\.subckt\s+(\S+)\s+(.*)$", txt, re.M | re.I):
            name, rest = m.group(1), m.group(2)
            names = set()
            tail = re.split(r"\bparams:\s*", rest, maxsplit=1)
            if len(tail) == 2:
                names = set(re.findall(r"(\w+)\s*=", tail[1]))
            out.setdefault(name.upper(), set()).update(names)
    return out


def check_undeclared_instance_params() -> list:
    """Every X instance's parameters must be DECLARED by the subckt it calls.

    ngspice accepts a parameter the subckt does not declare -- no error, no warning, no
    effect. That is how the mirror characterisation ran for its whole life believing it was
    applying a deterministic mismatch: the value was set, nothing consumed it, and every
    result looked plausible. A typo in a knob name fails exactly the same way, silently.
    """
    import subprocess
    root = Path(__file__).resolve().parents[1]
    decl = declared_params()
    files = subprocess.run(["git", "ls-files", "*.cir", "*.sp", "*.lib", "*.net"],
                           cwd=str(root), capture_output=True, check=True).stdout.decode().split()
    bad = []
    for rel in files:
        r = rel.replace("\\", "/")
        if r.startswith("pdk_validation/baselines/") or r.endswith(".lib.in"):
            continue
        try:
            txt = (root / rel).read_text(encoding="utf-8")
        except Exception:
            continue
        for lineno, line in enumerate(txt.splitlines(), 1):
            if not re.match(r"^[Xx]\S+\s", line):
                continue
            body = line.split(";")[0].split("$")[0]
            toks = body.split()
            kv = [t for t in toks if "=" in t]
            if not kv:
                continue
            # the subckt name is the last bare token before the first key=value
            first_kv = toks.index(kv[0])
            if first_kv < 2:
                continue
            sub = toks[first_kv - 1].upper()
            if sub not in decl:
                continue                      # not a subckt we can see; not our business
            for t in kv:
                key = t.split("=", 1)[0]
                if key and key not in decl[sub]:
                    bad.append("%s:%d  %s passes %s, which %s does not declare"
                               % (r, lineno, toks[0], key, sub))
    return bad


# Where a PROC_ON mention is legitimate without a citation: history, frozen baselines and
# the pristine template the generator strips. Anything else must cite the decision.
PROC_ON_HISTORY = ("docs/backlog/", "docs/handoffs/", "docs/CHANGELOG.md", "docs/DECISIONS.md",
                   "docs/characterization-inventory.md", "pdk_validation/baselines/",
                   "autohv_bicmos180_case_models.inc.in",
                   # the v2.2 "before" evidence of the MC program, frozen with the baseline
                   "circuits/mc_mismatch_check/results/")
# Generated artifacts made with native PROC_ON that regenerate in Phase 7. Listed as
# warnings until then; Phase 7 empties this tuple, which turns any leftover into a failure.
PROC_ON_PHASE7 = ("pdk_validation/characterization/decks/", "pdk_validation/characterization/results/",
                  "circuits/current_mirror_char/netlists/", "circuits/current_mirror_char/MIRROR_CHAR.md",
                  "circuits/delay_pulse_design/decks/", "circuits/delay_pulse_design/CHARACTERIZATION.md")
PROC_ON_CITE = "D-2026-12-21-2"


def check_retired_proc_on() -> tuple[list[str], list[str]]:
    """Native process MC (PROC_ON) is retired: the .inc no longer reads it, so a deck that
    still sets PROC_ON=1 runs TYPICAL with no error. Every tracked mention must therefore be
    history, a Phase 7 regeneration item, or a line within 3 lines of a citation of
    docs/DECISIONS.md D-2026-12-21-2. Returns (failures, phase-7 warnings)."""
    import subprocess
    root = Path(__file__).resolve().parents[1]
    files = subprocess.run(["git", "grep", "-l", "PROC_ON"], cwd=str(root),
                           capture_output=True).stdout.decode().split()
    bad, later = [], []
    for rel in files:
        r = rel.replace("\\", "/")
        if r.startswith(PROC_ON_HISTORY) or r == "pdk_validation/preflight.py":
            continue
        if r.startswith(PROC_ON_PHASE7):
            later.append(r)
            continue
        lines = (root / rel).read_bytes().decode("utf-8", "replace").splitlines()
        for i, line in enumerate(lines):
            if "PROC_ON" not in line:
                continue
            window = lines[max(0, i - 3): i + 4]
            if not any(PROC_ON_CITE in w for w in window):
                bad.append("%s:%d  mentions the retired PROC_ON without citing %s: %s"
                           % (r, i + 1, PROC_ON_CITE, line.strip()[:90]))
    return bad, later


_CASE_RE = re.compile(r"(?<![\w])case\s*=\s*\{?\s*(-?\d+)", re.I)
_CSEL_RE = re.compile(r"(?<![\w])c_([A-Z][A-Z0-9_]*)\s*=\s*\{?\s*(-?\d+)", re.I)
_DECK_SUFFIXES = (".cir", ".sp", ".spice", ".net", ".spi")


_ANALYSIS_RE = re.compile(r"^\s*(tran|op|dc|ac|noise|run)\b", re.I)


def case_with_group_selectors(text: str) -> list[str]:
    """Selectors c_<GROUP> act only at case = -1 (docs/corners.md): with any other case the
    .inc ignores them WITHOUT a warning, so a deck asking for `case=1` plus `c_NMOS5V0=2`
    silently gets plain case 1. Returns the offending assignments, empty if legal.

    The check follows the deck in order: `.param` and control-mode `alterparam` update one
    state, and the state is checked at every control-mode analysis line and at the end of
    the file. A deck that runs case 0..4 and then case=-1 with selectors is legal; a
    file-wide set of values cannot tell it from a mixed one (D-2026-12-22-14 note)."""
    state_case = None
    sels: dict[str, int] = {}
    bad: list[str] = []

    def check(where: str) -> None:
        on = sorted((g, v) for g, v in sels.items() if v != 0)
        if on and state_case is not None and state_case != -1:
            msg = "case=%d with %s%s" % (state_case, ", ".join("c_%s=%d" % s for s in on), where)
            if msg not in bad:
                bad.append(msg)

    for n, line in enumerate(text.splitlines(), 1):
        if line.lstrip().startswith("*"):
            continue
        for v in _CASE_RE.findall(line):
            state_case = int(v)
        for g, v in _CSEL_RE.findall(line):
            sels[g.upper()] = int(v)
        if _ANALYSIS_RE.match(line):
            check(" (at line %d)" % n)
    check("")
    return bad


def check_case_with_c() -> list[str]:
    """Every tracked deck: no case != -1 combined with a non-zero c_<GROUP> (Phase 5)."""
    import subprocess
    root = Path(__file__).resolve().parents[1]
    files = subprocess.run(["git", "ls-files"], cwd=str(root),
                           capture_output=True).stdout.decode().split("\n")
    bad = []
    for rel in files:
        if not rel.lower().endswith(_DECK_SUFFIXES):
            continue
        text = (root / rel).read_bytes().decode("utf-8", "replace")
        if "c_" not in text:
            continue
        bad += ["%s: %s" % (rel, m) for m in case_with_group_selectors(text)]
    return bad


def preflight_report(check_rated: bool = True) -> int:
    """Read device_limits.csv, print a summary, validate. Return violation count."""
    lim = load_limits()
    n_rat = sum(1 for d in lim.values() if any(k.endswith("max") or k.startswith("V") for k in d))
    print(f"[preflight] device_limits.csv: {len(lim)} devices, "
          f"{sum(len(v) for v in lim.values())} limit rows, {n_rat} with abs-max ratings")
    problems = self_consistency(lim)
    # v2.2-defaults: wrapper defaults must equal their device_limits minima.
    dflt = parse_wrapper_defaults()
    dmin = check_defaults_equal_minima(lim, dflt)
    problems += dmin
    print(f"[preflight] defaults=minima check: {len(dflt)} wrappers, "
          f"{'OK -- every default equals its fabrication minimum' if not dmin else str(len(dmin))+' MISMATCH'}")
    if check_rated:
        for dev, bias in _RATED.items():
            problems += check_bias(dev, bias, lim)
    # Every X instance's parameters must be DECLARED by the subckt it calls. ngspice accepts
    # an undeclared one silently -- no error, no warning, no effect -- which is how the mirror
    # characterisation spent its whole life believing it applied a deterministic mismatch.
    undecl = check_undeclared_instance_params()
    problems += undecl
    print("[preflight] instance-parameter check: %s"
          % ("OK -- every X instance parameter is declared by its subckt"
             if not undecl else "%d UNDECLARED" % len(undecl)))
    retired, later = check_retired_proc_on()
    problems += retired
    print("[preflight] retired-PROC_ON check: %s%s"
          % ("OK" if not retired else "%d UNCITED MENTION(S)" % len(retired),
             "; %d generated file(s) made with it regenerate in Phase 7" % len(later)
             if later else ""))
    csel = check_case_with_c()
    problems += csel
    print("[preflight] case/c_ check: %s"
          % ("OK -- no deck sets c_<GROUP> with case != -1" if not csel
             else "%d deck(s) set c_<GROUP> where it is ignored" % len(csel)))
    if problems:
        print(f"[preflight] {len(problems)} violation(s):")
        for p in problems:
            print("   ! " + p)
    else:
        print("[preflight] OK: ratings self-consistent and rated operating points within SOA")
    return len(problems)


if __name__ == "__main__":
    sys.exit(1 if preflight_report("--check" in sys.argv or True) else 0)
