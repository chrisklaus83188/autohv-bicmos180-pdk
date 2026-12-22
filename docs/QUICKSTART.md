# Quickstart — AutoHV BiCMOS 180 PDK in ngspice

A 1-page guide to running simulations with this PDK. For the complete device list,
parameters, and worked examples, see
[`docs/AutoHV_BiCMOS180_PDK_Reference.docx`](docs/AutoHV_BiCMOS180_PDK_Reference.docx).

## 1. What you need

Only two files are required to simulate:

```
autohv_bicmos180_case.lib            # the 40 devices — this is what you .include
autohv_bicmos180_case_models.inc     # models, corners, statistics — pulled in by the .lib
```

Keep them in the **same folder**: the `.lib` includes the `.inc` by relative name.
(The `autohv_bicmos180_case/` symbol folder is only for drawing schematics in Qucs-S
and is not needed for simulation.)

## 2. Minimal deck

```spice
.include "autohv_bicmos180_case.lib"
.param case=0          ; corner: 0=TT 1=FF 2=SS 3=FS 4=SF
.param MM_ON=0         ; 1 = local device mismatch

Vdd d 0 1.8
Vg  g 0 1.8
X1  d g 0 0 NMOS1V8 W=10u L=1u M=1   ; pin order: d g s b

.op
.end
```

Run it from the folder holding the two library files:

```
ngspice -b mydeck.cir
```

## 3. The global knobs

| Parameter | Default | Effect |
|-----------|---------|--------|
| `case`    | 0       | Selects one process corner for the whole run (0=TT, 1=FF, 2=SS, 3=FS, 4=SF) |
| `MM_ON`   | 0       | Set to 1 to enable per-device local mismatch (Monte Carlo, random) |

Die-to-die process Monte Carlo runs through `tools/mc_driver.py --mode process` (or
`both`), not through a deck switch; see `examples/03_monte_carlo.cir`. The retired
`PROC_ON` switch drew each variable once per use, not once per die (docs/DECISIONS.md
D-2026-12-21-2).

Set them anywhere before the analysis line. `case` is global — one corner per run;
sweep it across runs for a corner analysis.

### Deterministic mismatch via `Z_*` (per-instance)

Every device subckt also accepts a **per-instance** parameter `Z_*` (default 0).
When set to a non-zero σ-multiple, the device's mismatch parameters (Vth, W/L, area,
sheet R, or cap density depending on the device class) are pinned to a deterministic
value instead of drawn randomly. This is the deterministic alternative to MM_ON=1
random draws and is intended for:

- worst-case bracketing (set ±3 on a matched pair to see the bound)
- sensitivity analysis (sweep Z_* from -3 to +3 on one device, watch the metric)
- CI-gating regression decks (deterministic results, no statistical noise)

Set `MM_ON=0` when using `Z_*` — the two terms add in the expression, so
enabling both at once gives a non-physical sum.

| MM_ON | Z_* on instance | Mode |
|-------|----------------------|------|
| 0 | 0 | No mismatch (default) |
| 1 | 0 | Random MC (the existing AGAUSS path) |
| 0 | ±k | Deterministic at ±k σ on that instance |
| 1 | ±k | **Don't do this** — random + deterministic summed |

Quick example — worst-case differential pair offset:

```spice
.param MM_ON=0
XM1 d1 g1 s b NMOS5V0 W=100u L=2u Z_VT=+3 Z_W=+3 Z_L=+3
XM2 d2 g2 s b NMOS5V0 W=100u L=2u Z_VT=-3 Z_W=-3 Z_L=-3
```

The full flow (sensitivity scan → compose worst-case pattern → lock as a
testbench corner suite), canonical patterns (diff pair, simple mirror, cascoded
mirror, cascode chain), and the four caveats every designer should know before
relying on this (joint-σ probability, linear-sensitivity assumption, sensitivity
sign across operating points, PROC ⊥ MM independence) are in
[`docs/MISMATCH_CORNERS.md`](MISMATCH_CORNERS.md).

## 4. Devices at a glance

| Family | Examples | Ports (pin order) | Size parameters |
|--------|----------|-------------------|-----------------|
| Core MOSFET | NMOS/PMOS 12, 18, 33, 50 | d g s b | `W`, `L`, `M` |
| HV DMOS/LDMOS | NDMOS 20–200, PDMOS 20–200, DNMOS20V | d g s | `W`, `M` (plus `L` on the 200 V LDMOSes) |
| Bipolar | NPN_LV/HV, PNP_HV/LAT | c b e | `AREA` |
| Diode / Zener | DIO_PN/FAST/SCH, DZ_5V6/12/24 | a c | `AREA` |
| Resistor | RPOLY_HI/LO, RNWELL, RNPLUS, RPPLUS | p n | `L`, `W` |
| Capacitor | CMIM_STD/HI, CMOM, CFRINGE | p n | `L`, `W` |

Voltage classes are encoded in the name (NMOS1V8 = 1.8 V, NDMOS200V = 200 V). Pin order
is what the netlist uses, so list nodes in that order on the instance line. Full
descriptions are in the reference manual.

## 5. Example decks

Runnable decks live in [`examples/`](examples/) (each includes the library via `../`):

| Deck | Analysis |
|------|----------|
| `01_nominal_op.cir` | Operating point at the typical corner |
| `02_corner_sweep.cir` | Step `case` over all five corners |
| `03_monte_carlo.cir` | Process + mismatch on a current mirror |
| `04_ndmos200_sizing.cir` | 200 V LDMOS on-resistance vs drift length |
| `05_nmos_idvds.cir` | NMOS output characteristics (`.dc`, stepped Vgs) |
| `06_cmos_inverter_tran.cir` | CMOS inverter switching (`.tran`, delay measurement) |

```
cd examples
ngspice -b 05_nmos_idvds.cir
```

## 6. Common pitfalls

- **Separate the files and the include breaks.** The `.lib` and `.inc` must sit
  together; run ngspice from that folder or give a full path in `.include`.
- **Wire the bulk.** Core MOSFETs are 4-terminal (`d g s b`) — connect `b`.
- **Use plain `.include`.** This is a flat library with no `.lib`/`.endl` sections.
- **DMOS size by `W`/`L`/`M`, not `AREA`.** Only bipolars, diodes, and Zeners use `AREA`.
