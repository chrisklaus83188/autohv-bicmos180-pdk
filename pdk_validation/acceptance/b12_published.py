#!/usr/bin/env python3
"""B12: every published number in docs/ and circuits/ was regenerated on the CURRENT models.

A model tag cannot show this: the library changed several times under `v3.0-stats`. So
`tools/regenerate_all.py` records, after a full successful run, a fingerprint of the model
files next to a hash of every output it wrote (b12_manifest.json). This item checks:

  - the manifest exists and its run covered every step, each with exit 0;
  - the model files still hash to the recorded fingerprint (a model change since the run
    turns B12 red until regenerate_all.py is run again);
  - every recorded output still hashes the same (a hand edit or a partial rerun turns it red);
  - the AUTOGEN fences in the circuit reports match their results (`report_refresh --check`);
  - negative control: a perturbed fingerprint is caught by the same comparison.

Reported, not regenerated (and why): circuits/mc_mismatch_check/ and pdk_validation/baselines/
are the frozen "before" records; delay_pulse_design results.json/REPORT.md are the labelled
design-time sizing record (re-running dp_run.py would re-size; current numbers are in
CHARACTERIZATION.md).
"""
from __future__ import annotations

import json
import subprocess
import sys

from _accept import ROOT, Check, main_for

sys.path.insert(0, str(ROOT / "tools"))
import regenerate_all as RA  # noqa: E402


def compare(recorded: dict, current: dict) -> list[str]:
    return sorted(k for k in set(recorded) | set(current) if recorded.get(k) != current.get(k))


def run() -> list[Check]:
    rows = []
    if not RA.MANIFEST.is_file():
        return [Check("B12", "b12_manifest.json present (tools/regenerate_all.py run)",
                      "missing", "present", False)]
    man = json.loads(RA.MANIFEST.read_text(encoding="utf-8"))

    steps = man.get("steps", [])
    want = [(wd, argv) for _, wd, argv, _ in RA.STEPS]
    got = [(s["cwd"], s["argv"]) for s in steps]
    rows.append(Check("B12", "recorded run covers every regenerate_all step, in order",
                      "%d of %d" % (sum(g == w for g, w in zip(got, want)), len(want)),
                      "all %d" % len(want), got == want))
    bad_rc = [s for s in steps if s["rc"] != 0]
    rows.append(Check("B12", "every recorded step exited 0", "%d nonzero" % len(bad_rc),
                      "0", not bad_rc and bool(steps)))

    fp_now = RA.fingerprint_inputs()
    diff = compare(man["model_fingerprint"], fp_now)
    rows.append(Check("B12", "model files unchanged since the regeneration (%s)"
                      % ", ".join(RA.MODEL_FILES),
                      "changed: " + ", ".join(diff) if diff else "identical", "identical",
                      not diff))

    outs_now = {o: RA.norm_sha(ROOT / o) if (ROOT / o).is_file() else None
                for o in man["outputs"]}
    diff = compare(man["outputs"], outs_now)
    missing_decl = sorted(set(RA.outputs(RA.STEPS)) - set(man["outputs"]))
    rows.append(Check("B12", "recorded outputs unchanged since the regeneration",
                      "%d of %d differ%s" % (len(diff), len(man["outputs"]),
                                             (": " + ", ".join(diff[:4])) if diff else ""),
                      "0 differ", not diff))
    rows.append(Check("B12", "every output regenerate_all declares is in the manifest",
                      "%d missing" % len(missing_decl), "0", not missing_decl))

    r = subprocess.run([sys.executable, str(ROOT / "circuits" / "report_refresh.py"), "--check"],
                       cwd=ROOT / "circuits", capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    last = (r.stdout + r.stderr).strip().splitlines()[-1:] or ["(no output)"]
    rows.append(Check("B12", "report fences match the results (report_refresh --check)",
                      last[0][:80].replace("|", "/"), "exit 0", r.returncode == 0))

    k = next(iter(fp_now))
    caught = bool(compare({**fp_now, k: "0" * 64}, fp_now))
    rows.append(Check("B12", "negative control: a perturbed model fingerprint is caught",
                      "caught" if caught else "missed", "caught", caught))

    for what, why in (
            ("circuits/mc_mismatch_check/", "frozen v2.2 'before' evidence (its REPORT says so)"),
            ("pdk_validation/baselines/", "frozen baselines, by definition"),
            ("circuits/delay_pulse_design/results.json, REPORT.md",
             "design-time sizing record, labelled v2-grounded; dp_run.py would re-size. "
             "Current-model numbers: CHARACTERIZATION.md")):
        rows.append(Check("B12", "not regenerated: " + what, why, "reported", None))
    return rows


if __name__ == "__main__":
    sys.exit(main_for(run))
