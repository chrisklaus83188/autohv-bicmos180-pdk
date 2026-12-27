# Transmission gates — AutoHV BiCMOS 180 PDK

18 CMOS analog-switch cells: three supply domains, three impedance classes,
two body options. Sizing is derived from the characterization below rather
than assumed, and every cell is cross-checked against the device-level data
it was sized from.

| | |
|---|---|
| netlist authority | `circuits/transmission_gates/cells.lib` (18 `.subckt`) |
| symbols / schematics | `xschem/transmission_gates/` |
| simulator | ngspice `ngspice-45` |
| model tag | `v3.0-stats` |
| corners | TT FF SS FS SF |
| supply | nominal ±10 % |
| temperature | −55 / +27 / +150 °C |

## 1. Cell list

`TG_<class>_<domain>` ties the bodies to the rails: NMOS body to `gnd`, PMOS
body to `vdd`. `TGB_<class>_<domain>` brings the two bodies out as pins `bn`
and `bp`. Both carry an internal inverter, so only `en` is driven.

```
TG_<class>_<dom>    a b en vdd gnd
TGB_<class>_<dom>   a b en bn bp vdd gnd
```

| cell | Wn total | Wp total | finger W × M (N / P) | inverter Wn / Wp |
|---|---|---|---|---|
| `TG_1K_1V8` / `TGB_1K_1V8` | 4 µm | 10 µm | 4×1 / 10×1 | 0.4 / 1 µm |
| `TG_100R_1V8` / `TGB_100R_1V8` | 40 µm | 100 µm | 40×1 / 100×1 | 4 / 10 µm |
| `TG_10R_1V8` / `TGB_10R_1V8` | 400 µm | 1000 µm | 100×4 / 100×10 | 40 / 100 µm |
| `TG_1K_3V3` / `TGB_1K_3V3` | 4.6 µm | 11.5 µm | 4.6×1 / 11.5×1 | 0.46 / 1.15 µm |
| `TG_100R_3V3` / `TGB_100R_3V3` | 46 µm | 115 µm | 46×1 / 57.5×2 | 4.6 / 11.5 µm |
| `TG_10R_3V3` / `TGB_10R_3V3` | 460 µm | 1150 µm | 92×5 / 95.83×12 | 46 / 115 µm |
| `TG_1K_5V0` / `TGB_1K_5V0` | 8.4 µm | 21 µm | 8.4×1 / 21×1 | 0.84 / 2.1 µm |
| `TG_100R_5V0` / `TGB_100R_5V0` | 84 µm | 210 µm | 84×1 / 70×3 | 8.4 / 21 µm |
| `TG_10R_5V0` / `TGB_10R_5V0` | 840 µm | 2100 µm | 93.33×9 / 100×21 | 84 / 210 µm |

Per-finger width is `Wtot / ceil(Wtot / 100 µm)`, which keeps fingers as wide
as the 100 µm fabrication window allows. That is deliberate — see §7.

## 2. Minimum-size gate: where the resistance peaks

Both devices at the fabrication floor, `L = Lmin`, TT / nominal / 27 °C. The
on-resistance is measured as `dV / dI` with a 1 mV probe across the switch,
swept over the full input range.

| domain | Wmin | Ron at 0 V | Ron at Vdd | peak Ron | peak at |
|---|---|---|---|---|---|
| 1V8 | 0.22 µm | 4772 Ω | 1.6e+04 Ω | 4.486e+04 Ω | 1.08 V |
| 3V3 | 0.3 µm | 8222 Ω | 2.586e+04 Ω | 4.352e+04 Ω | 2.24 V |
| 5V0 | 0.4 µm | 1.545e+04 Ω | 4.337e+04 Ω | 6.376e+04 Ω | 3.55 V |

The peak sits well above mid-rail in every domain, because at equal widths the
NMOS is the stronger device and the crossover where both are weak shifts up
toward the positive rail. That is what motivates §3.

## 3. Wp / Wn balance

At a fixed total drawn width — the area proxy — the split between the two
devices was swept and the peak-over-level Ron recorded. Minimizing peak Ron at
fixed total width is the same as minimising area for a given peak Ron.

| domain | best ratio at Wtot = 2 µm | best at Wtot = 20 µm | peak Ron at 20 µm |
|---|---|---|---|
| 1V8 | 2.5 | 2.5 | 677.1 Ω |
| 3V3 | 3.0 | 3.0 | 779.3 Ω |
| 5V0 | 2.5 | 2.5 | 1463 Ω |

The optimum is width-independent and the minimum is shallow: anything from 2.0
to 3.0 is within a couple of percent. **Wp/Wn = 2.5 is frozen for the whole
family**, which is within 2 % of the per-domain optimum everywhere.

## 4. Resistance versus size

Total drawn width swept geometrically at Wp/Wn = 2.5, peak-over-level Ron
recorded. Above roughly 50 µm of total width the product `Ron × Wtot` is
constant, so the curve is a single number per domain and body option.

| domain | Ron·W, bodies at rails | Ron·W, bodies at the signal | body-effect penalty |
|---|---|---|---|
| 1V8 | 1.345e+04 Ω·µm | 6990 Ω·µm | 1.92× |
| 3V3 | 1.604e+04 Ω·µm | 1.085e+04 Ω·µm | 1.48× |
| 5V0 | 2.909e+04 Ω·µm | 2.072e+04 Ω·µm | 1.40× |

Read it as: total width for a target resistance is `Ron·W / target`. Taking
the bodies off the rails and onto the signal node buys a factor of 1.4 to 1.9,
and buys the most exactly where it is needed most, at 1.8 V.

The three classes follow from that constant, rounded to a decade family:

| domain | 1 kΩ | 100 Ω | 10 Ω |
|---|---|---|---|
| 1V8 | 14 µm | 140 µm | 1400 µm |
| 3V3 | 16.1 µm | 161 µm | 1610 µm |
| 5V0 | 29.4 µm | 294 µm | 2940 µm |

## 5. PVT envelope

Five corners × three supplies × three temperatures = 45 points, and at every
one of them the full input-level sweep, so `Ron max` is a worst case over
level as well as over PVT. Bodies at the rails — the shipping configuration.

| cell | Ron typ | Ron min | Ron max | max/typ | worst-case point |
|---|---|---|---|---|---|
| `TG_1K_1V8` | 970.3 Ω | 145.4 Ω | 6.043e+04 Ω | 62.3× | SS 1.62V -55C level=0.8586V |
| `TG_100R_1V8` | 96.11 Ω | 14.52 Ω | 5788 Ω | 60.2× | SS 1.62V -55C level=0.8586V |
| `TG_10R_1V8` | 9.607 Ω | 1.452 Ω | 577.5 Ω | 60.1× | SS 1.62V -55C level=0.8586V |
| `TG_1K_3V3` | 1002 Ω | 294.6 Ω | 1929 Ω | 1.9× | SS 2.97V 150C level=1.9305V |
| `TG_100R_3V3` | 99.66 Ω | 29.27 Ω | 191.7 Ω | 1.9× | SS 2.97V 150C level=1.9305V |
| `TG_10R_3V3` | 9.962 Ω | 2.926 Ω | 19.16 Ω | 1.9× | SS 2.97V 150C level=1.9305V |
| `TG_1K_5V0` | 993.1 Ω | 355.9 Ω | 1952 Ω | 2.0× | SS 4.5V 150C level=3.06V |
| `TG_100R_5V0` | 98.97 Ω | 35.29 Ω | 194.3 Ω | 2.0× | SS 4.5V 150C level=3.06V |
| `TG_10R_5V0` | 9.893 Ω | 3.529 Ω | 19.42 Ω | 2.0× | SS 4.5V 150C level=3.06V |

The 3.3 V and 5 V families hold a **1.9–2.0× max-over-typical** spread and a
5–7× total spread, which is an ordinary switch specification. The 1.8 V family
does not (62× max-over-typical), and that is the main finding of this work.

With the bodies driven to the signal node instead (the `TGB` cells wired that
way), the same matrix gives:

| cell | Ron typ | Ron max | max/typ |
|---|---|---|---|
| `TGB_1K_1V8` | 502 Ω | 1810 Ω | 3.6× |
| `TGB_100R_1V8` | 49.93 Ω | 177.3 Ω | 3.6× |
| `TGB_10R_1V8` | 4.992 Ω | 17.71 Ω | 3.5× |
| `TGB_1K_3V3` | 676.7 Ω | 1263 Ω | 1.9× |
| `TGB_100R_3V3` | 67.39 Ω | 125.6 Ω | 1.9× |
| `TGB_10R_3V3` | 6.737 Ω | 12.55 Ω | 1.9× |
| `TGB_1K_5V0` | 707.1 Ω | 1342 Ω | 1.9× |
| `TGB_100R_5V0` | 70.48 Ω | 133.6 Ω | 1.9× |
| `TGB_10R_5V0` | 7.045 Ω | 13.36 Ω | 1.9× |

## 6. The 1.8 V dead zone

At the slow corner with the supply 10 % low and the die cold, the 1.8 V
rail-tied gate very nearly opens near mid-rail. Both devices are simultaneously
marginal: the NMOS gate overdrive is under 0.8 V while its body effect is at
full strength, and the PMOS is in the same state mirrored. Resistance rises by
more than an order of magnitude.

| supply | corner | temp | peak Ron, TG_100R_1V8 | / typical |
|---|---|---|---|---|
| 1.80 V | TT | 27 °C | 96.1 Ω | 1.0× |
| 1.80 V | SS | −55 °C | 633 Ω | 6.6× |
| 1.62 V | SS | 150 °C | 240 Ω | 2.5× |
| 1.62 V | SS | 27 °C | 707 Ω | 7.4× |
| 1.62 V | SS | −55 °C | 5.79 kΩ | 60.2× |

Supply droop is the dominant term, not temperature: at the nominal 1.8 V rail
the same cold slow corner costs only 7×. Below about 1.7 V the two threshold
voltages stop overlapping and the gate has no input level at which either
device is strongly on.

Holding Ron under 3× its class nominal, the guaranteed input window at the
worst point is:

| cell | bodies at rails | bodies at the signal |
|---|---|---|
| `1K_1V8` | 0..0.729 and 0.988..1.620 | full 0..vdd |
| `100R_1V8` | 0..0.729 and 0.988..1.620 | full 0..vdd |
| `10R_1V8` | 0..0.729 and 0.988..1.620 | full 0..vdd |
| `1K_3V3` | full 0..vdd | full 0..vdd |
| `100R_3V3` | full 0..vdd | full 0..vdd |
| `10R_3V3` | full 0..vdd | full 0..vdd |
| `1K_5V0` | full 0..vdd | full 0..vdd |
| `100R_5V0` | full 0..vdd | full 0..vdd |
| `10R_5V0` | full 0..vdd | full 0..vdd |

Three ways to live with it, in order of preference:

1. **Use the `TGB` cell at 1.8 V and drive the bodies from the signal node.**
   That alone recovers the full input range on every class.
2. **Restrict the guaranteed signal range** to the window in the table and
   treat the band around mid-rail as a don't-care.
3. **Over-drive `en` above the supply.** Outside the scope of these cells, and
   it needs a charge pump, but it is the standard fix.

## 7. Narrow-width threshold and the class scaling

Between the 1 kΩ and 100 Ω classes the ten-to-one width step buys a
10.4× resistance step at the worst dead-zone point (SS, 1.62 V, −55 °C).
BSIM3's narrow-width term raises Vth as width shrinks,

```
dVth = K3 * tox * phi_s / (Weff + W0)
```

and in the subthreshold dead zone the current depends exponentially on Vth, so
a width-dependent threshold would show up here first. With the grounded
`K3 = 2`, `W0 = 0.25 µm` (docs/bsim3-defaults-audit.md §4, landed 2026-09-19)
the term is a few mV at these finger widths and the step stays close to 1/W.
Under the earlier BSIM3 defaults (`K3 = 80`, `W0 = 2.5 µm`, about 84 mV at
W = 1 µm) the same step was 34× and the 1.8 V dead zone was 99× typical.

Two consequences:

- Per-finger width is still chosen as wide as the fabrication window allows.
  The grounded `K3` carries a ±100 % error bar, so splitting into many narrow
  fingers would reintroduce a width-dependent threshold at the cold corner.
- **The narrow-width values are literature-grounded, not extracted** from this
  process, so the size of the 1.8 V dead zone carries model uncertainty. The
  qualitative conclusion — that a 1.8 V rail-tied gate opens up at
  slow/cold/low-supply — does not depend on them.

## 8. Current range

Two separate limits. The device rating is the PDK DC current density times the
NMOS width, which binds because near the ground rail the NMOS carries
everything. The useful limit is almost always the voltage drop instead.

| cell | device Idc limit | current at 100 mV drop, typ | at 100 mV, worst case |
|---|---|---|---|
| `TG_1K_1V8` | 8 mA | 0.103 mA | 0.00165 mA |
| `TG_100R_1V8` | 80 mA | 1.04 mA | 0.0173 mA |
| `TG_10R_1V8` | 800 mA | 10.4 mA | 0.173 mA |
| `TG_1K_3V3` | 7.36 mA | 0.0998 mA | 0.0518 mA |
| `TG_100R_3V3` | 73.6 mA | 1 mA | 0.522 mA |
| `TG_10R_3V3` | 736 mA | 10 mA | 5.22 mA |
| `TG_1K_5V0` | 10.08 mA | 0.101 mA | 0.0512 mA |
| `TG_100R_5V0` | 100.8 mA | 1.01 mA | 0.515 mA |
| `TG_10R_5V0` | 1008 mA | 10.1 mA | 5.15 mA |

The device rating is never the binding constraint at these sizes: reaching it
would put volts across the switch.

## 9. What the low-resistance classes cost

| cell | terminal C, off | terminal C, on | worst-case injected charge | inverter delay |
|---|---|---|---|---|
| `TG_1K_1V8` | 15.55 fF | 20.67 fF | +0.009 pC at 1.62 V | 0.08 / 0.10 ns |
| `TG_100R_1V8` | 154.1 fF | 205.6 fF | +0.087 pC at 1.62 V | 0.04 / 0.06 ns |
| `TG_10R_1V8` | 1541 fF | 2055 fF | +0.612 pC at 1.35 V | 0.11 / 0.18 ns |
| `TG_1K_3V3` | 14.81 fF | 23.62 fF | +0.025 pC at 2.97 V | 0.14 / 0.17 ns |
| `TG_100R_3V3` | 147 fF | 235.3 fF | +0.245 pC at 2.97 V | 0.10 / 0.15 ns |
| `TG_10R_3V3` | 1469 fF | 2352 fF | +1.614 pC at 2.48 V | 0.10 / 0.12 ns |
| `TG_1K_5V0` | 22.6 fF | 35.81 fF | +0.064 pC at 4.50 V | 0.24 / 0.28 ns |
| `TG_100R_5V0` | 225 fF | 357.3 fF | +0.628 pC at 4.50 V | 0.16 / 0.24 ns |
| `TG_10R_5V0` | 2249 fF | 3572 fF | +3.895 pC at 3.75 V | 0.16 / 0.17 ns |

All three scale as the width does, so the choice of class is a straight trade
of resistance against node loading and injected charge. Injection is worst near
the positive rail, where the PMOS carries the channel charge and the NMOS
contributes nothing to cancel it. The inverter delay is the skew between the
two pass devices; it is well under a nanosecond in every cell, and a switch
that is briefly half-open during that window is harmless.

## 10. Verification

All 18 cells were instantiated from `cells.lib` and re-measured. The `TGB`
cells were checked twice, with the bodies strapped to the rails and to the
signal node. All 27 checks reproduce the device-level characterization to
better than 0.01 %, which is the cross-check that the generator emitted the
geometry that was actually characterized. Symbols pass the repository pin-grid
guard.

Reproduce with:

```bash
cd circuits/transmission_gates
python 01_ron_vs_level.py && python 02_ratio.py && python 03_size_ladder.py
python 04_pvt.py && python 05_limits.py
python gen_cells.py && python 06_verify.py && python report.py
bash ../../xschem/gen_tg_syms.sh     # the 18 Xschem symbols
```

## 11. Caveats

- **−55 °C is outside the model's stated window.** `device_limits.csv` gives
  `Tj_max` as −40 to +150 °C and the library header declares a −40 to +150 °C
  qualification range. The −55 °C column is an extrapolation, and it is the
  worst column for the 1.8 V dead zone (TG_100R_1V8 at SS 1.62 V: 5.79 kΩ at −55 °C
  against 707 Ω at 27 °C), so it matters. The
  repository's delay-cell characterization already runs at −55 °C, so this
  follows existing practice rather than setting it.
- **±10 % on the 3.3 V rail exceeds a device rating.** 3.63 V is above the
  `Vgs_dcmax` of 3.6 V for NMOS3V3/PMOS3V3 by 30 mV, and `en` sits at the rail.
  The 5 V case lands exactly on its 5.5 V rating. The 1.8 V case has margin.
- **`TGB` body pins are not protected.** Driving `bn` above either switch
  terminal, or `bp` below either, forward-biases a body junction. Nothing in
  the cell prevents it.
- **Narrow-width threshold behaviour is literature-grounded, not extracted** (§7).
- The bodies-at-the-signal configuration assumes an isolated well per switch.
  Whether that is available is a layout question this characterization does not
  answer.

