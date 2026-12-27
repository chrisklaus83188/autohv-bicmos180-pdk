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
| idle | +11.26 | +11.26 | +0.00 | +0.00 | 109.12 nA | 0.01 nA |
| set | -3.38 | +12.00 | +12.00 | +0.00 | 1.34 nA | 0.02 nA |
| reset | +12.00 | -3.38 | +0.00 | +12.00 | 1.34 nA | 0.02 nA |

- **Outputs:** `ON_HS`/`OFF_HS` reach SW and BOOT in set and reset (within 0.5 V).
- **Observation — latch low level -3.38 V from SW** (BOOT − 15.38 V). No element in the circuit holds Q/QB at SW. The low side stops where the 5 V PMOS drain junctions on Q/QB, whose n-well is at BOOT, reach their 15.64 V breakdown (D-2026-12-26-5, D-2026-12-27-1): the 12 V bootstrap leaves 3.64 V to that limit.
- **Observation — idle returns the balanced point** (Q = QB = SW +11.26 V, I_BOOT 109 nA), although the deck seeds the full reset state (`.nodeset` on Q, QB, Q2, Q2B and both outputs). With ON = OFF = 0 no element pulls the low latch side down, and the off-state leakages on it pull it up, so the solver finds no latched DC state to keep. In the transient the latch holds its state between edges.

## 2. Switching transient

SW ramps 0 → 200 V in 10 µs; ON pulses at 20 µs, OFF at 30 µs.

- Completes to 40 µs.
- **Power-up state:** the ramp leaves the latch set (`ON_HS` − SW = +12.00 V at 19.9 µs).
- **Set delay:** not measurable in this run: the latch was already set when ON rose.
- **Reset delay:** `OFF_HS` − SW crosses +6 V 21 ns after OFF rises.
- ON_HS − SW after set (29 µs): +12.00 V.
- Q − SW after set: -3.39 V.
- OFF_HS − SW after reset (39 µs): +12.00 V.
- QB − SW after reset: -3.39 V.
- **Observation — level-shift leg nodes before the ON edge (19.9 µs):** S5 = 16.0 V, S6 = 16.0 V, S9 = 16.0 V, S12 = 16.0 V. These HV-cascode sources are also 5 V NMOS drains; with ON = OFF = 0 they have no DC path, so the rail ramp charges them until the 5 V NMOS drain junction breaks down at 16.22 V (D-2026-12-26-5, D-2026-12-27-1).

## 3. Files

- `tb_levelshifter_op.cir` — DC operating point (§1). `tb_levelshifter.cir` — transient (§2).
- `run_lvlsh.py` — this harness. `lvlsh_results.json` — machine-readable results + provenance.
- Design: `levelshifter_top.spice`, `levelshifter.spice`, `buffer.spice`, `delay_cell.spice`, `inv.spice` (unchanged).
