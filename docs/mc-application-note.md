# Running Monte Carlo and corners on the AutoHV PDK

How to get a statistical answer about a circuit: which tool to run, what it varies, how device
geometry changes the spread, and how far to trust the number. The model itself — what varies,
by how much, and why — is in `docs/stat-model.md`; the corner presets are in `docs/corners.md`.

**ngspice has no Monte Carlo directive.** Every statistical run goes through one of two Python
tools, which drive ngspice in a single invocation and write JSON:

| question | tool | runs |
|---|---|---|
| how much does my output spread, and why? | `tools/mc_driver.py --mode sensitivity` | 1 + 2 per term |
| what is the distribution, the mean shift, the yield? | `tools/mc_driver.py --mode mismatch\|process\|both` | N (default 200) |
| what does my output do at the sign-off corners? | `tools/corner_sweep.py --preset 0-18` | 19 |
| which corner is worst for *this* circuit? | `tools/corner_sweep.py --exhaustive` | 3^k |

Both tools need ngspice: set `NGSPICE_BIN` to `ngspice_con.exe` (or have `ngspice` on `PATH`).

## 1. Preparing a deck

A deck for either tool is an ordinary ngspice netlist with three rules:

- **Include the PDK by `.include`**, not `.lib`: `.include "path/to/autohv_bicmos180_case.lib"`.
  Quote the path if it contains spaces.
- **Say what to measure.** For `op`, one line per output: `*@probe iout abs(i(Vout))` (any
  ngspice vector expression). For `tran` and `ac`, keep the analysis card and write `.meas`
  cards; the driver turns them into control-mode `meas` commands. `--probe NAME=EXPR` on the
  command line also works.
- **Leave the randomness to the tool.** The deck must not set `MM_ON`, `PROC_ON` (retired,
  D-2026-12-21-2), any `ZP_*`
  or `mz_*` parameter, an instance's mismatch knobs (`Z_VT`, `Z_BETA`, …) in a mismatch run, or
  call `agauss`/`gauss`/`unif`. The tools refuse such a deck with a message saying why: an
  unseeded draw inside ngspice would make the run irreproducible, or would add to the tool's own
  draw. Do not set `case` or `c_<GROUP>` either if you pass `--at-case`/`--at-groups` (§4).

Your own subcircuits are fine, nested to any depth: every instantiation path is cloned, so each
copy of a subcircuit gets its own mismatch draw.

```
python tools/mc_driver.py --deck examples/03_monte_carlo.cir --mode both --out mc.json
```

## 2. The four modes

| mode | varies | one draw per |
|---|---|---|
| `mismatch` | every mismatch knob of every PDK instance (MOS `Z_VT Z_BETA Z_W Z_L`; VDMOS `Z_VT`; `Z_R`, `Z_C`; BJT `Z_VBE Z_BF`; diode `Z_IS`) | instance and knob |
| `process` | `ZP_<VAR>` for every process variable some instantiated device reads | die — shared by every device that reads it |
| `both` | the two above, independently | — |
| `sensitivity` | one column at a time to z = +1 and z = −1 (`--sens-of mismatch\|process\|both`) | — |

A mismatch knob is a unit normal; the wrapper turns it into that instance's own 1σ Pelgrom
shift for its W, L, M, NF, NS, so no coefficient appears in your deck. A process column moves
one variable — `TOX_50`, `DL_POLY`, `RSH_RPOLY_HI` — for every device that reads it, which is
what makes devices on the same oxide or the same poly CD correlate. A current mirror therefore
sees almost no process spread (B9: process σ/µ is 0.08× mismatch σ/µ on an NMOS5V0 mirror) and
a single device sees a lot.

**Sensitivity mode** reports, per output, the nominal, each column's contribution
`(f(+1) − f(−1))/2`, its curvature `(f(+1) + f(−1) − 2f(0))/2`, the RSS σ, and the RSS grouped
by term (`by_term`: how much of the spread is Vth, β, W, L) and by instance (`by_instance`:
which device to resize). It costs 1 + 2k runs and has no sampling noise. Start here.

**Sampled modes** write every sample's value and its full z-row, so any sample can be re-run by
hand, plus mean, σ, σ/µ, min and max. `--spec NAME:LO:HI` adds a yield fraction.

## 3. Reproducibility and sampling

Draws come from numpy's PCG64 seeded with `--seed` (default 0); nothing random happens inside
ngspice. The output has no timestamp, so the same command gives a byte-identical file.

`--scheme` picks how the unit normals are laid out (D-2026-12-22-9):

- **`sobol`** (default) — scrambled Sobol. Balances all columns jointly; σ of a 12-term output
  varied 1.1 % seed to seed at N = 200. Best at N a power of two, unbiased at any N.
- `lhs` — Latin hypercube. Fixes each column's marginal but leaves chance correlations between
  columns (|0.24| at N = 200); the same σ varied 6.9 % seed to seed.
- `iid` — plain independent draws, for when you want textbook sampling statistics.

Always quote seed, scheme and N with a sampled number.

## 4. Corners, and Monte Carlo at a corner

A corner is deterministic: `case` selects a preset (0 = typical, 1–16; table in
`docs/corners.md`), and `case = -1` with `c_<GROUP>=0|1|2` sets each device group to
typical/fast/slow on its own. A preset puts every variable it moves at its own ±3σ, so a single
device's Idsat sits 5–7σ from the process mean at FF/SS (B9), not 3σ: sign-off corners are
deliberately pessimistic, and cases 13–16 more so.

- `corner_sweep.py --preset 0-18` runs the presets (17/18: junction breakdown lo/hi); `--groups NMOS5V0=slow,RPOLY_HI=hi` runs one
  per-group combination (repeat the flag for more); `--exhaustive` finds the k groups your deck
  uses and runs all 3^k combinations (refused above `--max-runs`, default 6561). Each measure's
  minimum and maximum are reported with the run that produced them.
- When two selected groups pull a shared variable opposite ways (FS moves n-type fast and
  p-type slow, and both read `DL_POLY`), the variable sits at typical and the run reports it under
  `shared_variable_conflicts`.
- `mc_driver.py --at-case 1` (or `--at-groups G=fast,...`) centres a Monte Carlo on a corner:
  mismatch at the FF operating point, say. The mismatch-MC mean lands on the FF operating point
  (B9: +0.015 %).

Deterministic **mismatch** corners — setting `Z_VT=+3` on one device and `−3` on its partner —
are covered in `docs/MISMATCH_CORNERS.md`.

## 5. Geometry: what M, NF and NS do to the spread

The wrappers take the drawn geometry and do the physics; these are the rules they implement, each
checked by an acceptance script (`docs/acceptance-results.md`).

**MOS (`W`, `L`, `M`, `NF`).** `W` is the total width; `NF` fingers share it.

- Mismatch σ goes as `1/√(W·L·M)`. `M = 4` halves σ(Vth) and σ(Id) exactly (B2).
- `NF` does not change mismatch σ (same gate area; B3) and an `NF = 4` device equals four
  explicit `W/4` devices exactly.
- `NF` does change the nominal: each finger is narrower, so narrow-width effects lower the
  current — NMOS5V0 at W = 8 µm, L = 1 µm loses 7.0 % at `NF = 8` and |Vth| rises 12.6 mV (B3).
  Junction capacitance falls (shared diffusions), and the series gate resistance falls as `1/NF²`.
- The process **active-area CD** (`DW_ACT_*`) biases each finger's width, so its effect on Id
  grows with NF: 4.0× at `NF = 4` (B4). The **poly CD** (`DL_POLY`) biases the length of every
  gate equally and does not depend on NF.

**VDMOS (`W`, `M`).** Mismatch σ(Vth) goes as `1/√((W/10 µm)·M)` — a width norm, not a Pelgrom
area; channel and drift length are fixed. No fingers.

**Resistors (`L`, `W`, `NS`, `M`).** `NS` segments in series, each with two contact heads.

- Nominal: `R = [RSH·L/W_eff + NS·2·R_HEAD]/M` — the sheet part does not depend on NS, the head
  part grows by 2 × 7.5 Ω per extra segment (B5).
- Mismatch σ²: sheet and width terms are area-law and NS-independent; the end and head terms grow
  with NS. `M = 4` halves σ.
- Poly resistors share `DL_POLY` with the MOS gates, on their *width*: a short-gate (fast) die
  also has wider (lower-R) poly resistors. Diffusion and well resistors have no edge variable.

**Capacitors (`L`, `W`, `M`).** `C = cj·A + cjsw·P`, so C per area depends on size.

- `M` copies are `M` real capacitors, each with its own perimeter: `M = 4` gives exactly 4C,
  halves σ, and a perimeter-density shift (`CPER`) moves four small caps 1.6–1.9× as much as
  one cap of the same total area (B6).

**BJTs and diodes (`AREA`, `M`).** `AREA` is in units of 100 µm² (`AREA = 0.04` is 4 µm²).
Mismatch is an Is (Vbe) term and, on BJTs, an independent β term; both go as
`1/√(AREA·100·M)` (B7).

## 6. Sensitivity σ versus sampled σ

The RSS from sensitivity mode is the linear prediction; the sampled σ includes everything else.
They agree when the output is close to linear in the variations over ±1σ — B8 measured
MC/RSS = 0.99–1.01 on a mirror, a comparator's offset and an RC pole.

They diverge when the output is exponential or saturating. B8's example: an NMOS1V8 mirror at
1 nA in subthreshold, where Id ∝ exp(−ΔVth/(nV_T)) — MC σ is 1.24× the RSS and the mean moves
25 % above nominal, because a lognormal output's mean is not its nominal. Check the `curvature`
column: when it is a sizeable fraction of `sigma`, sample.

## 7. Tails and yield

A sampled σ from N runs carries a relative uncertainty of about `1/√(2N)` for iid draws (5 % at
N = 200; Sobol does better on smooth outputs). A yield from N runs is a binomial estimate: N = 200
cannot resolve anything rarer than about 1 in 100, and zero failures out of 200 bounds the failure
rate below 1.5 % (95 %), not at 3σ. For a tail requirement either:

- state it as a margin in σ — `(limit − mean)/σ ≥ k` from sensitivity mode or a modest MC —
  provided the curvature check (§6) says the output is near-linear; or
- run enough samples to see the tail, and report the confidence interval with the yield.

Failed samples (a non-converging analysis, a `.meas` that never triggers) are recorded with their
reason and left out of the statistics, never averaged in. If more than `--max-fail` (default 1 %)
fail, the driver writes its output and exits 2 — a measure that fails on part of the
distribution is a result about the circuit, not noise to drop.

## 8. Traps that used to exist, and why they are gone

Each of these produced plausible-looking wrong numbers in earlier versions of the PDK.

| trap | what it did | now |
|---|---|---|
| native `PROC_ON=1` | ngspice re-evaluated a top-level `agauss` at every reference, so two identical devices on one die got different process draws (0.52 %) | retired; process MC goes through the driver, one draw per die (D-2026-12-21-2) |
| `M` ignored in mismatch | the MOS area norm omitted M, so `M = 4` did not reduce σ | `AUM2 = W·L·M` (B2) |
| AGAUSS third argument | `AGAUSS(0, X, 3)` scales σ to X/3; it does not clip at 3σ | every coefficient is written as a 1σ value with scale 1 |
| shared variables summed | a preset added each agreeing group's pull, putting `DL_POLY` at −24σ in FF | shared variables are **set** (±3 or typical) |
| width bias on the total | an NF-finger device got 1/NF of the active-CD bias | bias per finger (B4) |
| capacitor M as one big cap | M copies got the perimeter of ~√M copies | `M` copies via the element multiplier (B6) |
| fixed `.option seed` in a loop | an in-deck `reset` loop under one `.option seed` drew the same values every iteration, so σ read as zero | the driver seeds once and draws outside ngspice, and refuses a deck that calls a random function; liveness gate L4 keeps a check that would have caught the frozen loop |
| native mismatch as the MC | `MM_ON=1` draws happen inside ngspice, where the per-sample values are not recorded | the driver draws mismatch through the deterministic knobs and records every z-row. `MM_ON=1` still works for a quick look — one ngspice invocation per sample, each with its own `.option seed=k`, reproduces exactly (liveness L1) — but the driver is the supported path |
