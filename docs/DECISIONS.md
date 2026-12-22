# Decisions log (v3.0-stats program)

From 2026-12-21 the program runs in a single working session. Rulings no longer arrive as
relayed handoff documents; engineering calls are made in the session, recorded here with their
basis, and listed in `CHANGELOG.md`. Calls that change scope or what the PDK claims to model are
put to Chris first and marked **(Chris)**.

Each entry: the decision, the evidence, and what it replaces. Newest first.

---

## D-2026-12-21-4 — passive goldens regenerated, every difference attributed

The R(V)/C(V) goldens dated from 2026-07-25 and failed on 8 of 9 devices, so the check had
stopped protecting anything: a new, unintended change would hide behind the known ones.
Regenerated after attributing every difference exactly (run against the pre-change commits in
a separate worktree, which pass 9/9 at zero error):

| device | change | cause |
|---|---|---|
| all 5 resistors | +15.000 Ω, flat over ±5 V | two 7.5 Ω contact heads (Phase 3d, `547ede0`) |
| CMIM_STD, CMIM_HI, CMOM | +2.656e-14 F at 100×100 µm | derived fringe `cjsw = ε₀·dᵢ` × 400 µm perimeter (Phase 3f, `78f6f68`) |
| CFRINGE | +1.656e-14 F | the same +2.656e-14, minus the card's old hand-set `cjsw = 2.5e-11` (1.0e-14 F) |

**Record correction.** The old CFRINGE `cjsw = 2.5e-11` was zeroed in Phase 3e (`a2a20d2`,
CFRINGE −0.55 % at the golden geometry), while that phase's handoff reported capacitor nominals
unchanged, and Phase 3f's handoff said `cjsw` was 0 on every card before it. Today's value is the
derived one either way; only the history was misstated.

## D-2026-12-21-3 — shared variables are set, never summed

**Decision.** In every preset and in full-control mode (`case = -1`), a global variable read by
several selected groups sits at **±3** when all of them pull it the same way, and at **typical
(0)** with a recorded conflict when they disagree. Implemented in `tools/build_corners.py`
(presets) and `tools/gen_models.py` (the generated `case = -1` expression counts the groups
pulling each way). `run_corners.py` now asserts it exactly: each family preset must equal
selecting that device's group alone.

**Evidence.** The generator summed agreeing pulls. FF put `DL_POLY` at −24σ (eight MOS groups ×
−3), `DW_ACT_LV` at +18σ and `TOX_*` at −6σ. A drawn 0.18 µm NMOS1V8 became a 0.100 µm device
with **2.12×** the typical current (SS: 0.260 µm, 0.58×). Set, FF is 0.170 µm and **+19 %**,
SS 0.190 µm and −16 %, consistent with a real process. One die has one poly CD; a variable
counted eight times is not a pessimistic corner.

**Replaces.** The "Phase 0 reply" rule ("the sum carries it … reported, not rescaled"). The
governing brief §3.4 already said shared variables are *set*. Conflict handling stays at
typical rather than the brief's "last-listed wins", which would make a preset's meaning depend
on list order. FF/SS Mahalanobis goes from 40.0 to 24.2 (`3·√65`).

**Also fixed.** Conflicts were detected from the groups' *selection* signs (fast vs slow), not
from the direction each pulls the variable, so two groups both selected "hi" but pulling a
shared variable opposite ways would have partly cancelled with no conflict reported. They are
now detected from the pull.

## D-2026-12-21-2 — native process MC retired; process MC runs only through the driver (Chris)

**Decision (Chris, 2026-12-21):** retire native `PROC_ON=1`. Process MC goes only through
`tools/mc_driver.py`; results made with native mode regenerate in Phase 7.

**Mechanism that replaces it.** Each process variable has a numeric input in the `.inc`,
`.param ZP_<VAR>=0`, and `Z_<VAR> = {corner z + ZP_<VAR>}`. The driver sets `ZP_*` by
`alterparam`; nothing is drawn inside ngspice. A numeric input is required, not a style choice:
`alterparam` reaches only a `.param` whose value is a plain number. On `Z_TOX_50` (a `{…}`
expression) it reports "parameter not found", and a top-level duplicate `.param` does not
override the `.inc`'s definition. Verified: `alterparam ZP_TOX_50=2` + `reset` moves `tox` on
NMOS5V0_INT and PMOS5V0_INT to the same 11.2965 nm = 11·e^(2·0.0133); `ZP_DL_POLY=-1.5` moves
both instances' L by the same −4.995 nm; `case=1` with `ZP_*=0` restores the FF corner exactly.

`PROC_ON` is removed from the `.inc` (no shim). A deck that still sets it now runs typical, so
the driver and `corner_sweep.py` refuse any deck that mentions `PROC_ON`, and preflight checks
the repository for it (Phase 5). The ~930 committed characterization decks that carry the
inert `.param PROC_ON=0` regenerate in Phase 7.

### The original finding (kept as evidence)

**Finding.** ngspice-45 re-evaluates a top-level `.param x={AGAUSS(0,1,1)}` at **every point of
use**: each subckt instance, each `.param` inside a subckt and each `.model` card gets its own
number. Verified on a five-use minimal deck (five different values) and on the PDK:

- **13 variables read inside wrappers** (`DL_POLY`, `DW_ACT_LV/HV`, `RSH_GATE`, `RHEAD_*`,
  `BV_*`) are drawn **per instance**. Two identical NMOS5V0 under `PROC_ON=1 MM_ON=0` get
  different L and W every run: a **0.52 %** pair current spread from process alone, against
  0.83 % for the real mismatch.
- **19 variables read by two or more cards or derived params** (`TOX_*`, `JS_MOS`, `CDEN_*`,
  each DMOS `RDSW`) lose their correlation: NMOS5V0 and PMOS5V0 draw different oxide thickness
  in the same run (10.91 vs 11.27 nm).

Corners (`PROC_ON=0`) and local mismatch (`MM_ON=1`, per-instance by design) are unaffected.
No netlist construct can make ngspice draw once and keep it, so the fix is the Phase 4 driver,
which supplies each `Z_*` as a number through `alterparam`. Results produced with it
(`circuits/delay_pulse_design` MC, `current_mirror_char` procmm, `examples/03_monte_carlo.cir`,
`pdk_validation/baselines/mc_baseline_v2.2.json`, the transmission-gate `proc_on` runs) are
contaminated and regenerate in Phase 7.

The process-axis regression now **fails** on this (an exact zero test) instead of warning.

## D-2026-12-21-1 — regression checks re-expressed for the v3 conventions

Four simulation regressions had gone red or stale without being reported. The handoffs counted
only the static tooling checks as "green":

- **`transients/mismatch_corner.cir`** expected a current ratio computed for the retired 3σ
  convention and `A_VT = 13.5 mV·µm`. It now checks the knob *mechanism* read off the inner
  device (non-zero, exactly antisymmetric, right direction for vth, W, L) and carries no
  coefficient. Negative controls: a dropped knob, an asymmetric knob, a wrong sign and a
  misspelled knob each fail. The magnitude contract against `stat_model.json` belongs to the
  Phase 5 liveness gate. Measured: `Z_VT = 1` moves vth by 1.884717 mV = `5.96/√10`, exactly.
- **`run_mc.py`** hard-coded `AGAUSS` N = 3 and had no β term. Intended σ is now measured per
  term from the deterministic knobs, so neither a sensitivity nor a σ convention is assumed, and
  each drawn vth, W and L is read back and checked on its own. Tolerance is 4 standard errors of
  a sample σ (20 % at N = 200). Controls: a 3× too-small vth draw, a missing β draw and shared
  draws each fail. Measured σ(log I1/I2) 0.79–0.83 % against 0.826 % expected.
- **`run_corners.py`** assumed `case 1` = everything fast. The presets are modular, so each
  probe is now checked under its own family's presets, under presets that must not reach it
  (exactly zero), and against the set-not-sum invariant. 76 checks.
- **CI** ran the MC step as informational (`continue-on-error`), which hid both MC defects. It
  now gates.

**Tooling trap found on the way:** ngspice resolves a `.lib`'s relative `.include` against the
current directory, not the `.lib`'s folder. A negative control run from the repo silently loads
the repo's `.inc`. Every `--lib` option now runs ngspice from the library's folder.
