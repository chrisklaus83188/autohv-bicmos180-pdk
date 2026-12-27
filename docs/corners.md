# Corners

Generated from `models/corners.json` by `tools/build_corners.py`. Do not edit the table by hand.

## What a preset is

Presets set each participating variable to ±3σ, as foundry corner libraries do. The joint distance
is reported so the pessimism is visible; it is not a target. A single-group corner sits at `3·√k`
for *k* contributing variables — see `per_group.mahalanobis_corner` in `models/corners.json`.
`case 1–4` are multi-group worst cases; `case 13–16` are multi-module worst cases.
**Cases 13–16 are deliberately pessimistic sign-off corners.** Yield questions are answered by MC,
not by corners (`docs/mc-application-note.md`).

`case 17/18` move only the BSIM3 drain/source junction breakdown (groups `<DEV>_BV`, lo/hi at
±3σ, D-2026-12-26-6). Breakdown has no lever on drive current, so no speed corner moves it; a
circuit that runs a junction near breakdown checks these two. `--exhaustive` enumerates the
instantiated devices' speed groups only; reach the `_BV` groups with `--groups NMOS5V0_BV=lo`.

## Three ways to run corners

| way | how | runs | use it for |
|---|---|---|---|
| **preset** | `.param case=N` in the deck (0 = typical, 1–18 below), or `tools/corner_sweep.py --preset 0-18` | 1 per preset | the standard sign-off list |
| **per group** | `.param case=-1` and `c_<GROUP>=0\|1\|2` (typical / fast or hi / slow or lo) for each group, or `corner_sweep.py --groups NMOS5V0=slow,RPOLY_HI=hi` | 1 per combination | a specific combination, e.g. fast NMOS with high-R poly |
| **exhaustive** | `corner_sweep.py --exhaustive` finds the k groups the deck instantiates and runs all 3^k combinations | 3^k (refused above `--max-runs`, default 6561) | finding the worst corner for *this* circuit |

A group not named in full-control mode is typical. `corner_sweep.py` reports, for every measure,
the minimum and maximum and the run that produced each, and lists shared-variable conflicts
(below) per run. On a comparator, the exhaustive sweep's worst offset equalled the worst preset's
(acceptance B10) — the presets are a good list, but the exhaustive sweep is how to know that for a
given circuit. Monte Carlo centred on a corner: `mc_driver.py --at-case N` or `--at-groups`.

The deck must set `case`/`c_<GROUP>` itself *or* hand them to a tool, never both. A non-zero
`c_<GROUP>` is ignored unless `case = -1`; preflight fails any tracked deck that sets one with
`case ≠ -1`.

### Two 3σ points, and why the corner is the pessimistic one

There are two defensible ways to turn a statistical model into a corner, and they are different
points in the same space. Both are stored per group, and they must never be mixed:

| | construction | distance | stored as | used for |
|---|---|---|---|---|
| **joint 3σ** | `z = 3·g/|g|` — the point on the group's 3σ ellipsoid that maximises the metric | exactly 3 | `z_direction` | MC, sensitivity, yield reasoning |
| **per-variable 3σ** | `z_i = 3·sign(g_i)` — every contributing variable at its own 3σ at once | `3·√k` | `z_corner` | **sign-off corners: what the presets use** |

The joint-3σ point is the statistically honest 3σ of the distribution: it is the worst case that
actually has 3σ probability. A sign-off corner is deliberately *not* that point. Every production
corner library sets each variable to its own ±3σ simultaneously, which is more pessimistic by
roughly `√k`, and that margin is the point of a sign-off corner rather than an error in it.

A consequence worth stating plainly: because the corner is more pessimistic than the joint 3σ, a
device's corner spread is wider than its measured 3σ swing. NMOS1V8's measured 3σ swing is 10.5 %;
its FF/SS corner spread is +25.0 / −20.5 % (`docs/case-table.md`), and both numbers are correct — they answer different questions.

**Measured against the process Monte Carlo** (acceptance B9, N = 200, seed 0, Sobol; single-device
Idsat at the classic bench). To first order a preset sits `3·Σ|gᵢ|/√Σgᵢ²` MC-σ from the process
mean; curvature puts FF farther out than SS, and their mean follows the prediction:

| device | FF | SS | mean | prediction (levers) |
|---|---|---|---|---|
| NMOS1V8 | 7.06σ | 5.82σ | 6.44 | 6.48 (6) |
| PMOS1V8 | 6.95σ | 5.45σ | 6.20 | 6.13 (6) |
| NMOS5V0 | 6.04σ | 5.35σ | 5.70 | 5.80 (6) |
| NMOS12V | 5.83σ | 5.20σ | 5.51 | 5.61 (6) |
| NDMOS20V | 6.21σ | 5.32σ | 5.76 | 5.72 (4) |

B9 gates the mean against the prediction (±15 %); the distances themselves are reported, not
targeted (D-2026-12-22-9).

### Shared variables are set, never summed

Several groups read the same global variable: every BSIM3 MOS group and both poly resistors read
`DL_POLY` (one poly CD), the n- and p-type of a voltage class read one `TOX_<class>`, and so on.
When a preset selects several of them, the variable is **set**, not accumulated:

- every selected group pulls it the same way → it sits at **±3** (one die has one poly CD, so
  eight MOS groups agreeing that it is short still describe one 3σ-short poly CD);
- the selected groups pull it both ways → it sits at **typical (0)** and the preset lists it under
  `shared_variable_conflicts`. That is the only value that does not favour one side, and it is
  why `case 3`/`4` (FS/SF) carry fewer moved variables than FF/SS. One case worth knowing: the
5 V MOS and all thirteen VDMOS share `TOX_50`, so `case 5`/`6` (LV vs HV) and FS/SF hold it at
typical, and a VDMOS moves less in FS/SF than in FF/SS.

The same rule applies in full-control mode (`case = -1`): the generated expression counts the
selected groups pulling each way, so selecting `c_NMOS1V8=1 c_NMOS3V3=1` gives the same `DL_POLY`
as either alone.

This replaces an earlier rule that **summed** agreeing pulls and reported the result "not
rescaled". It put `DL_POLY` at −24σ in FF, turning a drawn 0.18 µm NMOS1V8 into a 0.100 µm device
with 2.12× the typical current; set, FF was 0.170 µm and +19 % (+25 % since the oxide
threshold coupling was emitted, D-2026-12-22-1/-2). A variable counted eight times is
not a pessimistic corner, and the governing brief (§3.4) already said "set" (decision 2026-12-21,
see `docs/DECISIONS.md`).

**The joint Mahalanobis distance of a multi-group preset is still large**, and correctly so: a
preset that moves *k* independent variables to ±3σ sits at `3·√k` (FF: 65 variables, 24.2). It
measures how unlikely the *simultaneous* worst case is, which is the point of reporting it.

## Distances

<!-- BEGIN distances -->
| case | preset | groups moved | variables | Mahalanobis |
|---|---|---|---|---|
| 0 | typical, nothing moved | 0 | 0 | **0.00** |
| 1 | FF: all MOS fast | 21 | 65 | **24.19** |
| 2 | SS: all MOS slow | 21 | 65 | **24.19** |
| 3 | FS: n-type fast, p-type slow | 21 | 58 | **22.85** |
| 4 | SF: n-type slow, p-type fast | 21 | 58 | **22.85** |
| 5 | LV fast, HV slow | 21 | 64 | **24.00** |
| 6 | LV slow, HV fast | 21 | 64 | **24.00** |
| 7 | all resistors lo | 5 | 11 | **9.95** |
| 8 | all resistors hi | 5 | 11 | **9.95** |
| 9 | all capacitors lo | 4 | 6 | **7.35** |
| 10 | all capacitors hi | 4 | 6 | **7.35** |
| 11 | BJT and diodes lo | 10 | 22 | **14.07** |
| 12 | BJT and diodes hi | 10 | 22 | **14.07** |
| 13 | slow everything | 40 | 103 | **30.45** |
| 14 | fast everything | 40 | 103 | **30.45** |
| 15 | SS with resistors lo | 26 | 75 | **25.98** |
| 16 | FF with resistors hi | 26 | 75 | **25.98** |
| 17 | MOS junction breakdown lo | 8 | 8 | **8.49** |
| 18 | MOS junction breakdown hi | 8 | 8 | **8.49** |

Presets with shared-variable conflicts: **3, 4, 5, 6** — see above.
<!-- END distances -->

## How a direction is measured

Per group, `g_i = d ln(metric)/d z_i` on the group's own classic bench (Vgs = Vds = class supply,
sizing-guide width). From that one `g` come both vectors: `z_direction = 3·g/|g|` (joint 3σ,
distance exactly 3.00) and `z_corner_i = 3·sign(g_i)` (per-variable, distance `3·√k`).
`models/stat_directions.json` carries the full `g` vectors, the bench, and the variables excluded
for having no lever, each with a reason.

### The term-count invariant

A degraded direction is invisible in `corners.json`: every group's vector is normalised, so it
carries no trace of how many variables went into it, and all 40 distances stayed entirely
plausible while five records had silently lost terms. The quantity that actually moves is the
term count, so that is what `tools/expected_terms.py` asserts, in two parts:

- **Accounting (derived).** Every variable the model realises for a group is either a term in its
  measured direction or a recorded exclusion — never simply absent. Computed from `applies_to`
  alone, so it cannot be satisfied by editing the expectation.
- **Snapshot (measured).** The term count equals a stored, reviewed value. This one cannot be
  derived: `prune_no_lever` legitimately moves a variable from term to exclusion *after*
  measurement, so the split is an outcome, not a property of the model. It is a tripwire against
  silent drift, and moving it is meant to be a deliberate edit.

`build_corners --check` runs both before it compares the file, because `corners.json` can be
perfectly current and still be built from a direction that quietly lost terms.

## History

The `≈ 3` expectation once attached to compound presets belonged to the ρ-decomposition of masters,
which ruling U1 retired in favour of binary sharing. It is void: with independent unit normals the
distance of a *k*-variable worst case is `3·√k` and always was.

Ruling A14's band — single-device FF/SS Idsat "within 3–4.3σ" of the process-MC mean — came from
the same era and assumed one or two levers per device. With the 4–6 levers the cards now carry, a
per-variable preset sits at 5–7σ (table above). Chris retired the band on 2026-12-22 and kept the
per-variable presets (D-2026-12-22-9); the joint-3σ point remains available as `z_direction`.
