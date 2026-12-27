#!/usr/bin/env python3
"""Build the corner preset table from the measured directions (brief v3 section 3.4).

Reads `models/stat_model.json` and `models/stat_directions.json` and writes
`models/corners.json` plus a markdown table for `docs/corners.md`.

A preset selects groups; each group sets every variable it depends on to +-3 sigma
(per-variable convention, ruling Q1). Because the global variables are independent
unit normals, the Mahalanobis distance of a preset is the Euclidean norm of its
z-vector.

Shared-variable rule (brief v3 section 3.4; decision 2026-12-21): a shared variable
is SET by the selected groups, never summed. If every selected group pulls it the
same way it sits at that group's +-3; if they disagree it sits at typical (0) and
the conflict is recorded. One die has one poly CD and one oxide: the earlier
summing rule put DL_POLY at -24 sigma in FF (eight MOS groups each adding -3),
which turned a drawn 0.18 um NMOS1V8 into a 0.100 um device with 2.12x the
typical current. That is a variable counted eight times, not a pessimistic
corner.

  python tools/build_corners.py
  python tools/build_corners.py --check     # non-zero if corners.json is stale
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MODEL = ROOT / "models" / "stat_model.json"
DIRECTIONS = ROOT / "models" / "stat_directions.json"
OUT = ROOT / "models" / "corners.json"

MOS_N = ["NMOS1V8", "NMOS3V3", "NMOS5V0", "NMOS12V"]
MOS_P = ["PMOS1V8", "PMOS3V3", "PMOS5V0", "PMOS12V"]
VDMOS_N = ["NDMOS20V", "NDMOS40V", "NDMOS60V", "NDMOS80V", "NDMOS120V", "NDMOS200V",
           "DNMOS20V"]          # DNMOS20V is an N-channel depletion device
VDMOS_P = ["PDMOS20V", "PDMOS40V", "PDMOS60V", "PDMOS80V", "PDMOS120V", "PDMOS200V"]
VDMOS = VDMOS_N + VDMOS_P
LV_MOS = MOS_N + MOS_P
RES = ["RPOLY_HI", "RPOLY_LO", "RNWELL", "RNPLUS", "RPPLUS"]
CAP = ["CMIM_STD", "CMIM_HI", "CMOM", "CFRINGE"]
BJT = ["NPN_LV", "PNP_LAT", "NPN_HV", "PNP_HV"]
DIO = ["DIO_PN", "DIO_FAST", "DIO_SCH", "DZ_5V6", "DZ_12V", "DZ_24V"]
# Drain/source junction breakdown of the BSIM3 devices (D-2026-12-26-6): its own groups,
# built from each MOS group's bv_share (a current-driven BVdss bench), because breakdown
# has no lever on the Id benches that set the speed corners. "lo" = LOWER breakdown.
MOS_BV = [g + "_BV" for g in LV_MOS]

# case -> (label, {group: +1 fast/hi | -1 slow/lo})
def _all(groups, sign):
    return {g: sign for g in groups}


PRESETS: dict[int, tuple[str, dict[str, int]]] = {
    0: ("typical, nothing moved", {}),
    1: ("FF: all MOS fast", {**_all(LV_MOS, +1), **_all(VDMOS, +1)}),
    2: ("SS: all MOS slow", {**_all(LV_MOS, -1), **_all(VDMOS, -1)}),
    # Explicit N/P lists, not a name-prefix test: DNMOS20V starts with "D" and so
    # fell into neither side, silently dropping out of FS/SF (ruling 2026-09-19 S2).
    3: ("FS: n-type fast, p-type slow", {**_all(MOS_N, +1), **_all(MOS_P, -1),
                                         **_all(VDMOS_N, +1), **_all(VDMOS_P, -1)}),
    4: ("SF: n-type slow, p-type fast", {**_all(MOS_N, -1), **_all(MOS_P, +1),
                                         **_all(VDMOS_N, -1), **_all(VDMOS_P, +1)}),
    5: ("LV fast, HV slow", {**_all(LV_MOS, +1), **_all(VDMOS, -1)}),
    6: ("LV slow, HV fast", {**_all(LV_MOS, -1), **_all(VDMOS, +1)}),
    7: ("all resistors lo", _all(RES, -1)),
    8: ("all resistors hi", _all(RES, +1)),
    9: ("all capacitors lo", _all(CAP, -1)),
    10: ("all capacitors hi", _all(CAP, +1)),
    11: ("BJT and diodes lo", {**_all(BJT, -1), **_all(DIO, -1)}),
    12: ("BJT and diodes hi", {**_all(BJT, +1), **_all(DIO, +1)}),
    13: ("slow everything", {**_all(LV_MOS, -1), **_all(VDMOS, -1), **_all(RES, -1),
                             **_all(CAP, -1), **_all(BJT, -1), **_all(DIO, -1)}),
    14: ("fast everything", {**_all(LV_MOS, +1), **_all(VDMOS, +1), **_all(RES, +1),
                             **_all(CAP, +1), **_all(BJT, +1), **_all(DIO, +1)}),
    15: ("SS with resistors lo", {**_all(LV_MOS, -1), **_all(VDMOS, -1), **_all(RES, -1)}),
    16: ("FF with resistors hi", {**_all(LV_MOS, +1), **_all(VDMOS, +1), **_all(RES, +1)}),
    17: ("MOS junction breakdown lo", _all(MOS_BV, -1)),
    18: ("MOS junction breakdown hi", _all(MOS_BV, +1)),
}


def z_corner_of(rec: dict) -> dict[str, float]:
    """The SIGN-OFF corner vector: every variable at its own +/-3 sigma (ruling Q1).

    Two conventions turn a statistical model into a corner, and they are not the same
    point:

      joint 3 sigma   z = 3*g/|g|, the point on the group's 3 sigma ellipsoid that
                      maximises the metric. Mahalanobis exactly 3. This is the honest
                      3 sigma of the distribution and is what MC and yield reasoning
                      want. Kept per group as `z_direction`.

      per-variable    z_i = 3*sign(g_i), every contributing variable at its own 3 sigma
      3 sigma         simultaneously. Mahalanobis 3*sqrt(k) for k contributors, i.e.
                      more pessimistic by sqrt(k). This is what production corner
                      libraries ship and what docs/corners.md already described.

    A sign-off corner is deliberately the pessimistic one, so the builder now emits it.
    Variables excluded for having no lever contribute nothing and stay absent, exactly
    as before -- this changes the magnitude of each component, never the membership.
    """
    return {var: 3.0 if g > 0 else -3.0
            for var, g in rec["g_classic"].items() if g != 0.0}


def build() -> dict:
    model = json.loads(MODEL.read_text(encoding="utf-8"))
    dirs = json.loads(DIRECTIONS.read_text(encoding="utf-8"))["groups"]
    # Each BSIM3 group's breakdown bench becomes a group of its own, <dev>_BV.
    for g in LV_MOS:
        bv = (dirs.get(g) or {}).get("bv_share")
        if bv:
            dirs[g + "_BV"] = {"kind": "mos_bv", "g_classic": bv["g_classic"],
                               "z_fast": bv["z_fast"], "excluded": bv["excluded"],
                               "bench": bv["bench"]}

    presets = {}
    for case, (label, selection) in PRESETS.items():
        z: dict[str, float] = {}
        pulls: dict[str, list[float]] = {}
        contributors: dict[str, list[str]] = {}
        missing = []
        for group, sign in selection.items():
            rec = dirs.get(group)
            if rec is None:
                missing.append(group)
                continue
            for var, val in z_corner_of(rec).items():
                pulls.setdefault(var, []).append(sign * val)
                contributors.setdefault(var, []).append(
                    f"{group}{'+' if sign * val > 0 else '-'}")
        # Set, never sum: agreeing pulls give +-3, disagreeing pulls give typical.
        for var, vals in pulls.items():
            if all(v > 0 for v in vals):
                z[var] = max(vals)
            elif all(v < 0 for v in vals):
                z[var] = min(vals)
            else:
                z[var] = 0.0
        # a shared variable pulled both ways by different groups
        conflicts = {}
        for var, who in contributors.items():
            if len(who) > 1 and any(w.endswith("+") for w in who) and any(w.endswith("-") for w in who):
                conflicts[var] = who
        presets[case] = {
            "label": label,
            "groups": selection,
            "z": {k: round(v, 6) for k, v in sorted(z.items()) if abs(v) > 1e-12},
            "mahalanobis": round(math.sqrt(sum(v * v for v in z.values())), 4),
            "shared_variable_conflicts": conflicts,
            "missing_groups": missing,
        }

    per_group = {}
    for g, r in dirs.items():
        zc = z_corner_of(r)
        per_group[g] = {
            "kind": r["kind"],
            # The sign-off corner: every variable at its own +/-3 sigma.
            "z_corner": {k: round(v, 6) for k, v in zc.items()},
            "mahalanobis_corner": round(math.sqrt(sum(v * v for v in zc.values())), 4),
            # The joint-3-sigma worst-case direction, kept for MC and sensitivity work.
            # Never mix the two: this one is the honest 3 sigma of the distribution.
            "z_direction": {k: round(v, 6) for k, v in r["z_fast"].items()},
            "mahalanobis_direction": 3.0,
            "terms": len(zc),
            "excluded": r["excluded"],
            "bench": r["bench"],
        }
    return {
        "_meta": {
            "program": "v3.0-stats",
            "status": "Stop A preview: built from measured directions; no .inc is generated from it yet",
            "source": ["models/stat_model.json", "models/stat_directions.json"],
            "distance": "Mahalanobis = Euclidean norm of z, because the global variables are "
                        "independent unit normals",
            "corner_construction": "per-variable +-3 sigma (ruling Q1): every variable a group "
                                   "depends on is set to its own 3 sigma simultaneously, sign from "
                                   "the measured direction. This is the sign-off convention and is "
                                   "deliberately more pessimistic than the joint 3 sigma point by "
                                   "sqrt(k) for k contributors.",
            "single_group_distance": "3*sqrt(k) for k contributing variables; see per_group "
                                     "mahalanobis_corner. The joint-3-sigma direction "
                                     "(mahalanobis_direction) is exactly 3.0 and is kept per group "
                                     "for MC and sensitivity work.",
            "shared_variable_rule": "set, never summed (brief v3 section 3.4; decision 2026-12-21): "
                                    "a shared variable pulled the same way by every selected group "
                                    "sits at +-3; pulled both ways it sits at typical (0) and the "
                                    "conflict is listed per preset.",
        },
        "presets": presets,
        "per_group": per_group,
    }


def markdown(data: dict) -> str:
    rows = ["| case | preset | groups moved | variables | Mahalanobis |",
            "|---|---|---|---|---|"]
    for case in sorted(data["presets"], key=int):
        p = data["presets"][case]
        rows.append("| %s | %s | %d | %d | **%.2f** |"
                    % (case, p["label"], len(p["groups"]), len(p["z"]), p["mahalanobis"]))
    return "\n".join(rows)


MD = ROOT / "docs" / "corners.md"
MD_FIRST, MD_LAST = "<!-- BEGIN distances -->", "<!-- END distances -->"


def md_block(data: dict) -> str:
    """The generated distance table that lives between the markers in docs/corners.md."""
    conflicts = [str(c) for c, p in data["presets"].items() if p["shared_variable_conflicts"]]
    names = ", ".join(sorted(conflicts, key=int)) if conflicts else "none"
    return "\n".join([MD_FIRST, markdown(data), "",
                      "Presets with shared-variable conflicts: **" + names
                      + "** \u2014 see above.", MD_LAST])


def md_current_block() -> str | None:
    body = MD.read_text(encoding="utf-8")
    if MD_FIRST not in body or MD_LAST not in body:
        return None
    return body[body.index(MD_FIRST):body.index(MD_LAST) + len(MD_LAST)]


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--check", action="store_true", help="exit 1 if corners.json is stale")
    ap.add_argument("--markdown", action="store_true", help="print the docs/corners.md table (it is also printed on a normal run)")
    ap.add_argument("--write-md", action="store_true",
                    help="regenerate the table inside docs/corners.md between its markers")
    args = ap.parse_args(argv)

    data = build()
    text = json.dumps(data, indent=1) + "\n"
    if args.check:
        # The term-count invariant first: corners.json can be perfectly current and still
        # be built from a direction that quietly lost terms, because every group's vector
        # is normalised and so carries no trace of how many variables went into it.
        import expected_terms
        model = json.loads(MODEL.read_text(encoding="utf-8"))
        dirs = json.loads(DIRECTIONS.read_text(encoding="utf-8"))["groups"]
        bad = expected_terms.compare(model, dirs, model.get("expected_terms"))
        if bad:
            print("stale: the measured directions disagree with what the model realises")
            for b in bad:
                print("   ", b)
            return 1
        current = OUT.read_text(encoding="utf-8") if OUT.exists() else ""
        if current != text:
            print("stale: models/corners.json differs from the generator output")
            return 1
        # The table in docs/corners.md is generated too; a stale one is a published
        # wrong number (it kept the summed-variable distances after they changed).
        if md_current_block() != md_block(data):
            print("stale: docs/corners.md distance table differs; run with --write-md")
            return 1
        print("ok: models/corners.json and the docs/corners.md table are current")
        return 0

    OUT.write_text(text, encoding="utf-8", newline="\n")
    print("wrote models/corners.json")
    print()
    print(markdown(data))
    conflicts = {c: p["shared_variable_conflicts"] for c, p in data["presets"].items()
                 if p["shared_variable_conflicts"]}
    print()
    print("presets with shared-variable conflicts:", sorted(conflicts) or "none")

    if args.write_md:
        cur = md_current_block()
        if cur is None:
            print("docs/corners.md is missing its distance markers; not written")
        else:
            body = MD.read_text(encoding="utf-8")
            MD.write_text(body.replace(cur, md_block(data)), encoding="utf-8", newline="\n")
            print("wrote docs/corners.md distance table")
    return 0


if __name__ == "__main__":
    sys.exit(main())
