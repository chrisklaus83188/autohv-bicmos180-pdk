# v3.0-stats: close-out results

**Brief:** [`HANDOFF_v3_stats_brief.md`](HANDOFF_v3_stats_brief.md) §12 close-out.
**Branch:** `mc-realism`. **Tag:** `v3.0-stats`. **Simulator:** ngspice-45.
**Decisions:** [`docs/DECISIONS.md`](../DECISIONS.md) (from 2026-12-21).
**Changelog:** [`docs/CHANGELOG.md`](../CHANGELOG.md).
**Earlier arc:** [`HANDOFF_v3_program_report.md`](HANDOFF_v3_program_report.md) (through Stop A′).

> **Commit hashes.** The program report's arc table quotes pre-rebase hashes (`e8fa62a`,
> `1e3998a`, `2dd54a1`, `8b0144d`, `4f1e8df`), which are not in this branch's history. The
> live equivalents are `db2e2eb`, `998dd0e`, `4ba363e`, `49786f3`, `349f3b4`. This document
> uses live hashes only.

## 1. Where this started

A Monte Carlo check on the simplest analog cell, an NMOS5V0 4.7/1 µm mirror at 10 µA
(σ/µ = 4.33 %), turned up three problems:
- two seeding traps;
- `M` did not reduce mismatch;
- the corners were uniform multipliers, not fab-style corners.

The brief asked for:
- a fab-style statistical layer: a correlated global model as the source of truth;
- corners generated from that model;
- Pelgrom mismatch per drawn shape;
- an external MC driver with fixed seeds;
- every published number regenerated.

Two scope additions came from Chris during the program:
- **200 V DMOS convergence** (D-2026-12-26-1 … -4). The level shifter, which he had run in
  Cadence, would not simulate.
- **Junction avalanche breakdown** for the BSIM3 MOS devices (D-2026-12-26-5, -6,
  D-2026-12-27-1).

## 2. Acceptance B1–B12

From `python pdk_validation/acceptance/run_all.py --out docs/acceptance-results.md`. The
full table, with every row and its bound, is in
[`docs/acceptance-results.md`](../acceptance-results.md).

| item | what it checks | gated | FAIL | reported |
|---|---|---|---|---|
| B1 | generator closed form through ngspice; every `Z_<VAR>` resolves; negative control | 3 | 0 | 0 |
| B2 | `M=4` halves σ(delvto) and mirror σ/µ (4 device classes) | 12 | 0 | 0 |
| B3 | `NF=k` ≡ k explicit devices; σ invariant; gate R ∝ 1/NF² | 10 | 0 | 8 |
| B4 | per-finger edge bias | 6 | 0 | 0 |
| B5 | resistors: M, NS sweep, contact heads, reference-geometry σ | 35 | 0 | 3 |
| B6 | capacitors: M copies, perimeter term | 21 | 0 | 0 |
| B7 | BJT ΔVbe and diode ΔIs scale 1/√area | 20 | 0 | 0 |
| B8 | driver byte-identical; op/tran/ac; RSS vs MC; failed sample reported | 9 | 0 | 4 |
| B9 | process MC vs mismatch; FF/SS distances; variance identity | 10 | 0 | 11 |
| B10 | corner regression; `--exhaustive`; conflict message | 5 | 0 | 0 |
| B11 | liveness gates; C5b negative control | 2 | 0 | 8 |
| B12 | published numbers current (fingerprint, hashes, fences); negative control | 7 | 0 | 3 |
| **total** | | **140** | **0** | **37** |

Run on the close-out tree, 2026-12-27; about 5 min of wall time. B9 reports single-device Idsat
at FF 5.9–7.2σ and SS 5.3–5.9σ from the MC mean (NMOS1V8, PMOS1V8, NMOS5V0, NMOS12V,
NDMOS20V). The FF/SS mean distance matches the linear prediction within 4 %. B8 `op` with
200 samples took 3.30 s; this is reported, see §5.

**How to read it.**
- *Gated* rows have a bound and a PASS/FAIL verdict.
- *Reported* rows carry a measured value the brief asks to see, with no bound to hold it
  to. Example: B9's FF/SS distance in units of the MC σ.

**B12** is new at close-out (D-2026-12-27-2). It is the item that says whether the numbers
in this repo are current; see §7.

## 3. Pre-registered movers (brief §11), measured

| quantity | before | expected | measured | verdict / cause |
|---|---|---|---|---|
| NMOS5V0 mirror σ/µ, M=1 (origin case: 4.7/1 µm, 10 µA, N 200, Sobol seed 0) | 4.33 % | 4.3–5.0 % | **2.48 %** (mismatch); 2.59 % (process + mismatch) | **outside, reported, not tuned**. A_VT 11.0 (v2.2) → 6.89 (G1) → **5.96 mV·µm**, derived from RDF at f_RDF = 0.30 (ruling Z1, `db2e2eb`); A_BETA 1.5 %·µm added |
| σ(delvto) at M=4 | 4.96 mV | ≈ 2.5 mV | NMOS5V0 2.978 → **1.489 mV**, ratio 0.500 | as expected in ratio (B2); absolute lower by the same A_VT change |
| corner regression | green | all values move | goldens regenerated from the stat model; 76/76 green | as expected |
| process σ(VTH) | hand-set 8.3 mV (NMOS1V8) | grounded, likely 20–30 mV | NMOS1V8 **10.3**, NMOS5V0 16.5, NMOS12V 43.0 mV | below expectation. The old values were LSL/USL spec limits, not σ; three derived terms now (`4ba363e`) |
| passive MC at reference geometry | – | unchanged | reproduces the lumped σ exactly (B5) | as expected |
| passive MC away from reference | – | moves; tabulated | B5 reported rows | as expected |
| capacitor nominals | – | move where perimeter term added | +2.656e-14 F fringe in the passive goldens | as expected |
| FF preset Mahalanobis | – | ≈ 3 | **24.19** | **deviation**, §5 |
| slow-everything Mahalanobis | – | ≫ 3, reported | **30.45** | as expected |

## 4. Mahalanobis distances (from `models/corners.json`, `docs/corners.md`)

| case | preset | variables | Mahalanobis |
|---|---|---|---|
| 0 | typical | 0 | 0.00 |
| 1 / 2 | FF / SS, all MOS | 65 | 24.19 |
| 3 / 4 | FS / SF | 58 | 22.85 |
| 5 / 6 | LV fast HV slow / LV slow HV fast | 64 | 24.00 |
| 7 / 8 | all resistors lo / hi | 11 | 9.95 |
| 9 / 10 | all capacitors lo / hi | 6 | 7.35 |
| 11 / 12 | BJT and diodes lo / hi | 22 | 14.07 |
| 13 / 14 | slow / fast everything | 103 | 30.45 |
| 15 / 16 | SS + R lo / FF + R hi | 75 | 25.98 |
| 17 / 18 | MOS junction breakdown lo / hi | 8 | 8.49 |

Each distance is 3·√k for k contributing variables.
- **Per group:** a single group's corner sits at 3·√k for its own k variables
  (`per_group.mahalanobis_corner`).
- **Presets:** a preset moves many groups at once, each at ±3σ on its own variables, so its
  joint distance is large by construction.
- **Along a metric:** B9 reports what a designer sees. Single-device Idsat at FF/SS lies 5–7σ
  from the MC mean.

## 5. Rulings deviated from, and why

| brief says | done instead | why | record |
|---|---|---|---|
| native `PROC_ON` process MC kept alongside the driver | retired; process MC runs only through `tools/mc_driver.py` | ngspice-45 re-evaluates a top-level `AGAUSS` at every point of use, so shared process variables (`TOX_*`, `DL_POLY`, …) were drawn per instance: two identical NMOS5V0 showed a 0.52 % current spread from "process" alone | D-2026-12-21-2 (Chris) |
| A14: FF/SS within the 3–4.3σ band | band retired; scrambled Sobol is the default MC scheme (not LHS) | A14 assumed one lever per device; the cards carry 4–6, so a per-variable ±3σ preset sits between 3 and 3√k MC-σ along a metric. B9 now gates the FF/SS mean distance against the linear prediction instead (±15 %). Sobol over LHS: LHS leaves chance column correlation, and σ of a multi-term output wandered 6.9 % seed to seed against 1.1 % | D-2026-12-21-3, D-2026-12-22-9 (Chris) |
| FF preset Mahalanobis ≈ 3 | 24.19 (= 3·√65) | same construction: each variable at ±3σ. A ≈3 FF would need a single-direction corner (a different, metric-specific product) | §4; D-2026-12-22-9 |
| B8: `op` 200 samples < 2 s | 3.30 s measured | reported, not gated: the machine was at 100 % load from unrelated jobs during every run; re-time on a quiet machine | §8 |
| scope (brief §0) | added 200 V DMOS convergence and MOS junction breakdown | Chris's requests during the program; physics and sources below | D-2026-12-26-1 … D-2026-12-27-1 |

## 6. Every model change, with physics and source

Each row points to the record that holds the physics, the source, and the before/after
values. Commits are on `mc-realism`.

| commit | change | physics / source | record |
|---|---|---|---|
| `56f7d8e`, `77c5572` | `models/stat_model.json` authored: correlated global variables, sharing, 1σ, source; local mismatch per device | Stop A deliverable; rulings G1–G4 | program report §1–2 |
| `679a6aa` | S1 masters, S2 switch, Lmin bench | — | program report |
| `db2e2eb` | A_VT ladder from random dopant fluctuation (RDF) | A_VT = c_RDF·√(tox·k1), with c_RDF computed and f_RDF = 0.30 from the literature (Z1) | program report §2.2; `stat_model.json` `_A_VT_derivation` |
| `998dd0e` | VDMOS gate oxide 13 → 11 nm | AutoHV's own oxide (Z2/AA1–AA3) | program report §2.3 |
| `4ba363e` | σ(VTH) as three derived terms (Q_f, channel charge, shared TOX) | the earlier values were spec limits, not σ | program report §2.4 |
| `49786f3`, `349f3b4` | U0 declared; per-class Idsat bands retired; 40 directions re-measured | U2 | program report |
| `52a1402`, `eb7bc29`, `1a123c6` | oxide coupling net of the BSIM3 residual; KPRD sharing; σ(KP) = 0 | rulings 1.2, AC1, AC2 | CHANGELOG 2026-09 |
| `aeaa175`, `1bd48d0`, `a96bdc5` | models generated from a pristine template; per-variable 3σ corners; emission coefficient in the IS scale | Q1–Q4, Finding A | CHANGELOG 2026-09-20 |
| `af396a8`, `227350a` | naming pass; voltage class in every device name | — | CHANGELOG 2026-09-20 |
| `e8f4e7c` … `e891179` | Phase 3a–3i wrappers: M reduces mismatch (AUM2); NF and gate R; per-finger edge bias; NS-segmented resistors with contact heads; capacitor σ split; cjsw from the dielectric; CPER; BJT/diode three-term mismatch; undeclared-parameter guard | Pelgrom per drawn shape (brief §3–5) | CHANGELOG 2026-09-27 … 2026-10-16 |
| `559507a` | corners: shared variables are set, never summed | D-2026-12-21-3 | DECISIONS |
| `75d7af3` | external MC driver and corner sweep; native process MC retired | D-2026-12-21-2 | DECISIONS |
| `2b02cf5` | oxide couplings emitted and calibrated; directions through the shipped model | D-2026-12-22-1 … -4 | DECISIONS |
| `4db0d40` | per-finger width bias; capacitor M as element `m` | D-2026-12-22-5, -6 | DECISIONS |
| `0063652` | Zener BV tempco restored; VDMOS `Rcond` 1e6 → 1e9 Ω | D-2026-12-22-10, -14 | DECISIONS |
| `ba90665` | resistor contact heads lead the chain | D-2026-12-23-5 | DECISIONS |
| `837ef85` | 200 V DMOS: the 1e-6 Ω `Rdrift` floor was the convergence failure; `Rcond` 1e12 Ω | D-2026-12-26-1 | DECISIONS |
| `b90a4cc` | MIM/MOM voltage coefficient written as a charge; VDMOS off-state `rds` re-grounded (3 pA/µm, n_i(T)) | D-2026-12-26-3, -4 | DECISIONS |
| `c89a036` | BSIM3 MOS drain/source junction avalanche breakdown from each card's doping | D-2026-12-26-5 | DECISIONS |
| `bb11fb2` | breakdown tempco, lognormal statistics, corners 17/18; gate-edge lowering studied, not adopted | D-2026-12-26-6 | DECISIONS |
| `85c4b6f` | breakdown voltage from the exact cylindrical-edge Okuto–Crowell integral (not Sze–Gibbons) | D-2026-12-27-1 | DECISIONS |

## 7. B12 and how to tell whether the numbers are current

- `tools/regenerate_all.py` reruns every published number in dependency order, then records
  `pdk_validation/acceptance/b12_manifest.json`:
  - a fingerprint of the model library;
  - a hash of every output;
  - every step's exit code.
- `pdk_validation/acceptance/b12_published.py` fails if:
  - the library has changed since that run;
  - an output was edited or partly rerun;
  - the report fences are stale.
- B12 runs in CI on every push (`.github/workflows/regression.yml`, deterministic subset).
- **So: change a model and push, and CI goes red until the numbers are regenerated.**

The regeneration's movers against the previous outputs were all attributed by bisecting the
library on the affected deck (D-2026-12-27-2). The two that matter:
- **Mirror DC.** One wide-swing cascode at SS −55 °C had been sitting in a zero-current DC
  state. It now mirrors correctly. The breakdown B-sources (`c89a036`) removed that degenerate
  solution.
- **1.8 V comparators.** The PMOS-input testbenches drive their bias pin from an ideal 5 µA
  source. At several PVT points the source pushes the pin outside the rails, so the numbers
  there are testbench artifacts, before and after this change. §8 lists them.

## 8. Open items for Chris (findings; no circuit or testbench was changed)

1. **200 V level shifter at 150 °C no longer resets** with the exact BV.
   - Measurements:
     - With no clamp, the latch PMOS gate drive is BOOT − BV(PMOS5V0).
     - A PMOS5V0 BV of 13.5–14.0 V resets; 14.5 V and above does not.
     - The case-17 low-BV corner sits at 14.87 V.
   - Not modelled: the PDK has no gate-oxide overstress check, and the latch PMOS gates see
     15–16 V.
   - Decision needed: backlog, or hold the release.
   - Record: D-2026-12-26-6, D-2026-12-27-1, `circuits/hv_charge_pump/hv_up_lvlsh/REPORT.md`.
2. **Comparator bias-pin compliance.**
   - The 1.8 V PMOS-input variants leave the rails at:
     - pin_gp: 6 of 45 PVT points, including SS −40 °C at the nominal 1.80 V;
     - pin_fast: 16 of 45.
   - The 5 V family does so only at the 3.2 V UVLO supply. The 3.3 V family never does.
   - The 1.8 V README's ICMR table predates v3 and carries a dated note.
   - Record: D-2026-12-27-2.
3. **VDMOS `cgdmin_per_cell` anchor.**
   - Four scorecard hard-fails: 8.6–9.4 fF against a 1–8.6 fF band.
   - The anchor assumes 13 nm oxide; the PDK uses 11 nm (×1.182).
   - Rebasing the anchor is a call on the literature anchors.
4. **Timing rows.** B8's `op` time and any wall-clock figure were taken on a machine loaded to
   100 % by unrelated jobs. Re-time them on a quiet machine.
5. **Merge to `main`.** Not done; not requested.

## 9. Baseline

`pdk_validation/baselines/v3_0/` is frozen from the close-out commit by
`tools/freeze_baseline.py`. `v2_2/` stays frozen as the program's "before".

## 10. Remote verification

Tag `v3.0-stats` (annotated) is on the baseline commit `6b5fb17`. The close-out commits:
- `5f7ff19`: regeneration, B12, results;
- `6b5fb17`: baseline `v3_0`;
- this record.

Verified against GitHub on 2026-12-27:

```
$ git ls-remote --tags origin v3.0-stats
43ad6d614409949c490b67e2ff41f3698f1bd210	refs/tags/v3.0-stats
$ git ls-remote origin "refs/tags/v3.0-stats^{}" refs/heads/mc-realism
6b5fb17b3703c115881ac891f2dd949a0e00a597	refs/heads/mc-realism
6b5fb17b3703c115881ac891f2dd949a0e00a597	refs/tags/v3.0-stats^{}
```

`43ad6d6` is the tag object, and it peels to `6b5fb17`. The CI result for these pushes
(`regression.yml`, now including B12) could not be read from the close-out machine, because
`gh` is not authenticated there. Check it on the repository's Actions page.
