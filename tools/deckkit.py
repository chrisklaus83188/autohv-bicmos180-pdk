#!/usr/bin/env python3
"""Deck handling shared by tools/mc_driver.py and tools/corner_sweep.py (brief v3 S6).

One parser and one simulation loop, so the MC driver and the corner sweep cannot drift:

  load_deck(path)        read a deck, inline its non-PDK .includes, join continuations,
                         and split it into circuit lines, user subckts, analysis cards,
                         .meas cards, *@probe pragmas and top-level .params.
  elaborate(deck, ...)   enumerate every PDK wrapper instance by hierarchical name and
                         clone each user subckt once PER INSTANTIATION PATH, so two copies
                         of one subckt can carry different mismatch knobs. ngspice gives a
                         subckt's parameters one value per definition, not per instance
                         path, so without the clone both copies would share a draw.
  pdk_variables()        {wrapper: process variables it reads}, from the .lib and .inc
                         text, so a process run draws only what the deck can feel.
  run_loop(...)          ONE ngspice invocation: per sample `alterparam` -> `reset` ->
                         `destroy all` -> analysis -> measures -> print. A failed analysis
                         leaves no vector, so a failed sample can never print the previous
                         sample's value. If ngspice dies mid-run, the run resumes at the
                         next sample and the dead one is marked failed.

Why alterparam drives numbers and never expressions: ngspice's `alterparam` reaches only a
.param whose value is a plain number; on a {...} expression it reports "parameter not
found". That is why every process variable has a numeric input ZP_<VAR> in the .inc, and
why mismatch knobs are bound to numeric top-level params here.

Why the run's working directory is the PDK folder: the .lib's relative
`.include "autohv_bicmos180_case_models.inc"` resolves against ngspice's CWD, not against
the .lib's own folder. Run from anywhere else, it silently picks up whatever .inc sits in
the CWD (or fails).
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
# AUTOHV_PDK_LIB points the tools at another copy of the library -- a negative control
# built in a scratch folder. The .inc is always the one beside that .lib.
PDK_LIB = Path(os.environ.get("AUTOHV_PDK_LIB") or ROOT / "autohv_bicmos180_case.lib").resolve()
PDK_INC = PDK_LIB.parent / "autohv_bicmos180_case_models.inc"
PDK_BASENAMES = {PDK_LIB.name.lower(), PDK_INC.name.lower()}

ANALYSES = ("op", "tran", "ac", "dc", "noise", "pz", "tf", "sens", "disto", "four", "pss", "sp")
RESERVED_PREFIXES = ("mz_", "zp_")
RANDOM_FUNCS = re.compile(r"\b(agauss|gauss|aunif|unif|limit)\s*\(", re.I)


class DeckError(Exception):
    """A deck the driver must not run, with the reason."""


# ------------------------------------------------------------------ ngspice


def find_ngspice() -> str:
    """Same search order as pdk_validation/regression/run_mc.py."""
    cand = os.environ.get("NGSPICE_BIN")
    if cand and Path(cand).exists():
        return cand
    for name in ("ngspice_con", "ngspice_con.exe", "ngspice"):
        p = shutil.which(name)
        if p:
            return p
    for p in (r"C:\Spice64\bin\ngspice_con.exe",
              r"C:\Program Files\ngspice\bin\ngspice_con.exe"):
        if Path(p).exists():
            return p
    raise DeckError("ngspice not found: set NGSPICE_BIN")


def ngspice_version(ng: str) -> str:
    try:
        r = subprocess.run([ng, "-v"], capture_output=True, timeout=30)
    except (OSError, subprocess.TimeoutExpired) as exc:
        return "unknown (%s)" % exc
    text = (r.stdout + r.stderr).decode("utf-8", "replace")
    m = re.search(r"ngspice-(\S+)", text)
    return m.group(0) if m else "unknown"


def git_sha() -> str:
    try:
        sha = subprocess.run(["git", "-C", str(ROOT), "rev-parse", "HEAD"],
                             capture_output=True, text=True, timeout=30).stdout.strip()
        dirty = subprocess.run(["git", "-C", str(ROOT), "status", "--porcelain",
                                "--untracked-files=no"],
                               capture_output=True, text=True, timeout=30).stdout.strip()
    except (OSError, subprocess.TimeoutExpired):
        return "unknown"
    return (sha or "unknown") + ("+dirty" if dirty else "")


# ------------------------------------------------------------------ tokens


def tokenize(line: str) -> list[str]:
    """Whitespace split that keeps {...} and '...' whole and glues `a = b` into `a=b`."""
    line = re.sub(r"\s*=\s*", "=", line)
    toks, cur, depth, quote = [], [], 0, False
    for ch in line:
        if ch == "'" and depth == 0:
            quote = not quote
        elif not quote:
            if ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
        if ch.isspace() and depth == 0 and not quote:
            if cur:
                toks.append("".join(cur))
                cur = []
            continue
        cur.append(ch)
    if cur:
        toks.append("".join(cur))
    return toks


def x_target(toks: list[str]) -> int:
    """Index of the subckt name in an X line: the last token before any parameter."""
    idx = None
    for i, t in enumerate(toks[1:], start=1):
        if "=" in t or t.lower() == "params:":
            break
        idx = i
    if idx is None or idx < 1:
        raise DeckError("cannot find the subckt name in: %s" % " ".join(toks))
    return idx


def param_names(toks: list[str]) -> set[str]:
    return {t.split("=", 1)[0].lower() for t in toks if "=" in t}


def parse_params(text: str) -> dict[str, str]:
    """`.param a=1 b={x*2}` -> {'a': '1', 'b': '{x*2}'} (names lower-cased)."""
    out = {}
    for t in tokenize(text):
        if "=" in t:
            k, v = t.split("=", 1)
            out[k.lower()] = v
    return out


# ------------------------------------------------------------------ deck


@dataclass
class Subckt:
    name: str            # as written
    header: list[str]    # tokens of the .subckt line
    body: list[str]


@dataclass
class Deck:
    path: Path
    title: str
    top: list[str] = field(default_factory=list)          # top-level circuit lines
    subckts: dict[str, Subckt] = field(default_factory=dict)  # lower name -> Subckt
    analyses: dict[str, str] = field(default_factory=dict)    # 'tran' -> 'tran 1n 1u'
    meas: list[tuple[str, str, str]] = field(default_factory=list)  # (type, name, cmd)
    probes: list[tuple[str, str]] = field(default_factory=list)     # (name, expr)
    params: dict[str, str] = field(default_factory=dict)      # top-level .params
    pdk_included: bool = False
    notes: list[str] = field(default_factory=list)


def _read_lines(path: Path, seen: set[Path], notes: list[str], pdk_flag: list[bool],
                first: bool) -> list[str]:
    path = path.resolve()
    if path in seen:
        raise DeckError("include loop at %s" % path)
    seen = seen | {path}
    try:
        raw = path.read_text(encoding="utf-8").splitlines()
    except UnicodeDecodeError:
        raw = path.read_text(encoding="latin-1").splitlines()
    out: list[str] = []
    for n, line in enumerate(raw):
        if first and n == 0:
            out.append(line)          # SPICE title line, never a statement
            continue
        s = line.strip()
        m = re.match(r"\.inc(?:lude)?\s+(.+)$", s, re.I)
        if m:
            target = m.group(1).strip().strip("'\"")
            if Path(target).name.lower() in PDK_BASENAMES:
                pdk_flag[0] = True
                if Path(target).name.lower() != PDK_LIB.name.lower():
                    raise DeckError("include the PDK through %s, not %s"
                                    % (PDK_LIB.name, Path(target).name))
                continue
            inc = Path(target)
            if not inc.is_absolute():
                inc = path.parent / inc
            if not inc.exists():
                raise DeckError("included file not found: %s" % inc)
            out.extend(_read_lines(inc, seen, notes, pdk_flag, first=False))
            continue
        if re.match(r"\.lib\s", s, re.I):
            raise DeckError(".lib calls are not supported by the driver; use .include "
                            "(line: %s)" % s)
        out.append(line)
    return out


def load_deck(path: Path) -> Deck:
    notes: list[str] = []
    pdk = [False]
    lines = _read_lines(Path(path), set(), notes, pdk, first=True)
    deck = Deck(path=Path(path), title=lines[0] if lines else "* deck", notes=notes)
    deck.pdk_included = pdk[0]

    # pragmas first (they are comments), then strip comments, then join continuations
    joined: list[str] = []
    for line in lines[1:]:
        s = line.strip()
        pm = re.match(r"\*@probe\s+(\w+)\s+(.+)$", s, re.I)
        if pm:
            deck.probes.append((pm.group(1).lower(), pm.group(2).strip()))
            continue
        if not s or s.startswith("*"):
            continue
        s = s.split(";", 1)[0].rstrip()
        if not s:
            continue
        if s.startswith("+"):
            if not joined:
                raise DeckError("continuation line with nothing to continue: %s" % s)
            joined[-1] += " " + s[1:].strip()
        else:
            joined.append(s)

    full = "\n".join(joined)
    if re.search(r"\bPROC_ON\b", full, re.I):
        raise DeckError("PROC_ON is retired (docs/DECISIONS.md D-2026-12-21-2): native "
                        "process MC drew a different process at every use. Remove it; "
                        "run process MC with tools/mc_driver.py --mode process.")
    if RANDOM_FUNCS.search(full):
        raise DeckError("the deck calls a random function (agauss/gauss/unif/...). The "
                        "driver cannot seed it, so the run would not be reproducible. "
                        "Let the driver draw: mismatch knobs and ZP_* are its job.")

    in_control = False
    cur: Subckt | None = None
    for s in joined:
        low = s.lower()
        if in_control:
            if low.startswith(".endc"):
                in_control = False
            continue
        if low.startswith(".control"):
            in_control = True
            deck.notes.append("the deck's .control block was dropped; the driver "
                              "supplies its own")
            continue
        if low.split()[0] == ".end":
            # exactly `.end`: a prefix test also swallowed `.endif`, leaving every
            # .if in a subckt unterminated (comparators, 2026-12-23)
            continue
        if re.match(r"\.(if|elseif|else|endif)\b", low) and not any(
                "conditional" in n for n in deck.notes):
            deck.notes.append("the deck has .if/.endif conditionals: they are kept verbatim "
                              "and ngspice resolves them, but the driver enumerates (and "
                              "draws knobs for) every device in every branch")
        if low.startswith(".subckt"):
            if cur is not None:
                raise DeckError("nested .subckt definitions are not supported (%s inside %s)"
                                % (s.split()[1], cur.name))
            toks = tokenize(s)
            cur = Subckt(name=toks[1], header=toks, body=[])
            continue
        if low.startswith(".ends"):
            if cur is None:
                raise DeckError(".ends without .subckt")
            if cur.name.lower() in deck.subckts:
                raise DeckError("subckt %s is defined twice" % cur.name)
            deck.subckts[cur.name.lower()] = cur
            cur = None
            continue
        if cur is not None:
            cur.body.append(s)
            continue
        m = re.match(r"\.(\w+)", low)
        if m and m.group(1) in ANALYSES:
            kind = m.group(1)
            deck.analyses[kind] = s[1:].strip()
            continue
        if m and m.group(1) in ("meas", "measure"):
            toks = tokenize(s)
            if len(toks) < 3:
                raise DeckError("malformed .meas: %s" % s)
            pm = re.match(r"\.meas(?:ure)?\s+\w+\s+\w+\s+param\s*=\s*(['\"]?)(.+)\1\s*$",
                          s, re.I)
            if pm:
                # control-mode `meas` has no param=; earlier measures are vectors by
                # then, so a derived measure is a `let` over them (same expression).
                cmd = "let %s = %s" % (toks[2].lower(), pm.group(2).strip())
            else:
                cmd = "meas " + s.split(None, 1)[1]
            deck.meas.append((toks[1].lower(), toks[2].lower(), cmd))
            continue
        if m and m.group(1) == "param":
            for k, v in parse_params(s[len(".param"):]).items():
                deck.params[k] = v
        deck.top.append(s)
    if cur is not None:
        raise DeckError("subckt %s has no .ends" % cur.name)
    if not deck.pdk_included:
        raise DeckError("the deck does not .include %s" % PDK_LIB.name)

    for k in deck.params:
        if k.startswith(RESERVED_PREFIXES):
            raise DeckError(".param %s: the mz_/zp_ prefixes belong to the driver" % k)
    mm = deck.params.get("mm_on")
    if mm is not None and mm.strip("{} ") not in ("0", "0.0"):
        raise DeckError("the deck sets MM_ON=%s. Native mismatch draws are unseeded and "
                        "would add to the driver's draw; remove it." % mm)
    return deck


# ------------------------------------------------------------------ PDK facts


def _lib_text() -> str:
    return re.sub(r"\n\+", " ", PDK_LIB.read_text(encoding="utf-8"))


def pdk_wrappers() -> dict[str, dict]:
    """{lower name: {'name', 'knobs': [...], 'body': str}} for the 40 wrappers."""
    t = _lib_text()
    out = {}
    for m in re.finditer(r"^\.subckt\s+(\S+)\s+(.*?)$(.*?)^\.ends", t, re.M | re.I | re.S):
        name, head, body = m.group(1), m.group(2), m.group(3)
        ps = head.split("params:", 1)[1] if "params:" in head else ""
        knobs = [p.split("=")[0].upper() for p in tokenize(ps) if p.upper().startswith("Z_")]
        out[name.lower()] = {"name": name, "knobs": knobs, "body": body}
    return out


def process_variables() -> list[str]:
    """Every process variable the .inc exposes through a numeric ZP_ input."""
    t = PDK_INC.read_text(encoding="utf-8")
    return sorted(re.findall(r"^\.param\s+ZP_(\w+)=0\s*$", t, re.M))


def pdk_variables() -> dict[str, list[str]]:
    """{wrapper: sorted process variables its subckt body and its cards read}.

    Read from the text, transitively: the body names Z_* directly (edge bias, gate R)
    and names its *_INT card; the card names Z_* and *_STAT params; a _STAT param
    names Z_*. Knobs (Z_VT, ...) are instance params, not process variables, and are
    excluded by intersecting with the ZP_ list.
    """
    inc = PDK_INC.read_text(encoding="utf-8")
    pvars = set(process_variables())
    cards: dict[str, str] = {}
    for m in re.finditer(r"^\.model\s+(\S+)\s(.*?)(?=^\.model\s|^\.param\s|\Z)", inc,
                         re.M | re.I | re.S):
        cards[m.group(1).lower()] = m.group(2)
    stat = {m.group(1).lower(): m.group(2)
            for m in re.finditer(r"^\.param\s+(\w+_STAT)\s*=\s*(.+)$", inc, re.M | re.I)}

    def zs(text: str, seen: set[str]) -> set[str]:
        found = {z for z in re.findall(r"\bZ_(\w+)", text) if z in pvars}
        for s in re.findall(r"\b(\w+_STAT)\b", text, re.I):
            if s.lower() in stat and s.lower() not in seen:
                seen.add(s.lower())
                found |= zs(stat[s.lower()], seen)
        return found

    out = {}
    for low, w in pdk_wrappers().items():
        found = zs(w["body"], set())
        for tok in set(re.findall(r"\b(\w+)\b", w["body"])):
            if tok.lower() in cards:
                found |= zs(cards[tok.lower()], set())
        out[w["name"]] = sorted(found)
    return out


# ------------------------------------------------------------------ elaboration


@dataclass
class Instance:
    path: str            # hierarchical, lower case, e.g. 'x1.xm2'
    wrapper: str         # canonical wrapper name, e.g. 'NMOS5V0'
    knobs: list[str]     # e.g. ['Z_VT', 'Z_BETA', 'Z_W', 'Z_L']
    preset: list[str]    # knobs the deck already sets on this instance


def knob_param(path: str, knob: str) -> str:
    return "mz_%s_%s" % (re.sub(r"[^0-9a-z]", "_", path.lower()), knob[2:].lower())


def elaborate(deck: Deck, bind_knobs: bool) -> tuple[list[str], list[Instance]]:
    """Return (circuit lines for the run deck, instances sorted by path).

    Every user subckt is cloned per instantiation path. With bind_knobs, each wrapper
    instance gets `Z_<KNOB>={mz_<path>_<knob>}` for every knob it has.
    """
    wrappers = pdk_wrappers()
    clash = set(deck.subckts) & set(wrappers)
    if clash:
        raise DeckError("the deck redefines PDK device(s): %s" % ", ".join(sorted(clash)))
    instances: list[Instance] = []
    clones: list[str] = []
    counter = [0]

    def walk(lines: list[str], prefix: str, depth: int) -> list[str]:
        if depth > 40:
            raise DeckError("subckt nesting deeper than 40 (recursive definition?)")
        out = []
        for s in lines:
            if not s[:1] in ("x", "X"):
                out.append(s)
                continue
            toks = tokenize(s)
            i = x_target(toks)
            sub = toks[i].lower()
            path = prefix + toks[0].lower()
            if sub in wrappers:
                w = wrappers[sub]
                preset = sorted(k.upper() for k in param_names(toks)
                                if k.upper() in w["knobs"])
                instances.append(Instance(path, w["name"], list(w["knobs"]), preset))
                if bind_knobs and w["knobs"]:
                    if preset:
                        raise DeckError("instance %s already sets %s; the driver owns the "
                                        "mismatch knobs in this mode"
                                        % (path, ", ".join(preset)))
                    toks = toks + ["%s={%s}" % (k, knob_param(path, k)) for k in w["knobs"]]
                out.append(" ".join(toks))
            elif sub in deck.subckts:
                sc = deck.subckts[sub]
                counter[0] += 1
                clone = "%s__p%d" % (sc.name, counter[0])
                body = walk(sc.body, path + ".", depth + 1)
                head = list(sc.header)
                head[1] = clone
                clones.append("\n".join([" ".join(head)] + body + [".ends %s" % clone]))
                toks[i] = clone
                out.append(" ".join(toks))
            else:
                raise DeckError("instance %s calls %s, which is neither a PDK device nor a "
                                "subckt defined in the deck" % (path, toks[i]))
        return out

    top = walk(deck.top, "", 0)
    instances.sort(key=lambda x: x.path)
    names = [knob_param(x.path, k) for x in instances for k in x.knobs]
    if len(names) != len(set(names)):
        raise DeckError("two instance paths sanitise to the same knob name; rename one")
    return clones + top, instances


# ------------------------------------------------------------------ loop


@dataclass
class Sample:
    values: dict[str, float | None]
    ok: bool
    reason: str = ""


def _fmt(v: float) -> str:
    return repr(float(v))


def control_block(samples: list[dict[str, float]], base: dict[str, float],
                  analysis: str, meas_cmds: list[str], probes: list[tuple[str, str]],
                  outputs: list[str], start: int) -> list[str]:
    c = [".control", "set noaskquit", "option numdgt=10"]
    for k, v in base.items():
        c.append("alterparam %s=%s" % (k, _fmt(v)))
    for k in range(start, len(samples)):
        for name, v in samples[k].items():
            c.append("alterparam %s=%s" % (name, _fmt(v)))
        c += ["reset", "destroy all", "echo @@S %d" % k, analysis]
        c += meas_cmds
        for name, expr in probes:
            c.append("let %s = %s" % (name, expr))
        c.append("echo @@P %d" % k)
        for name in outputs:
            c.append("print %s" % name)
        c.append("echo @@E %d" % k)
    c += ["quit", ".endc"]
    return c


def _parse(stdout: str, outputs: list[str], start: int, n: int
           ) -> tuple[dict[int, Sample], int | None]:
    """Samples seen in this invocation, and the sample in progress when it ended."""
    got: dict[int, Sample] = {}
    cur, in_print, vals, err = None, False, {}, ""
    want = set(outputs)
    for line in stdout.splitlines():
        m = re.match(r"@@([SPE]) (\d+)\s*$", line.strip())
        if m:
            tag, k = m.group(1), int(m.group(2))
            if tag == "S":
                cur, in_print, vals, err = k, False, {}, ""
            elif tag == "P" and k == cur:
                in_print = True
            elif tag == "E" and k == cur:
                missing = [o for o in outputs if o not in vals]
                bad = [o for o in outputs if o in vals and vals[o] is None]
                reason = ""
                if err:
                    # ngspice reports a failed measure as an Error line and then still
                    # prints the measure as 0 (comparators, 2026-12-23): never a value
                    reason = "ngspice error during the sample: %s" % err
                elif missing:
                    reason = "no value for %s (analysis or measure failed)" % ", ".join(missing)
                elif bad:
                    reason = "non-finite or non-scalar value for %s" % ", ".join(bad)
                got[k] = Sample({o: vals.get(o) for o in outputs}, not reason, reason)
                cur, in_print = None, False
            continue
        if cur is not None and not err:
            em = re.search(r"\bError:\s*(.*)$", line)
            if em:
                err = em.group(1).strip()[:120] or "Error"
        if cur is not None and in_print:
            pm = re.match(r"\s*(\w+)\s*=\s*(\S+)\s*(.*)$", line)
            if pm and pm.group(1).lower() in want:
                name = pm.group(1).lower()
                try:
                    v = float(pm.group(2).rstrip(","))
                    if pm.group(3).strip() or pm.group(2).endswith(","):
                        v = None          # complex or a vector: not a scalar measure
                    elif v != v or v in (float("inf"), float("-inf")):
                        v = None
                except ValueError:
                    v = None
                vals[name] = v
    return got, cur


def run_loop(circuit: list[str], params: dict[str, float], samples: list[dict[str, float]],
             base: dict[str, float], analysis: str, meas_cmds: list[str],
             probes: list[tuple[str, str]], outputs: list[str], title: str,
             ng: str | None = None, timeout: float | None = None,
             keep_deck: Path | None = None) -> list[Sample]:
    """Run every sample; return one Sample per input, in order. Never raises on a
    failed sample: it is reported, and the caller decides what a failure rate means."""
    ng = ng or find_ngspice()
    outputs = [o.lower() for o in outputs]
    result: dict[int, Sample] = {}
    start = 0
    tmp = Path(tempfile.mkdtemp(prefix="mcdrv_"))
    try:
        while start < len(samples):
            deck = [title if title.startswith("*") else "* " + title,
                    '.include "%s"' % PDK_LIB.as_posix()]
            deck += [".param %s=0" % p for p in params]
            deck += circuit
            deck += control_block(samples, base, analysis, meas_cmds, probes, outputs, start)
            deck.append(".end")
            f = tmp / "run.cir"
            f.write_text("\n".join(deck) + "\n", encoding="utf-8")
            if keep_deck is not None and start == 0:
                keep_deck.write_text("\n".join(deck) + "\n", encoding="utf-8")
            proc = subprocess.Popen([ng, "-b", str(f)], cwd=str(PDK_LIB.parent),
                                    stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            try:
                out, _err = proc.communicate(timeout=timeout)
            except subprocess.TimeoutExpired:
                proc.kill()
                out, _err = proc.communicate()
            got, in_progress = _parse(out.decode("utf-8", "replace"), outputs, start,
                                      len(samples))
            result.update(got)
            done = [k for k in got]
            if in_progress is not None and in_progress not in result:
                result[in_progress] = Sample({o: None for o in outputs}, False,
                                             "ngspice exited or timed out during the sample")
            last = max(list(result) + [start - 1])
            if last + 1 >= len(samples):
                break
            if not done and in_progress is None:
                # ngspice produced nothing at all: the deck itself does not load.
                err = _err.decode("utf-8", "replace").strip().splitlines()[-15:]
                raise DeckError("ngspice ran no sample; the deck does not load:\n  "
                                + "\n  ".join(err))
            start = last + 1
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return [result.get(k, Sample({o: None for o in outputs}, False, "never ran"))
            for k in range(len(samples))]
