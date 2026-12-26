# High-Side Gate-Driver Level Shifter — First-Qualification Report
### AutoHV BiCMOS180 PDK · 200 V class (NDMOS200V / PDMOS200V) · `circuits/hv_charge_pump/hv_up_lvlsh/`

<sub>Models: **v3.0-stats** · simulator: **ngspice-45** · V_HV = 200 V rail, V_BOOT = 12 V bootstrap, V_DDL = 5 V logic.</sub>

Minimal first qualification (Step-0 ruling 4): verify function at the 200 V rail and measure levels, switching and bias, without redesigning. Sizings are the `levelshifter_top.spice` defaults (HV whv/whvp = 40 µm, lhv = 8 µm; LV wp = 20 µm / wn = 10 µm). Background for every finding below: D-2026-12-26-2 in `docs/DECISIONS.md`.

## 1. DC operating point at the 200 V rail — FAIL

SW held at 200 V, BOOT 12 V above it. Voltages relative to SW; a working latch sits at 0 V (SW) and +12 V (BOOT).

| State | Q − SW (V) | QB − SW (V) | ON_HS − SW (V) | OFF_HS − SW (V) | I_BOOT | I_VDD |
|---|---|---|---|---|---|---|
| idle | +12.00 | -98.21 | +0.00 | +12.00 | 11.9 nA | 0.61 nA |
| set | -196.24 | +12.00 | +12.00 | +0.00 | 22.5 nA | 0.46 nA |
| reset | +12.00 | -196.24 | +0.00 | +12.00 | 22.5 nA | 0.46 nA |

- **Outputs:** `ON_HS`/`OFF_HS` reach SW and BOOT in set and reset (within 0.5 V), so the output buffers and the second latch resolve correctly.
- **High-side latch low level: -196.2 V below SW.** Nothing in the circuit holds Q/QB at or above SW. The low side is pulled toward the grounded leg by the PDMOS200V drain-source leakage until the off devices' leakages balance; the 5 V PMOS gates on Q/QB then see that full difference. Until D-2026-12-26-1 the VDMOS `Rcond` (1 MΩ in v2) tied Q/QB to SW, which is why the v2 run showed the low side at SW − 0.04 V. A forward clamp from SW to Q and QB (scratch test in D-2026-12-26-2) holds it at SW − 0.44…0.50 V with 12–22 nA standing bootstrap current.
- **Idle** has two latched DC solutions and an unstable balanced one (Q = QB). The deck seeds the reset state with `.nodeset`; without it the solver returns the balanced point. The v2 "idle" row (Q ≈ QB ≈ 210.65 V, 691 µA) was that balanced point, not a state the latch holds.
- **Standing current** is leakage only: 22.5 nA from BOOT in set. The v2 figures (12 µA set, 691 µA idle) were current through the 1 MΩ gate resistors and the balanced point.

## 2. Switching transient — DOES NOT COMPLETE

SW ramps 0 → 200 V in 10 µs, then ON pulses at 20 µs and OFF at 30 µs. The run aborts with "timestep too small" at t = 20.77 µs (reported node `v.x1.xn5.vshift#branch`).

- **Set edge propagates:** `ON_HS` − SW crosses +6 V at 20.043 µs, 43 ns after ON rises. The ramp to 200 V and the set edge both simulate; on v2 the run died at 0.50 µs.
- **Level-shift legs float to tens of volts during the ramp.** Just before the ON edge (19.9 µs) the HV-cascode sources, which are also 5 V NMOS drains, sit at S5 = 31.3 V, S6 = 23.5 V, S9 = 62.0 V, S12 = 62.0 V. With ON = OFF = 0 both legs are off, so the ramp couples charge onto them through the DMOS capacitances and drain leakage, and nothing discharges them. The 5 V NMOS BSIM3 cards model no junction breakdown, so the simulator lets these nodes sit far above any 5 V rating; in silicon those junctions would break down. The run then fails while these floating nodes drift, after the set edge has completed. Model ablations of every 200 V DMOS term do not change the abort time (D-2026-12-26-2).

## 3. Redesign scope

- **Clamp Q and QB to SW** (forward diode or Zener with BV above the bootstrap voltage) so the high-side latch has a defined low level and the 5 V devices stay in rating.
- **Give the level-shift legs (S5/S6/S9/S12) a defined DC path or clamp** so the 5 V NMOS drains cannot float above their rating while both legs are off, particularly during the rail ramp.
- Then re-verify set/reset propagation and high-side slew.

## 4. Files

- `tb_levelshifter_op.cir` — DC operating point (§1). `tb_levelshifter.cir` — transient (§2).
- `run_lvlsh.py` — this harness. `lvlsh_results.json` — machine-readable results + provenance.
- Design: `levelshifter_top.spice`, `levelshifter.spice`, `buffer.spice`, `delay_cell.spice`, `inv.spice` (unchanged).
