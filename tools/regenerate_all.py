#!/usr/bin/env python3
"""Regenerate every published number in docs/ and circuits/ from the current models, in
dependency order, then record what produced them (acceptance B12).

Why this exists: results files carry a model TAG (`v3.0-stats`) in their provenance, but the
library changed several times under that one tag (D-2026-12-26-1..6, D-2026-12-27-1). A tag
cannot say whether a number is current. This script records a FINGERPRINT of the model
library next to a hash of every output it wrote, in pdk_validation/acceptance/b12_manifest.json.
B12 (`pdk_validation/acceptance/b12_published.py`) fails if the library has changed since, if
an output no longer matches its recorded hash (hand edit, partial rerun), or if the report
fences are stale. Change a model, and B12 stays red until this script is run again.

Geometry is never re-sized here (Chris, 2026-12-24: "resimulate", not redesign):
  - current_mirror_char/build_designs.py is not run (it re-sizes);
  - delay_pulse_design/dp_run.py is not run (it re-bisects the resistor lengths); its
    results.json / REPORT.md stay the labelled design-time sizing record (`v2-grounded`),
    and the current-model numbers are CHARACTERIZATION.md / char.json;
  - async_run.py is not run (it re-sizes); async_char.py re-characterizes cells.lib as is.
Historical records are not rerun: circuits/mc_mismatch_check/ (the program's v2.2 "before"
evidence, frozen into pdk_validation/baselines/) and pdk_validation/baselines/.

Usage:
    python tools/regenerate_all.py                 # everything (hours on 12 cores)
    python tools/regenerate_all.py --only mirror   # one step group (repeatable); the manifest
                                                   # is then NOT rewritten
    python tools/regenerate_all.py --list
    python tools/regenerate_all.py --record-only   # rewrite the manifest without running
                                                   # (only after a run you have just done)
"""
import argparse
import hashlib
import json
import os
import subprocess
import sys
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
MANIFEST = REPO / "pdk_validation" / "acceptance" / "b12_manifest.json"
# The files every simulation in the repo reads its models from: the case library includes the
# generated model cards and nothing else (checked by fingerprint_inputs()).
MODEL_FILES = ("autohv_bicmos180_case.lib", "autohv_bicmos180_case_models.inc")

GP = ("general_purpose", "general_purpose_1v8", "general_purpose_3v3")
RR = ("rail_to_rail_1v8", "rail_to_rail_3v3", "rail_to_rail_5v0")

# (group, working directory, argv, outputs written: repo-relative globs)
STEPS = [
    # run_all.py without --no-score exits with the scorecard's hard-fail count (5 known
    # VDMOS capacitance rows since D-2026-12-28-1), which is not a run failure; score separately with --exit-zero so
    # a nonzero rc here always means a crash.
    ("characterization", "pdk_validation/characterization", ["run_all.py", "--no-score"],
     ["pdk_validation/characterization/results/characterization-results.json"]),
    ("characterization", "pdk_validation/characterization", ["score.py", "--exit-zero"],
     ["docs/characterization-scorecard.md"]),
    ("sizing", "pdk_validation/characterization", ["sizing_guide.py", "vdmos"],
     ["pdk_validation/characterization/results/sizing_vdmos.json"]),
    ("sizing", "pdk_validation/characterization", ["sizing_guide.py", "bsim"],
     ["pdk_validation/characterization/results/sizing_bsim.json"]),
    ("sizing", "pdk_validation/characterization", ["sizing_guide.py", "depletion"],
     ["pdk_validation/characterization/results/sizing_depletion.json"]),
    ("sizing", "pdk_validation/characterization", ["gen_sizing_docs.py"],
     ["docs/sizing-guide.md", "docs/sizing-guide.json"]),
] + [
    ("comparators", "circuits/comparators/" + d, ["run_comparators.py"],
     ["circuits/comparators/%s/comparator_results.json" % d]) for d in GP
] + [
    ("comparators", "circuits/comparators/" + d, ["run_saturation.py"],
     ["circuits/comparators/%s/saturation_margin.json" % d]) for d in GP
] + [
    ("comparators", "circuits/comparators/" + d, ["run_saturation.py", "--pvt"],
     ["circuits/comparators/%s/saturation_icmr.json" % d]) for d in GP
] + [
    ("comparators", "circuits/comparators/" + d, ["run_rr.py"],
     ["circuits/comparators/%s/comparator_results.json" % d]) for d in RR
] + [
    ("comparators", "circuits/comparators/" + d, ["run_saturation.py"],
     ["circuits/comparators/%s/saturation_margin.json" % d]) for d in RR
] + [
    ("mirror", "circuits/current_mirror_char", ["run_phase0.py"],
     ["circuits/current_mirror_char/phase0.json"]),
    ("mirror", "circuits/current_mirror_char", ["run_dc.py"],
     ["circuits/current_mirror_char/results.json"]),
    ("mirror", "circuits/current_mirror_char", ["run_mc.py"],
     ["circuits/current_mirror_char/mc_results.json"]),
    ("mirror", "circuits/current_mirror_char", ["run_sb_check.py"],
     ["circuits/current_mirror_char/sb_check.json"]),
    ("mirror", "circuits/current_mirror_char", ["compute_metrics.py"],
     ["circuits/current_mirror_char/metrics.csv", "circuits/current_mirror_char/crosscheck.json"]),
    ("mirror", "circuits/current_mirror_char", ["make_plots.py"], []),
    ("delay_pulse", "circuits/delay_pulse_design", ["dp_char.py"], []),
    ("delay_pulse", "circuits/delay_pulse_design", ["dp_char_dly.py"],
     ["circuits/delay_pulse_design/char.json"]),
    ("delay_pulse", "circuits/delay_pulse_design", ["char_report.py"],
     ["circuits/delay_pulse_design/CHARACTERIZATION.md"]),
    ("delay_pulse", "circuits/delay_pulse_design", ["verify.py"], []),
    ("ramp", "circuits/delay_cells_voltage_ramp", ["run_ramp.py"],
     ["circuits/delay_cells_voltage_ramp/results.json"]),
    ("async", "circuits/async_logic_design", ["async_char.py"],
     ["circuits/async_logic_design/results.json"]),
    ("async", "circuits/async_logic_design", ["report.py"],
     ["circuits/async_logic_design/REPORT.md"]),
    ("async", "circuits/async_logic_design", ["summary.py"],
     ["circuits/async_logic_design/SUMMARY.md"]),
] + [
    ("tg", "circuits/transmission_gates", [s], ["circuits/transmission_gates/results/%s.json" % o])
    for s, o in (("01_ron_vs_level.py", "01_level"), ("02_ratio.py", "02_ratio"),
                 ("03_size_ladder.py", "03_ladder"), ("04_pvt.py", "04_pvt"),
                 ("05_limits.py", "05_limits"))
] + [
    ("tg", "circuits/transmission_gates", ["gen_cells.py"], []),
    ("tg", "circuits/transmission_gates", ["06_verify.py"],
     ["circuits/transmission_gates/results/06_verify.json"]),
    ("tg", "circuits/transmission_gates", ["report.py"],
     ["circuits/transmission_gates/REPORT.md"]),
    ("lvlsh", "circuits/hv_charge_pump/hv_up_lvlsh", ["run_lvlsh.py"],
     ["circuits/hv_charge_pump/hv_up_lvlsh/lvlsh_results.json",
      "circuits/hv_charge_pump/hv_up_lvlsh/REPORT.md"]),
    # Last: rewrites every AUTOGEN fence in the circuit reports from the results above.
    # The fenced reports mix prose with generated tables, so they are not hashed (a prose edit
    # would trip B12); B12 checks their fences against the results with `report_refresh --check`.
    ("refresh", "circuits", ["report_refresh.py"], []),
]


def norm_sha(path: Path) -> str:
    """sha256 of a file with CRLF folded to LF: .gitattributes stores text as LF, so a Windows
    and a Linux checkout of the same commit must hash the same."""
    data = path.read_bytes()
    if b"\0" not in data[:8000]:
        data = data.replace(b"\r\n", b"\n")
    return hashlib.sha256(data).hexdigest()


def fingerprint_inputs() -> dict:
    """The model files' hashes, after checking the library includes nothing else."""
    lib = (REPO / MODEL_FILES[0]).read_text(encoding="utf-8")
    incs = [ln.split('"')[1] for ln in lib.splitlines()
            if ln.lower().startswith((".include", ".lib ")) and '"' in ln]
    extra = sorted(set(incs) - set(MODEL_FILES))
    if extra:
        raise SystemExit("regenerate_all: the library includes %s, which the fingerprint does "
                         "not cover; add it to MODEL_FILES" % extra)
    return {f: norm_sha(REPO / f) for f in MODEL_FILES}


def outputs(steps) -> list:
    return sorted({o for _, _, _, outs in steps for o in outs})


def record(steps, log):
    missing = [o for o in outputs(steps) if not (REPO / o).is_file()]
    if missing:
        raise SystemExit("regenerate_all: declared outputs missing: %s" % missing)
    man = {
        "_about": "Written by tools/regenerate_all.py after a full run; checked by "
                  "pdk_validation/acceptance/b12_published.py. Do not edit.",
        "model_fingerprint": fingerprint_inputs(),
        "outputs": {o: norm_sha(REPO / o) for o in outputs(steps)},
        "steps": log,
    }
    MANIFEST.write_text(json.dumps(man, indent=1) + "\n", encoding="utf-8", newline="\n")
    print("wrote", MANIFEST.relative_to(REPO))


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--only", action="append", help="step group (repeatable)")
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--record-only", action="store_true")
    a = ap.parse_args()
    groups = list(dict.fromkeys(g for g, *_ in STEPS))
    if a.list:
        for g, wd, argv, outs in STEPS:
            print("%-16s %-42s %s" % (g, wd, " ".join(argv)))
        return 0
    if a.only and set(a.only) - set(groups):
        raise SystemExit("unknown group(s) %s; groups: %s" % (set(a.only) - set(groups), groups))
    if a.record_only:
        record(STEPS, [])
        return 0
    steps = [s for s in STEPS if not a.only or s[0] in a.only]
    env = dict(os.environ, PYTHONIOENCODING="utf-8")
    log, failed = [], []
    for g, wd, argv, outs in steps:
        t0 = time.time()
        print("[%s] %s: python %s" % (g, wd, " ".join(argv)), flush=True)
        r = subprocess.run([sys.executable, "-u"] + argv, cwd=REPO / wd, env=env,
                           capture_output=True, text=True, encoding="utf-8", errors="replace")
        dt = time.time() - t0
        tail = (r.stdout + r.stderr).strip().splitlines()[-3:]
        print("    rc=%d  %.0f s  %s" % (r.returncode, dt, " | ".join(tail)[:300]), flush=True)
        log.append({"group": g, "cwd": wd, "argv": argv, "rc": r.returncode,
                    "wall_s": round(dt)})
        if r.returncode != 0:
            failed.append("%s %s" % (wd, " ".join(argv)))
    if failed:
        print("FAILED steps (manifest not written):\n  " + "\n  ".join(failed))
        return 1
    if a.only:
        print("partial run: manifest not rewritten (run without --only to record)")
        return 0
    record(STEPS, log)
    return 0


if __name__ == "__main__":
    sys.exit(main())
