"""Shared plumbing for the brief-v3 acceptance scripts (B2-B10).

Each script b<NN>_*.py exposes run() -> list[Check] and a main(). run_all.py collects the
rows into the B-table. Every check carries the measured value AND its bound, so a reader
can see how close a pass is; `ok=None` marks a row that is reported, not gated (the brief
says "report" for it, or the item is not applicable and the row says why).

Decks run with cwd = the PDK directory and include the library by absolute path. ngspice is
found the same way the tools find it (NGSPICE_BIN, then PATH).
"""
from __future__ import annotations

import json
import math
import re
import statistics
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
import deckkit  # noqa: E402

LIB = deckkit.PDK_LIB
INC = deckkit.PDK_INC
DRIVER = ROOT / "tools" / "mc_driver.py"
SWEEP = ROOT / "tools" / "corner_sweep.py"
STAT_MODEL = ROOT / "models" / "stat_model.json"

N, SEED, SCHEME = 200, 0, "sobol"        # brief S10 N and seed; scheme per D-2026-12-22-9


@dataclass
class Check:
    item: str          # e.g. "B2"
    name: str          # what is checked
    value: str         # measured, formatted
    bound: str         # the bound, formatted
    ok: bool | None    # None = reported, not gated

    @property
    def verdict(self) -> str:
        return {True: "PASS", False: "FAIL", None: "report"}[self.ok]


def within(x: float, target: float, rel: float) -> bool:
    return abs(x - target) <= rel * abs(target)


def stat_model() -> dict:
    return json.loads(STAT_MODEL.read_text(encoding="utf-8"))


def ngspice(deck: str, timeout: int = 600) -> str:
    with tempfile.TemporaryDirectory() as td:
        f = Path(td) / "acc.cir"
        f.write_text(deck, encoding="utf-8", newline="\n")
        r = subprocess.run([deckkit.find_ngspice(), "-b", str(f)], cwd=LIB.parent,
                           capture_output=True, text=True, timeout=timeout)
    return r.stdout + r.stderr


def op_runs(circuit: list[str], probes: dict[str, str], alters: list[dict[str, float]],
            analysis: str = "op") -> list[dict[str, float]]:
    """One ngspice invocation: for each alter-set, alterparam -> reset -> analysis -> read.

    `probes` maps a name to an ngspice expression; the values come back per alter-set.
    An empty dict in `alters` means "as written". alterparam reaches only top-level numeric
    .params (the ZP_* hooks); instance parameters go in the circuit text.
    """
    lines = ["* acceptance", ".include \"%s\"" % LIB.as_posix(), *circuit,
             ".control", "option numdgt=12"]
    for k, a in enumerate(alters):
        for p, v in a.items():
            lines.append("alterparam %s=%.12g" % (p, v))
        lines += ["reset", analysis]
        for name, expr in probes.items():
            lines.append("let q%d_%s = %s" % (k, name, expr))
            lines.append("print q%d_%s" % (k, name))
        for p in a:                                   # back to nominal for the next set
            lines.append("alterparam %s=0" % p)
    lines += [".endc", ".end", ""]
    out = ngspice("\n".join(lines))
    res = []
    for k in range(len(alters)):
        row = {}
        for name in probes:
            m = re.search(r"^q%d_%s\s*=\s*(\S+)" % (k, re.escape(name)), out, re.M | re.I)
            if not m:
                raise SystemExit("acceptance: no value for %s (set %d)\n%s"
                                 % (name, k, out[-2500:]))
            row[name] = float(m.group(1).rstrip(","))
        res.append(row)
    return res


def driver(deck_lines: list[str], tag: str, *args: str, ok_codes=(0,),
           td: Path | None = None, deck_tag: str | None = None
           ) -> tuple[dict | None, int, str]:
    """Run tools/mc_driver.py on a deck written from `deck_lines`. Returns (json, rc, log).

    The deck file is named by `deck_tag` (default `tag`); the output by `tag`. The deck's
    name is recorded in the output metadata, so a repeat-run comparison must reuse it.
    """
    own = td is None
    tmp = Path(tempfile.mkdtemp()) if own else td
    deck = tmp / ("%s.cir" % (deck_tag or tag))
    out = tmp / ("%s.json" % tag)
    deck.write_text("\n".join(["* acceptance %s" % tag, ".include \"%s\"" % LIB.as_posix(),
                               *deck_lines, ".end", ""]), encoding="utf-8", newline="\n")
    r = subprocess.run([sys.executable, str(DRIVER), "--deck", str(deck), "--out", str(out),
                        "--quiet", *args], capture_output=True, text=True, timeout=1800)
    log = r.stdout + r.stderr
    if r.returncode not in ok_codes:
        raise SystemExit("acceptance: mc_driver %s exited %d\n%s" % (tag, r.returncode, log))
    data = json.loads(out.read_text(encoding="utf-8")) if out.exists() else None
    return data, r.returncode, log


def mc(deck_lines: list[str], tag: str, mode: str, analysis: str = "op",
       extra: tuple[str, ...] = (), td: Path | None = None) -> dict:
    data, _, _ = driver(deck_lines, tag, "--mode", mode, "--analysis", analysis,
                        "--n", str(N), "--seed", str(SEED), "--scheme", SCHEME, *extra, td=td)
    return data


def values(data: dict, name: str) -> list[float]:
    return [v for v in data["measures"][name]["values"] if v is not None]


def sd(xs: list[float]) -> float:
    return statistics.stdev(xs)


def ln_ratio_sd(a: list[float], b: list[float]) -> float:
    return statistics.stdev([math.log(x / y) for x, y in zip(a, b)])


def table(rows: list[Check]) -> str:
    out = ["| item | check | measured | bound | verdict |", "|---|---|---|---|---|"]
    for c in rows:
        out.append("| %s | %s | %s | %s | %s |" % (c.item, c.name, c.value, c.bound,
                                                   c.verdict))
    return "\n".join(out)


def main_for(run) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    rows = run()
    print(table(rows))
    bad = [c for c in rows if c.ok is False]
    print("\n%d checks, %d gated, %d FAIL" % (len(rows), sum(c.ok is not None for c in rows),
                                             len(bad)))
    return 1 if bad else 0
