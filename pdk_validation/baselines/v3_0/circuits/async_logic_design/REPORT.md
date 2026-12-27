# Asynchronous Logic Cell Family - AutoHV BiCMOS 180 PDK

Static CMOS standard-cell set (8 cells x 3 voltage domains = 24 cells), each sized for a mid-supply switching threshold with <=6.5 fF input-pin load, characterized across the full PVT matrix in ngspice.

<sub>Models: **v3.0-stats** (frozen) · simulator: **ngspice-45** · input-cap contract: **<=6.5 fF hard / 6.0 fF sizing target** (Step-0 decision 1: relaxed from 5.0 fF for the v2-grounded re-qualification). Sized on **v2-grounded**; re-characterized, not re-sized.</sub>

## 1. Design approach & test conditions

**Devices / channel length** (drawn L fixed per voltage class):

| Domain | N / P device | L (um) | Nominal Vdd | Supply corners |
|---|---|---|---|---|
| 1v8 | NMOS1V8/PMOS1V8 | 0.18 | 1.80 V | 1.62, 1.80, 1.98 V |
| 3v3 | NMOS3V3/PMOS3V3 | 0.35 | 3.30 V | 2.97, 3.30, 3.63 V |
| 5v0 | NMOS5V0/PMOS5V0 | 0.50 | 5.00 V | 3.20, 5.00, 5.50 V |

**PVT matrix** (45 points per cell): 5 process corners {TT,FF,SS,FS,SF} x 3 temperatures {-55, 27, 150 C} x 3 supplies (per table above).

**Sizing strategy.** Each cell is built in static CMOS. The P/N width ratio is tuned (via a DC ratio sweep) so the switching threshold V_M = Vdd/2 at the nominal corner (TT, 27 C, nominal Vdd). Absolute device widths are then scaled so each input pin presents <=6.5 fF. AND2/OR2 = NAND2/NOR2 + inverter; BUF = inverter + 3x inverter; XOR2/XNOR2 = 12-transistor static gates (two input inverters generate complementary inputs). Minimum drawn width 0.22/0.30/0.40 um (1.8/3.3/5 V).

**Input capacitance** is the average switching load: small-signal AC capacitance at the input pin evaluated at both rails (in=0 and in=Vdd) and averaged. Evaluating at the rails avoids Miller inflation of Cgd that occurs at the high-gain trip point, giving the load a driving stage actually sees.

**Switching threshold V_M** = input voltage at which the output crosses 50% of Vdd (DC sweep). Symmetric 2-input gates are measured with inputs tied. XOR2/XNOR2 cannot be measured tied (output never toggles), so each is swept on one input with the other held at 0 and at Vdd; both thresholds are reported.

**Rise/fall** = output 10%->90% (rise) and 90%->10% (fall) of Vdd, driving a fixed 5 fF load (~fanout-of-1; the load is held constant old-vs-new so the comparison is not muddied by a load change) with a 20 ps input edge. The old-vs-new shift is the *net* of two effects: the F6 drain/source junction caps add real output load (slower), while the relaxed cap budget allows wider devices (faster). Min = fastest corner, Max = slowest corner across PVT.

**Area.** No layout was produced; area is a transparent estimate. *Active gate area* = sum of W*L over all transistors. *Layout estimate* = (poly columns x contacted-poly pitch) x (tallest PMOS + tallest NMOS + rail/well overhead), with CPP = 0.50/0.70/0.90 um and overhead = 1.5/2.0/2.5 um for 1.8/3.3/5 V. Treat as a relative/first-order figure.

## 2.1  1.8 V (NMOS1V8/PMOS1V8) domain

### Sizing

| Cell | Wn (um) | Wp (um) | Wp/Wn | Cin (fF) | # dev |
|---|---|---|---|---|---|
| Inverter | 0.76 | 3.54 | 4.6 | 5.50 | 2 |
| Buffer | 0.76+2.29 | 3.54+10.62 | 4.6 | 5.50 | 4 |
| NAND2 | 1.87 | 2.44 | 1.3 | 5.50 | 4 |
| NOR2 | 0.22 | 4.08 | 18.5 | 5.53 | 4 |
| AND2 | 1.87/0.76 | 2.44/3.54 | 1.3 | 5.50 | 6 |
| OR2 | 0.22/0.76 | 4.08/3.54 | 18.5 | 5.53 | 6 |
| XOR2 | 0.37(core)/0.37(inv) | 1.87/1.70 | 5.1 | 5.75 | 12 |
| XNOR2 | 0.37(core)/0.37(inv) | 1.87/1.70 | 5.1 | 5.65 | 12 |

### Results across PVT

| Cell | V_M min..max (V) | V_M (%Vdd) | t_rise min..max (ps) | t_fall min..max (ps) | Active area (um^2) | Layout est (um^2) |
|---|---|---|---|---|---|---|
| Inverter | 0.736..1.073 | 45..54% | 20..61 | 31..87 | 0.77 | 2.90 |
| Buffer | 0.741..1.066 | 46..54% | 32..92 | 30..84 | 3.10 | 14.41 |
| NAND2 | 0.754..1.094 | 47..55% | 35..113 | 31..93 | 1.55 | 5.81 |
| NOR2 | 0.729..1.061 | 45..54% | 42..137 | 192..581 | 1.55 | 5.80 |
| AND2 | 0.757..1.088 | 47..55% | 26..82 | 37..106 | 2.32 | 10.36 |
| OR2 | 0.733..1.056 | 45..53% | 63..177 | 39..114 | 2.32 | 9.52 |
| XOR2 | 0.742..1.099 | 46..56% | 87..288 | 162..511 | 2.35 | 11.20 |
| XNOR2 | 0.742..1.099 | 46..56% | 87..287 | 162..511 | 2.35 | 11.20 |

<sub>V_M %Vdd = V_M as a fraction of the supply at that PVT point. XOR2/XNOR2 V_M spans both input conditions (other input = 0 and = Vdd).</sub>

## 2.2  3.3 V (NMOS3V3/PMOS3V3) domain

### Sizing

| Cell | Wn (um) | Wp (um) | Wp/Wn | Cin (fF) | # dev |
|---|---|---|---|---|---|
| Inverter | 0.87 | 2.85 | 3.3 | 5.37 | 2 |
| Buffer | 0.87+2.61 | 2.85+8.55 | 3.3 | 5.37 | 4 |
| NAND2 | 1.91 | 1.83 | 1.0 | 5.38 | 4 |
| NOR2 | 0.30 | 3.59 | 12.0 | 5.65 | 4 |
| AND2 | 1.91/0.87 | 1.83/2.85 | 1.0 | 5.38 | 6 |
| OR2 | 0.30/0.87 | 3.59/2.85 | 12.0 | 5.65 | 6 |
| XOR2 | 0.40(core)/0.40(inv) | 1.63/1.30 | 4.1 | 5.66 | 12 |
| XNOR2 | 0.40(core)/0.40(inv) | 1.63/1.30 | 4.1 | 5.65 | 12 |

### Results across PVT

| Cell | V_M min..max (V) | V_M (%Vdd) | t_rise min..max (ps) | t_fall min..max (ps) | Active area (um^2) | Layout est (um^2) |
|---|---|---|---|---|---|---|
| Inverter | 1.380..1.929 | 46..53% | 47..129 | 56..142 | 1.30 | 4.01 |
| Buffer | 1.386..1.923 | 47..53% | 63..165 | 60..159 | 5.21 | 18.43 |
| NAND2 | 1.408..1.963 | 47..54% | 85..237 | 59..163 | 2.62 | 8.03 |
| NOR2 | 1.370..1.925 | 46..53% | 100..278 | 330..890 | 2.72 | 8.24 |
| AND2 | 1.412..1.957 | 48..54% | 59..164 | 72..191 | 3.92 | 14.19 |
| OR2 | 1.375..1.918 | 46..53% | 123..333 | 75..201 | 4.02 | 13.57 |
| XOR2 | 1.389..2.050 | 47..56% | 199..572 | 354..1023 | 4.03 | 16.92 |
| XNOR2 | 1.389..2.050 | 47..56% | 198..571 | 354..1022 | 4.03 | 16.92 |

<sub>V_M %Vdd = V_M as a fraction of the supply at that PVT point. XOR2/XNOR2 V_M spans both input conditions (other input = 0 and = Vdd).</sub>

## 2.3  5.0 V (NMOS5V0/PMOS5V0) domain

### Sizing

| Cell | Wn (um) | Wp (um) | Wp/Wn | Cin (fF) | # dev |
|---|---|---|---|---|---|
| Inverter | 1.12 | 3.04 | 2.7 | 5.38 | 2 |
| Buffer | 1.12+3.36 | 3.04+9.13 | 2.7 | 5.38 | 4 |
| NAND2 | 2.29 | 1.88 | 0.8 | 5.40 | 4 |
| NOR2 | 0.40 | 3.83 | 9.6 | 5.51 | 4 |
| AND2 | 2.29/1.12 | 1.88/3.04 | 0.8 | 5.40 | 6 |
| OR2 | 0.40/1.12 | 3.83/3.04 | 9.6 | 5.51 | 6 |
| XOR2 | 0.53(core)/0.53(inv) | 1.64/1.45 | 3.1 | 5.77 | 12 |
| XNOR2 | 0.53(core)/0.53(inv) | 1.64/1.45 | 3.1 | 5.74 | 12 |

### Results across PVT

| Cell | V_M min..max (V) | V_M (%Vdd) | t_rise min..max (ps) | t_fall min..max (ps) | Active area (um^2) | Layout est (um^2) |
|---|---|---|---|---|---|---|
| Inverter | 1.443..2.905 | 45..53% | 87..360 | 99..362 | 2.08 | 6.00 |
| Buffer | 1.451..2.895 | 45..53% | 117..424 | 114..407 | 8.33 | 26.98 |
| NAND2 | 1.486..2.948 | 46..54% | 158..686 | 109..439 | 4.17 | 12.00 |
| NOR2 | 1.429..2.906 | 45..53% | 182..750 | 597..2071 | 4.23 | 12.12 |
| AND2 | 1.494..2.941 | 47..53% | 108..451 | 133..498 | 6.25 | 21.16 |
| OR2 | 1.435..2.897 | 45..53% | 241..767 | 136..512 | 6.31 | 20.12 |
| XOR2 | 1.455..3.029 | 45..55% | 385..1666 | 589..2460 | 6.34 | 25.25 |
| XNOR2 | 1.455..3.029 | 45..55% | 384..1664 | 589..2459 | 6.34 | 25.25 |

<sub>V_M %Vdd = V_M as a fraction of the supply at that PVT point. XOR2/XNOR2 V_M spans both input conditions (other input = 0 and = Vdd).</sub>

## 3. Notes and trade-offs

- **All input pins meet the <=6.5 fF target** (worst pin 5.4-5.8 fF). Input-pin cap is a gate load, so it is essentially unchanged by the F6 junction caps (which sit on drain/source diffusions); raising the budget to 6.5 fF simply lets each cell use wider devices for the same relative loading.
- **No cell is capacitance-limited under the 6.5 fF contract.** Under the old 5.0 fF limit NOR2/OR2 had to back off their series PMOS (V_M off-centre); the relaxed budget lets them reach their ideal P/N ratio and centre V_M at nominal.
- **NOR2/OR2 and XOR2/XNOR2 are intrinsically slower**: the series-PMOS pull-up (NOR/OR) and the small cap-budgeted core devices feeding a 2-high stack (XOR/XNOR) limit drive. This is fundamental to a light-input-load, mid-supply static design, not a sizing error. At the July 2026 re-qualification (v2-grounded) their fall edge slowed ~45-60% vs the pre-F6 characterization (series-PMOS/2-high pull networks loaded by real drain/source junction caps), while simpler cells stayed roughly flat (+/-~10%). Re-characterized on v3.0-stats without re-sizing, every slow-corner edge is 6-20% faster than on v2, because the v3 MOS corners are narrower.
- **V_M tracks supply well**: across all corners/temperatures V_M stays ~0.45-0.56 of the instantaneous supply for INV/BUF/NAND/AND/XOR/XNOR; temperature drift of V_M is small (the design is close to the zero-temp-coefficient bias).
- Rise/fall asymmetry (t_fall > t_rise on several cells) follows directly from the PMOS-heavy ratio required to center V_M given this PDK's |Vtp| > Vtn and lower hole mobility; the weaker NMOS makes the pull-down edge slower.

## 4. Files
- `async_lib.py` - deck generators + ngspice driver. `async_run.py` - sizing & PVT sweep. 
- `results.json` - full numeric results. `decks/` - every generated ngspice deck.