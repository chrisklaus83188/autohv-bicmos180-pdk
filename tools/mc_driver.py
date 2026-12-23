#!/usr/bin/env python3
"""External Monte Carlo for the AutoHV PDK (brief v3 S6). ngspice has no MC directive.

    python tools/mc_driver.py --deck x.cir --mode {mismatch,process,both,sensitivity}
        [--sens-of {mismatch,process,both}] --analysis {op,dc,tran,ac}
        [--probe NAME=EXPR ...] --n 200 --seed 0 [--scheme {sobol,lhs,iid}]
        [--at-case K | --at-groups G=s,...] [--spec NAME:LO:HI ...] --out r.json

WHAT IT DRAWS
  mismatch   every knob of every PDK device instance (Z_VT, Z_BETA, Z_W, Z_L on MOS;
             Z_VT on VDMOS; Z_R, Z_C, Z_VBE, Z_BF, Z_IS), one unit normal each. The
             wrapper turns a knob into its 1-sigma Pelgrom shift for that instance's own
             W, L, M, NF, NS, so the driver never needs a coefficient.
  process    ZP_<VAR> for every process variable some instantiated device reads, one
             unit normal each, shared by every device that reads it (that IS the
             correlation: TOX_50 is one draw for every 5 V-oxide device).
  both       the two above, independently.
  sensitivity  deterministic one-at-a-time z = +1 and z = -1 on each column (`--sens-of`
             picks which columns); contribution = (f(+1) - f(-1))/2, sigma = RSS.

HOW
  One ngspice invocation: per sample `alterparam` -> `reset` -> analysis -> measures. The
  deck's own analysis card supplies the analysis for tran/ac; its .meas cards become
  control-mode `meas` commands. `op` reads `--probe NAME=EXPR` (or `*@probe NAME EXPR`
  lines in the deck) through `print` at 10 digits. `dc`, like tran and ac, runs the deck's
  own `.dc` card and its `.meas dc` cards. Every sample's z-row is in the output,
  so any sample can be re-run by hand.

FAILURES
  A failed analysis or measure marks its sample failed; it is never averaged. More than
  --max-fail (default 1 %) failed samples exits 2 after writing the output.

SAMPLING (default scrambled Sobol, D-2026-12-22-9)
  Every scheme maps uniforms through the normal inverse CDF, so each column is N(0,1).
  LHS fixes each column's marginal but not the correlation BETWEEN columns: at N = 200
  that reaches |0.24|, and sigma of a 12-term output wandered 6.9 % seed to seed.
  Scrambled Sobol balances the columns jointly; the same output wandered 1.1 %. Sobol is
  best at N a power of two but stays unbiased at any N. `--scheme lhs` and `iid` remain.

REPRODUCIBILITY
  Draws come from numpy's PCG64 seeded with --seed; nothing random happens inside ngspice
  (native mismatch is off, and native process MC no longer exists). The output carries no
  timestamp, so a repeat run is byte-identical.
"""
from __future__ import annotations

import argparse
import json
import math
import sys
import warnings
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import deckkit as dk  # noqa: E402

CORNERS = dk.ROOT / "models" / "corners.json"
STATE_WORDS = {"0": 0, "typ": 0, "tt": 0, "t": 0,
               "1": 1, "fast": 1, "hi": 1, "ff": 1, "f": 1,
               "2": 2, "slow": 2, "lo": 2, "ss": 2, "s": 2}


# ------------------------------------------------------------------ columns


def columns_for(mode: str, instances: list[dk.Instance], wrappers_used: set[str]
                ) -> list[dict]:
    cols = []
    if mode in ("process", "both"):
        vmap = dk.pdk_variables()
        used = sorted({v for w in wrappers_used for v in vmap[w]})
        cols += [{"param": "zp_%s" % v.lower(), "kind": "process", "variable": v}
                 for v in used]
    if mode in ("mismatch", "both"):
        for inst in instances:
            for k in inst.knobs:
                cols.append({"param": dk.knob_param(inst.path, k), "kind": "mismatch",
                             "instance": inst.path, "device": inst.wrapper, "knob": k})
    return cols


def draw(n: int, d: int, seed: int, scheme: str) -> np.ndarray:
    """N x D unit normals. LHS and Sobol go through the normal inverse CDF."""
    if d == 0:
        return np.zeros((n, 0))
    rng = np.random.default_rng(seed)
    if scheme == "iid":
        return rng.standard_normal((n, d))
    from scipy.stats import norm, qmc
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")      # Sobol warns when n is not a power of two
        if scheme == "lhs":
            u = qmc.LatinHypercube(d=d, rng=rng).random(n)
        elif scheme == "sobol":
            u = qmc.Sobol(d=d, scramble=True, rng=rng).random(n)
        else:
            raise SystemExit("unknown scheme %s" % scheme)
    u = np.clip(u, 1e-12, 1 - 1e-12)
    return norm.ppf(u)


# ------------------------------------------------------------------ corner centre


def corner_base(args, deck: dk.Deck) -> tuple[dict[str, float], dict]:
    """alterparam assignments that set the corner the MC is centred on."""
    base: dict[str, float] = {}
    meta: dict = {}
    deck_sets = sorted(k for k in deck.params if k == "case" or k.startswith("c_"))
    if args.at_case is not None or args.at_groups:
        if deck_sets:
            raise SystemExit("mc_driver: the deck sets %s and --at-case/--at-groups was "
                             "given; choose one place to set the corner" % ", ".join(deck_sets))
    if args.at_case is not None:
        if args.at_case == -1:
            raise SystemExit("mc_driver: --at-case -1 means per-group; use --at-groups")
        base["case"] = float(args.at_case)
        meta["case"] = args.at_case
    elif args.at_groups:
        groups = set(json.loads(CORNERS.read_text(encoding="utf-8"))["per_group"])
        base["case"] = -1.0
        meta["case"] = -1
        meta["groups"] = {}
        for item in args.at_groups.split(","):
            g, _, s = item.partition("=")
            g = g.strip().upper()
            if g not in groups:
                raise SystemExit("mc_driver: unknown group %s" % g)
            st = STATE_WORDS.get(s.strip().lower())
            if st is None:
                raise SystemExit("mc_driver: state %r for %s is not typ/fast/slow (0/1/2)"
                                 % (s, g))
            base["c_%s" % g.lower()] = float(st)
            meta["groups"][g] = st
    else:
        meta["case"] = deck.params.get("case", "0 (default)")
        if deck_sets:
            meta["deck_sets"] = {k: deck.params[k] for k in deck_sets}
    return base, meta


# ------------------------------------------------------------------ statistics


def stats(vals: list[float | None], spec: tuple[float, float] | None) -> dict:
    ok = [v for v in vals if v is not None]
    out: dict = {"n_ok": len(ok), "n_failed": len(vals) - len(ok)}
    if not ok:
        return out
    a = np.array(ok)
    mean = float(a.mean())
    sd = float(a.std(ddof=1)) if len(a) > 1 else 0.0
    out.update(mean=mean, sigma=sd,
               sigma_over_mu=(sd / abs(mean)) if mean != 0 else None,
               min=float(a.min()), max=float(a.max()))
    if spec is not None:
        lo, hi = spec
        out["spec"] = {"lo": lo, "hi": hi}
        out["yield"] = float(np.mean((a >= lo) & (a <= hi)))
    return out


def clean(x):
    """JSON-safe: NaN/inf -> None, numpy -> python."""
    if isinstance(x, dict):
        return {k: clean(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [clean(v) for v in x]
    if isinstance(x, (np.floating, float)):
        f = float(x)
        return f if math.isfinite(f) else None
    if isinstance(x, np.integer):
        return int(x)
    return x


# ------------------------------------------------------------------ main


def parse_args(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--deck", type=Path, required=True)
    ap.add_argument("--mode", choices=("mismatch", "process", "both", "sensitivity"),
                    required=True)
    ap.add_argument("--sens-of", choices=("mismatch", "process", "both"), default="mismatch",
                    help="which columns --mode sensitivity steps (default mismatch)")
    ap.add_argument("--analysis", choices=("op", "dc", "tran", "ac"), default="op",
                    help="op reads --probe/*@probe; dc, tran and ac run the deck's own "
                         "card and its .meas cards (dc added 2026-12-22)")
    ap.add_argument("--probe", action="append", default=[],
                    help="NAME=EXPR, an ngspice vector expression read after the analysis")
    ap.add_argument("--n", type=int, default=200)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--scheme", choices=("iid", "lhs", "sobol"), default="sobol",
                    help="sampling scheme (default sobol: scrambled Sobol; see SAMPLING)")
    ap.add_argument("--at-case", type=int, default=None)
    ap.add_argument("--at-groups", default=None, help="G=state,... with state typ/fast/slow")
    ap.add_argument("--spec", action="append", default=[], help="NAME:LO:HI for yield")
    ap.add_argument("--max-fail", type=float, default=0.01,
                    help="fraction of failed samples above which the run exits 2")
    ap.add_argument("--timeout", type=float, default=None,
                    help="seconds per ngspice invocation (a hung sample is marked failed)")
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--keep-deck", type=Path, default=None,
                    help="also write the generated run deck here (debugging)")
    ap.add_argument("--quiet", action="store_true")
    return ap.parse_args(argv)


def main(argv=None) -> int:
    args = parse_args(argv)
    try:
        deck = dk.load_deck(args.deck)
    except dk.DeckError as exc:
        print("mc_driver: %s" % exc, file=sys.stderr)
        return 1

    # measures
    probes = list(deck.probes)
    for p in args.probe:
        name, sep, expr = p.partition("=")
        if not sep or not name.strip().isidentifier():
            raise SystemExit("mc_driver: --probe wants NAME=EXPR, got %r" % p)
        probes.append((name.strip().lower(), expr.strip()))
    if args.analysis == "op":
        analysis_cmd = "op"
        meas_cmds, meas_names = [], []
    else:
        card = deck.analyses.get(args.analysis)
        if card is None:
            raise SystemExit("mc_driver: --analysis %s but the deck has no .%s card"
                             % (args.analysis, args.analysis))
        analysis_cmd = card
        sel = [(t, n, c) for (t, n, c) in deck.meas if t == args.analysis]
        meas_cmds = [c for (_t, _n, c) in sel]
        meas_names = [n for (_t, n, _c) in sel]
    outputs = meas_names + [n for n, _e in probes]
    if not outputs:
        raise SystemExit("mc_driver: nothing to measure: give --probe (op) or .meas cards "
                         "(tran/ac)")
    if len(set(outputs)) != len(outputs):
        raise SystemExit("mc_driver: measure names repeat: %s" % outputs)
    specs = {}
    for s in args.spec:
        name, lo, hi = s.split(":")
        specs[name.lower()] = (float(lo), float(hi))
    unknown = set(specs) - set(outputs)
    if unknown:
        raise SystemExit("mc_driver: --spec names no measure: %s" % sorted(unknown))

    stepped = args.sens_of if args.mode == "sensitivity" else args.mode
    bind = stepped in ("mismatch", "both")
    try:
        circuit, instances = dk.elaborate(deck, bind_knobs=bind)
    except dk.DeckError as exc:
        print("mc_driver: %s" % exc, file=sys.stderr)
        return 1
    if not instances:
        print("mc_driver: the deck instantiates no PDK device", file=sys.stderr)
        return 1
    wrappers_used = {i.wrapper for i in instances}
    cols = columns_for(stepped, instances, wrappers_used)
    if not cols:
        print("mc_driver: nothing to vary in mode %s" % stepped, file=sys.stderr)
        return 1
    knob_params = [c["param"] for c in cols if c["kind"] == "mismatch"]
    base, corner_meta = corner_base(args, deck)

    # samples
    if args.mode == "sensitivity":
        z = np.zeros((1 + 2 * len(cols), len(cols)))
        for j in range(len(cols)):
            z[1 + 2 * j, j] = 1.0
            z[2 + 2 * j, j] = -1.0
        scheme, n = "one-at-a-time z=+-1", len(z)
    else:
        z = draw(args.n, len(cols), args.seed, args.scheme)
        scheme, n = args.scheme, args.n
    samples = [{c["param"]: float(z[k, j]) for j, c in enumerate(cols)} for k in range(n)]

    try:
        res = dk.run_loop(circuit, {p: 0.0 for p in knob_params}, samples, base,
                          analysis_cmd, meas_cmds, probes, outputs, deck.title,
                          timeout=args.timeout, keep_deck=args.keep_deck)
    except dk.DeckError as exc:
        print("mc_driver: %s" % exc, file=sys.stderr)
        return 1

    failed = [{"sample": k, "reason": r.reason} for k, r in enumerate(res) if not r.ok]
    values = {o: [r.values[o] if r.ok else None for r in res] for o in outputs}

    try:
        deck_name = args.deck.resolve().relative_to(dk.ROOT).as_posix()
    except ValueError:
        deck_name = args.deck.as_posix()
    out: dict = {
        "metadata": {
            "tool": "tools/mc_driver.py",
            "git": dk.git_sha(),
            "ngspice": dk.ngspice_version(dk.find_ngspice()),
            "deck": deck_name,
            "mode": args.mode,
            **({"sens_of": args.sens_of} if args.mode == "sensitivity" else {}),
            "analysis": args.analysis,
            "analysis_command": analysis_cmd,
            "n": n,
            "seed": args.seed if args.mode != "sensitivity" else None,
            "scheme": scheme,
            "corner": corner_meta,
            "instances": [{"path": i.path, "device": i.wrapper} for i in instances],
            "notes": deck.notes,
        },
        "columns": cols,
        "measures": {},
        "failed": failed,
    }
    for o in outputs:
        v = values[o]
        if args.mode == "sensitivity":
            out["measures"][o] = sensitivity_block(v, cols)
        else:
            out["measures"][o] = {**stats(v, specs.get(o)), "values": v}
    out["z"] = z.tolist()

    text = json.dumps(clean(out), indent=1) + "\n"
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(text, encoding="utf-8")

    frac = len(failed) / n
    if not args.quiet:
        summary(out, outputs, args.mode, frac)
    if frac > args.max_fail:
        print("mc_driver: %d of %d samples failed (%.1f %% > %.1f %%); first: %s"
              % (len(failed), n, 100 * frac, 100 * args.max_fail, failed[0]["reason"]),
              file=sys.stderr)
        return 2
    return 0


def sensitivity_block(v: list[float | None], cols: list[dict]) -> dict:
    nominal = v[0]
    contrib, by_term, by_inst, bad = [], {}, {}, []
    for j, c in enumerate(cols):
        fp, fm = v[1 + 2 * j], v[2 + 2 * j]
        if nominal is None or fp is None or fm is None:
            contrib.append(None)
            bad.append(c["param"])
            continue
        s = (fp - fm) / 2.0
        curv = (fp + fm - 2.0 * nominal) / 2.0
        contrib.append({"param": c["param"], "sigma": s, "curvature": curv})
        term = c.get("knob") or c.get("variable")
        by_term[term] = by_term.get(term, 0.0) + s * s
        inst = c.get("instance", "(process)")
        by_inst[inst] = by_inst.get(inst, 0.0) + s * s
    rss = math.sqrt(sum(x["sigma"] ** 2 for x in contrib if x)) if not bad else None
    return {
        "nominal": nominal,
        "sigma_rss": rss,
        "sigma_over_mu": (rss / abs(nominal)) if rss is not None and nominal else None,
        "by_term": {k: math.sqrt(by_term[k]) for k in sorted(by_term)},
        "by_instance": {k: math.sqrt(by_inst[k]) for k in sorted(by_inst)},
        "contributions": contrib,
        "failed_columns": bad,
        "values": v,
    }


def summary(out: dict, outputs: list[str], mode: str, frac: float) -> None:
    md = out["metadata"]
    print("mc_driver: %s  mode=%s  analysis=%s  n=%d  scheme=%s  failed=%.1f %%"
          % (md["deck"], mode, md["analysis"], md["n"], md["scheme"], 100 * frac))
    for o in outputs:
        m = out["measures"][o]
        if mode == "sensitivity":
            print("  %-16s nominal=%-14.6g sigma_rss=%-12.4g (%s)"
                  % (o, m["nominal"] if m["nominal"] is not None else float("nan"),
                     m["sigma_rss"] if m["sigma_rss"] is not None else float("nan"),
                     ", ".join("%s %.3g" % kv for kv in m["by_term"].items())))
        elif m.get("n_ok"):
            som = m["sigma_over_mu"]
            print("  %-16s mean=%-14.6g sigma=%-12.4g sigma/mu=%s%s"
                  % (o, m["mean"], m["sigma"],
                     ("%.3f %%" % (100 * som)) if som is not None else "-",
                     ("  yield=%.3f" % m["yield"]) if "yield" in m else ""))
        else:
            print("  %-16s no successful sample" % o)


if __name__ == "__main__":
    sys.exit(main())
