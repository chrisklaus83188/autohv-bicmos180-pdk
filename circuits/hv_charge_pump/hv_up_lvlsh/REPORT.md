# High-Side Gate-Driver Level Shifter — PDK Qualification Report
### AutoHV BiCMOS180 PDK · 200 V class (NDMOS200V / PDMOS200V) · `circuits/hv_charge_pump/hv_up_lvlsh/`

<sub>Models: **v3.0-stats** · simulator: **ngspice-45** · V_HV = 200 V rail, V_BOOT = 12 V bootstrap, V_DDL = 5 V logic.</sub>

Purpose: confirm the PDK simulates this circuit as drawn (unchanged design, `levelshifter_top.spice` default sizes) and record what it measures. Verdicts are simulation verdicts; circuit levels are observations for the designer, not graded. Background: D-2026-12-26-2 (circuit observations), D-2026-12-26-3 (MIM-cap transient fix), D-2026-12-26-4 (DMOS off-state leakage) in `docs/DECISIONS.md`.

| Check | Result |
|---|---|
| DC operating point, idle/set/reset (converges, outputs resolve) | **PASS** |
| Switching transient, 0 → 200 V ramp + set + reset, to 40 µs | **PASS** |

## 1. DC operating point at the 200 V rail

SW held at 200 V, BOOT 12 V above it. Voltages relative to SW.

| State | Q − SW (V) | QB − SW (V) | ON_HS − SW (V) | OFF_HS − SW (V) | I_BOOT | I_VDD |
|---|---|---|---|---|---|---|
| idle | +12.00 | -25.13 | +0.00 | +12.00 | 1.20 nA | 0.49 nA |
| set | -64.38 | +12.00 | +12.00 | +0.00 | 0.84 nA | 0.19 nA |
| reset | +12.00 | -64.42 | +0.00 | +12.00 | 0.84 nA | 0.19 nA |

- **Outputs:** `ON_HS`/`OFF_HS` reach SW and BOOT in set and reset (within 0.5 V).
- **Observation — latch low level -64.4 V from SW.** No element in the circuit holds Q/QB at SW, so the low side settles where the off-state leakages on Q/QB balance and moves with the leakage model (D-2026-12-26-4).
- **Idle** has two latched DC solutions and an unstable balanced one (Q = QB); the deck seeds the reset state with `.nodeset`, which only picks between the circuit's own solutions.

## 2. Switching transient

SW ramps 0 → 200 V in 10 µs; ON pulses at 20 µs, OFF at 30 µs.

- Completes to 40 µs.
- **Set delay:** `ON_HS` − SW crosses +6 V 34 ns after ON rises.
- ON_HS − SW after set (29 µs): +12.00 V.
- Q − SW after set: -3.43 V.
- OFF_HS − SW after reset (39 µs): +12.00 V.
- QB − SW after reset: -3.58 V.
- **Observation — level-shift leg nodes before the ON edge (19.9 µs):** S5 = 27.5 V, S6 = 25.2 V, S9 = 57.7 V, S12 = 57.7 V. These HV-cascode sources are also 5 V NMOS drains; with ON = OFF = 0 they have no DC path, so the rail ramp leaves them charged. The BSIM3 5 V cards carry no junction breakdown, so these values are unclamped by the model.

## 3. Files

- `tb_levelshifter_op.cir` — DC operating point (§1). `tb_levelshifter.cir` — transient (§2).
- `run_lvlsh.py` — this harness. `lvlsh_results.json` — machine-readable results + provenance.
- Design: `levelshifter_top.spice`, `levelshifter.spice`, `buffer.spice`, `delay_cell.spice`, `inv.spice` (unchanged).
