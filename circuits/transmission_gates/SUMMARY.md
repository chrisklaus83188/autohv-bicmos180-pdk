# Transmission gates — summary

18 CMOS analog-switch cells for the AutoHV BiCMOS 180 PDK. Full method, data and
caveats in [REPORT.md](REPORT.md). Numbers below are on the **v3.0-stats** models
(re-measured, not re-sized; the cells and widths are unchanged).

## Pick a cell

`TG_<class>_<domain>` — bodies tied to the rails, ports `a b en vdd gnd`.
`TGB_<class>_<domain>` — bodies on pins, ports `a b en bn bp vdd gnd`.
Class is `1K`, `100R` or `10R`; domain is `1V8`, `3V3` or `5V0`. Only `en` is
driven; each cell makes its own complement.

| | Ron typ | Ron max over PVT | total width | terminal C off | worst injected charge |
|---|---|---|---|---|---|
| `TG_1K_3V3` | 1002 Ω | 1929 Ω | 16.1 µm | 15 fF | 0.03 pC |
| `TG_100R_3V3` | 99.7 Ω | 192 Ω | 161 µm | 147 fF | 0.25 pC |
| `TG_10R_3V3` | 9.96 Ω | 19.2 Ω | 1610 µm | 1.47 pF | 1.61 pC |
| `TG_1K_5V0` | 993 Ω | 1952 Ω | 29.4 µm | 23 fF | 0.06 pC |
| `TG_100R_5V0` | 99.0 Ω | 194 Ω | 294 µm | 225 fF | 0.63 pC |
| `TG_10R_5V0` | 9.89 Ω | 19.4 Ω | 2940 µm | 2.25 pF | 3.90 pC |

Typical is TT, nominal supply, 27 °C, and is the worst case over input level.
Max is over five corners, supply ±10 %, −55 to +150 °C, and every input level.
The 1.8 V rows are deliberately left out of this table — see below.

## Three things that shape the design

1. **Wp/Wn = 2.5, family-wide.** Sweeping the split at fixed total width put the
   optimum between 2.0 and 3.0 in every domain, independent of width, with a
   shallow minimum. One ratio costs under 2 % anywhere.
2. **`Ron × Wtot` is constant above roughly 50 µm of width.** So sizing is one
   number per domain: 1.345e4, 1.604e4 and 2.909e4 Ω·µm at 1.8, 3.3 and 5 V with
   the bodies on the rails. Putting the bodies on the signal node instead buys
   1.40× at 5 V and 1.92× at 1.8 V.
3. **Class is a trade of resistance against charge.** Resistance, terminal
   capacitance and injected charge all scale with width, so a decade of Ron costs
   a decade of capacitance. Charge grows a little less, 6–7× from 100R to 10R,
   because the gate resistance of the widest cells slows the turn-off edge and
   more channel charge returns through the source side.

## Read this before using a 1.8 V cell

At the slow corner with the rail 10 % low and the die at −55 °C, `TG_*_1V8`
rises to about 60× its typical resistance near mid-rail (62× for the 1K class). Both devices are
marginal at once and the gate very nearly opens. Supply droop is the dominant
term: the same cold slow corner at the nominal 1.8 V rail costs only 7×.

Use a `TGB_*_1V8` cell with the bodies driven from the signal node, which
recovers the full input range in every class, or restrict the guaranteed signal window to
the bands in REPORT.md §6. The 3.3 V and 5 V families need neither.

## Reproduce

```bash
cd circuits/transmission_gates
python 01_ron_vs_level.py && python 02_ratio.py && python 03_size_ladder.py
python 04_pvt.py && python 05_limits.py
python gen_cells.py && python 06_verify.py && python report.py
bash ../../xschem/gen_tg_syms.sh
ngspice -b smoke.cir
```

`gen_cells.py` writes `cells/*.lib`, `cells.lib`, and the 18 schematics under
`xschem/transmission_gates/`. `xschem/gen_tg_syms.sh` writes the 18 symbols,
following the repository pattern of keeping symbol generators under `xschem/`.
Everything else only reads.
