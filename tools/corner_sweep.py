#!/usr/bin/env python3
"""Deterministic corner runs on any deck (brief v3 S1.2, S6). Same loop as mc_driver.py.

    python tools/corner_sweep.py --deck x.cir --analysis {op,tran,ac} [--probe NAME=EXPR ...]
        ( --preset 0-16 | --groups NMOS5V0=slow,RPOLY_HI=hi [--groups ...] | --exhaustive )
        --out r.json

  --preset LIST     presets by number: "0-16", "1,2,13".
  --groups SPEC     one full-control combination (case = -1); repeat for several. A group
                    not named is typical. States: typ/fast/slow, also 0/1/2, hi/lo, ff/ss.
  --exhaustive      find the k PDK groups the deck instantiates and run all 3^k
                    combinations. Deterministic and assumption-free; refuses above
                    --max-runs (default 3^8 = 6561) rather than run for a day.

For every measure the output reports the minimum and the maximum and the run that produced
each. A combination whose groups pull a shared variable both ways carries a
`shared_variable_conflicts` entry, in the same {VAR: ["GROUP+", "GROUP-"]} form that
models/corners.json uses for presets: the variable sits at typical (docs/corners.md,
"Shared variables are set, never summed").

The deck must not set `case` or any `c_<GROUP>` itself: the sweep owns them.
"""
from __future__ import annotations

import argparse
import itertools
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import deckkit as dk  # noqa: E402
from mc_driver import STATE_WORDS, clean  # noqa: E402

CORNERS = dk.ROOT / "models" / "corners.json"
STATE_NAME = {0: "typ", 1: "fast/hi", 2: "slow/lo"}


def parse_presets(text: str, known: set[str]) -> list[int]:
    out = []
    for part in text.split(","):
        part = part.strip()
        if "-" in part:
            a, b = part.split("-")
            out += list(range(int(a), int(b) + 1))
        elif part:
            out.append(int(part))
    bad = [c for c in out if c != 0 and str(c) not in known]
    if bad:
        raise SystemExit("corner_sweep: unknown preset(s) %s" % bad)
    return out


def parse_groups(text: str, groups: set[str]) -> dict[str, int]:
    sel = {}
    for item in text.split(","):
        g, _, s = item.partition("=")
        g = g.strip().upper()
        if g not in groups:
            raise SystemExit("corner_sweep: unknown group %s" % g)
        st = STATE_WORDS.get(s.strip().lower())
        if st is None:
            raise SystemExit("corner_sweep: state %r for %s is not typ/fast/slow" % (s, g))
        sel[g] = st
    return sel


def conflicts(sel: dict[str, int], per_group: dict) -> dict[str, list[str]]:
    """Shared variables the selected groups pull both ways (same rule as build_corners)."""
    who: dict[str, list[str]] = {}
    for g in sorted(sel):
        st = sel[g]
        if st == 0:
            continue
        sign = 1 if st == 1 else -1
        for var, val in per_group[g]["z_corner"].items():
            if val:
                who.setdefault(var, []).append("%s%s" % (g, "+" if sign * val > 0 else "-"))
    return {v: w for v, w in sorted(who.items())
            if any(x.endswith("+") for x in w) and any(x.endswith("-") for x in w)}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--deck", type=Path, required=True)
    ap.add_argument("--analysis", choices=("op", "tran", "ac"), default="op")
    ap.add_argument("--probe", action="append", default=[])
    mx = ap.add_mutually_exclusive_group(required=True)
    mx.add_argument("--preset")
    mx.add_argument("--groups", action="append")
    mx.add_argument("--exhaustive", action="store_true")
    ap.add_argument("--max-runs", type=int, default=3 ** 8)
    ap.add_argument("--timeout", type=float, default=None)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--keep-deck", type=Path, default=None)
    ap.add_argument("--quiet", action="store_true")
    args = ap.parse_args(argv)

    cj = json.loads(CORNERS.read_text(encoding="utf-8"))
    per_group = cj["per_group"]
    try:
        deck = dk.load_deck(args.deck)
        circuit, instances = dk.elaborate(deck, bind_knobs=False)
    except dk.DeckError as exc:
        print("corner_sweep: %s" % exc, file=sys.stderr)
        return 1
    owned = sorted(k for k in deck.params if k == "case" or k.startswith("c_"))
    if owned:
        print("corner_sweep: the deck sets %s; the sweep owns the corner" % ", ".join(owned),
              file=sys.stderr)
        return 1
    used = sorted({i.wrapper for i in instances})

    # measures (same rules as the driver)
    probes = list(deck.probes)
    for p in args.probe:
        name, sep, expr = p.partition("=")
        if not sep or not name.strip().isidentifier():
            raise SystemExit("corner_sweep: --probe wants NAME=EXPR, got %r" % p)
        probes.append((name.strip().lower(), expr.strip()))
    if args.analysis == "op":
        analysis_cmd, meas_cmds, meas_names = "op", [], []
    else:
        card = deck.analyses.get(args.analysis)
        if card is None:
            raise SystemExit("corner_sweep: no .%s card in the deck" % args.analysis)
        analysis_cmd = card
        sel_m = [(t, n, c) for (t, n, c) in deck.meas if t == args.analysis]
        meas_cmds = [c for _t, _n, c in sel_m]
        meas_names = [n for _t, n, _c in sel_m]
    outputs = meas_names + [n for n, _e in probes]
    if not outputs:
        raise SystemExit("corner_sweep: nothing to measure")

    # runs: (label, alterparam assignment, description)
    all_c = ["c_%s" % g.lower() for g in sorted(per_group)]
    runs: list[tuple[str, dict[str, float], dict]] = []
    if args.preset:
        for c in parse_presets(args.preset, set(cj["presets"])):
            label = cj["presets"][str(c)]["label"] if str(c) in cj["presets"] else "typical"
            runs.append(("case %d" % c, {"case": float(c)},
                         {"case": c, "label": label,
                          "shared_variable_conflicts":
                              cj["presets"].get(str(c), {}).get("shared_variable_conflicts", {})}))
    else:
        if args.exhaustive:
            k = len(used)
            if 3 ** k > args.max_runs:
                print("corner_sweep: %d groups -> %d runs exceeds --max-runs %d"
                      % (k, 3 ** k, args.max_runs), file=sys.stderr)
                return 1
            combos = [dict(zip(used, states)) for states in
                      itertools.product((0, 1, 2), repeat=k)]
        else:
            combos = [parse_groups(g, set(per_group)) for g in args.groups]
        for sel in combos:
            assign = {"case": -1.0}
            assign.update({c: 0.0 for c in all_c})
            assign.update({"c_%s" % g.lower(): float(s) for g, s in sel.items()})
            label = ", ".join("%s=%s" % (g, STATE_NAME[s]) for g, s in sorted(sel.items())
                              if s) or "all typical"
            runs.append((label, assign,
                         {"case": -1, "groups": {g: s for g, s in sorted(sel.items())},
                          "shared_variable_conflicts": conflicts(sel, per_group)}))

    try:
        res = dk.run_loop(circuit, {}, [a for _l, a, _d in runs], {}, analysis_cmd,
                          meas_cmds, probes, outputs, deck.title, timeout=args.timeout,
                          keep_deck=args.keep_deck)
    except dk.DeckError as exc:
        print("corner_sweep: %s" % exc, file=sys.stderr)
        return 1

    rows = []
    for (label, _a, desc), r in zip(runs, res):
        rows.append({"run": label, **desc, "ok": r.ok, "reason": r.reason or None,
                     "values": r.values if r.ok else {o: None for o in outputs}})
    worst = {}
    for o in outputs:
        ok = [(row["values"][o], row["run"]) for row in rows if row["ok"]]
        if not ok:
            worst[o] = None
            continue
        lo = min(ok)
        hi = max(ok)
        worst[o] = {"min": lo[0], "min_run": lo[1], "max": hi[0], "max_run": hi[1]}
    try:
        deck_name = args.deck.resolve().relative_to(dk.ROOT).as_posix()
    except ValueError:
        deck_name = args.deck.as_posix()
    out = {
        "metadata": {"tool": "tools/corner_sweep.py", "git": dk.git_sha(),
                     "ngspice": dk.ngspice_version(dk.find_ngspice()), "deck": deck_name,
                     "analysis": args.analysis, "analysis_command": analysis_cmd,
                     "mode": "preset" if args.preset else
                             ("exhaustive" if args.exhaustive else "groups"),
                     "groups_instantiated": used, "runs": len(runs),
                     "instances": [{"path": i.path, "device": i.wrapper} for i in instances],
                     "notes": deck.notes},
        "worst": worst,
        "failed": [{"run": r["run"], "reason": r["reason"]} for r in rows if not r["ok"]],
        "rows": rows,
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(clean(out), indent=1) + "\n", encoding="utf-8")

    if not args.quiet:
        print("corner_sweep: %s  %s  %d runs  %d failed  groups=%s"
              % (deck_name, out["metadata"]["mode"], len(runs), len(out["failed"]),
                 ",".join(used)))
        for o in outputs:
            w = worst[o]
            if w:
                print("  %-14s min %-13.6g (%s)\n  %-14s max %-13.6g (%s)"
                      % (o, w["min"], w["min_run"], "", w["max"], w["max_run"]))
        for row in rows:
            if row["shared_variable_conflicts"] and not args.preset:
                print("  conflict in [%s]: %s held at typical -- %s"
                      % (row["run"], ", ".join(row["shared_variable_conflicts"]),
                         "; ".join("%s pulled %s" % (v, "/".join(w)) for v, w in
                                   row["shared_variable_conflicts"].items())))
    return 1 if out["failed"] else 0


if __name__ == "__main__":
    sys.exit(main())
