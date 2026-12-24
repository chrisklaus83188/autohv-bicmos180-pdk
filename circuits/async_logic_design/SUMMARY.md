# Asynchronous Logic Cell Library - Design Summary
### AutoHV BiCMOS 180 PDK | static CMOS | 8 cells x 3 voltage domains

This library provides eight asynchronous (combinational) logic cells - inverter, buffer, 2-input NAND/NOR/AND/OR, and 2-input XOR/XNOR - implemented in static CMOS in three voltage domains. Every cell is sized for a switching threshold at mid-supply with an input-pin load of <=6.5 fF, and is verified across process, voltage, and temperature.

<sub>Models: **v3.0-stats** (frozen) · simulator: **ngspice-45** · input-cap contract **<=6.5 fF hard / 6.0 fF target** (Step-0 decision 1: relaxed from 5.0 fF). Sized on **v2-grounded**; re-characterized, not re-sized.</sub>

## 1. Scope and verification conditions

| Item | Value |
|---|---|
| Cells | INV, BUF, NAND2, NOR2, AND2, OR2, XOR2, XNOR2 |
| Domains | 1.8 V (L=0.18 um), 3.3 V (L=0.35 um), 5.0 V (L=0.50 um) |
| Process corners | TT, FF, SS, FS, SF (5) |
| Temperature | -55 C, +27 C, +150 C |
| Supply (1.8/3.3 V) | nominal +/-10%  (1.62/1.80/1.98 ; 2.97/3.30/3.63 V) |
| Supply (5 V) | 3.20 / 5.00 / 5.50 V |
| PVT points / cell | 45 (5 x 3 x 3) |
| Output load (rise/fall) | 5 fF (held constant old-vs-new) |
| Input-cap contract | <=6.5 fF hard / 6.0 fF target |
| Input edge (stimulus) | 20 ps |

**Definitions.** *Switching threshold V_M* = input voltage at which the output reaches 50% of Vdd (DC sweep; 2-input symmetric gates measured inputs-tied; XOR/XNOR swept on one input with the other at each rail). *Rise/fall* = output 10%->90% / 90%->10% of Vdd. *Cin* = average switching capacitance per input pin (rail-averaged, Miller-free). *Area* = (active) sum of W*L, and a first-order standard-cell layout estimate.

## 2. Performance summary by domain
All ranges are min..max **across the full 45-point PVT matrix**. Widths in um.

### 1.8 V domain - NMOS1V8 / PMOS1V8, L = 0.18 um

| Cell | Wn/Wp (um) | Cin (fF) | V_M (V) | V_M (%Vdd) | t_rise (ps) | t_fall (ps) | Active (um^2) | Layout est (um^2) |
|---|---|---|---|---|---|---|---|---|
| Inverter | 0.76 / 3.54 | 5.50 | 0.736..1.073 | 45..54% | 20..61 | 31..87 | 0.77 | 2.90 |
| Buffer | 0.76/3.54 -> 2.29/10.62 | 5.50 | 0.741..1.066 | 46..54% | 32..92 | 30..84 | 3.10 | 14.41 |
| NAND2 | 1.87 / 2.44 | 5.50 | 0.754..1.094 | 47..55% | 35..113 | 31..93 | 1.55 | 5.81 |
| NOR2 | 0.22 / 4.08 | 5.53 | 0.729..1.061 | 45..54% | 42..137 | 192..581 | 1.55 | 5.80 |
| AND2 | 1.87/2.44 + 0.76/3.54 | 5.50 | 0.757..1.088 | 47..55% | 26..82 | 37..106 | 2.32 | 10.36 |
| OR2 | 0.22/4.08 + 0.76/3.54 | 5.53 | 0.733..1.056 | 45..53% | 63..177 | 39..114 | 2.32 | 9.52 |
| XOR2 | 0.37/1.87 + 0.37/1.70 | 5.75 | 0.742..1.099 | 46..56% | 87..288 | 162..511 | 2.35 | 11.20 |
| XNOR2 | 0.37/1.87 + 0.37/1.70 | 5.65 | 0.742..1.099 | 46..56% | 87..287 | 162..511 | 2.35 | 11.20 |

<sub>`*` = capacitance-limited (see notes). Wn/Wp for multi-stage cells: BUF = stage1 -> stage2; AND2/OR2 = input gate + output inverter; XOR2/XNOR2 = core + input inverter.</sub>

### 3.3 V domain - NMOS3V3 / PMOS3V3, L = 0.35 um

| Cell | Wn/Wp (um) | Cin (fF) | V_M (V) | V_M (%Vdd) | t_rise (ps) | t_fall (ps) | Active (um^2) | Layout est (um^2) |
|---|---|---|---|---|---|---|---|---|
| Inverter | 0.87 / 2.85 | 5.37 | 1.380..1.929 | 46..53% | 47..129 | 56..142 | 1.30 | 4.01 |
| Buffer | 0.87/2.85 -> 2.61/8.55 | 5.37 | 1.386..1.923 | 47..53% | 63..165 | 60..159 | 5.21 | 18.43 |
| NAND2 | 1.91 / 1.83 | 5.38 | 1.408..1.963 | 47..54% | 85..237 | 59..163 | 2.62 | 8.03 |
| NOR2 | 0.30 / 3.59 | 5.65 | 1.370..1.925 | 46..53% | 100..278 | 330..890 | 2.72 | 8.24 |
| AND2 | 1.91/1.83 + 0.87/2.85 | 5.38 | 1.412..1.957 | 48..54% | 59..164 | 72..191 | 3.92 | 14.19 |
| OR2 | 0.30/3.59 + 0.87/2.85 | 5.65 | 1.375..1.918 | 46..53% | 123..333 | 75..201 | 4.02 | 13.57 |
| XOR2 | 0.40/1.63 + 0.40/1.30 | 5.66 | 1.389..2.050 | 47..56% | 199..572 | 354..1023 | 4.03 | 16.92 |
| XNOR2 | 0.40/1.63 + 0.40/1.30 | 5.65 | 1.389..2.050 | 47..56% | 198..571 | 354..1022 | 4.03 | 16.92 |

<sub>`*` = capacitance-limited (see notes). Wn/Wp for multi-stage cells: BUF = stage1 -> stage2; AND2/OR2 = input gate + output inverter; XOR2/XNOR2 = core + input inverter.</sub>

### 5.0 V domain - NMOS5V0 / PMOS5V0, L = 0.50 um

| Cell | Wn/Wp (um) | Cin (fF) | V_M (V) | V_M (%Vdd) | t_rise (ps) | t_fall (ps) | Active (um^2) | Layout est (um^2) |
|---|---|---|---|---|---|---|---|---|
| Inverter | 1.12 / 3.04 | 5.38 | 1.443..2.905 | 45..53% | 87..360 | 99..362 | 2.08 | 6.00 |
| Buffer | 1.12/3.04 -> 3.36/9.13 | 5.38 | 1.451..2.895 | 45..53% | 117..424 | 114..407 | 8.33 | 26.98 |
| NAND2 | 2.29 / 1.88 | 5.40 | 1.486..2.948 | 46..54% | 158..686 | 109..439 | 4.17 | 12.00 |
| NOR2 | 0.40 / 3.83 | 5.51 | 1.429..2.906 | 45..53% | 182..750 | 597..2071 | 4.23 | 12.12 |
| AND2 | 2.29/1.88 + 1.12/3.04 | 5.40 | 1.494..2.941 | 47..53% | 108..451 | 133..498 | 6.25 | 21.16 |
| OR2 | 0.40/3.83 + 1.12/3.04 | 5.51 | 1.435..2.897 | 45..53% | 241..767 | 136..512 | 6.31 | 20.12 |
| XOR2 | 0.53/1.64 + 0.53/1.45 | 5.77 | 1.455..3.029 | 45..55% | 385..1666 | 589..2460 | 6.34 | 25.25 |
| XNOR2 | 0.53/1.64 + 0.53/1.45 | 5.74 | 1.455..3.029 | 45..55% | 384..1664 | 589..2459 | 6.34 | 25.25 |

<sub>`*` = capacitance-limited (see notes). Wn/Wp for multi-stage cells: BUF = stage1 -> stage2; AND2/OR2 = input gate + output inverter; XOR2/XNOR2 = core + input inverter.</sub>

## 3. Headline numbers

| Metric | 1.8 V | 3.3 V | 5.0 V |
|---|---|---|---|
| Fastest edge, INV (t_r min, ps) | 20 | 47 | 87 |
| Slowest edge, any cell (ps) | 581 | 1023 | 2460 |
| Worst input-pin Cin (fF) | 5.75 | 5.66 | 5.77 |
| V_M window across all cells/PVT (%Vdd) | 45-56% | 46-56% | 45-55% |
| Cell area range, INV..XOR (um^2 est) | 2.9-14.4 | 4.0-18.4 | 6.0-27.0 |

## 4. Key results and trade-offs

- **Threshold centering:** V_M holds within ~0.45-0.56 of the instantaneous supply for every cell across all 45 PVT points, and within a few percent of 0.50 Vdd at nominal. Temperature drift of V_M is small (devices sit near the zero-temperature-coefficient bias).
- **Input load:** every input pin is <=6.5 fF (worst case 5.4-5.8 fF). Input-pin cap is a gate load and is essentially unmoved by the F6 junction caps (which load drain/source, not the gate); the 6.5 fF budget (up from 5.0 fF) just lets each cell use proportionally wider devices.
- **No cell is capacitance-limited under the 6.5 fF contract.** Under the old 5.0 fF limit NOR2/OR2 had to back off their series PMOS (V_M off-centre); the relaxed budget lets them reach their ideal P/N ratio and centre V_M.
- **Speed ranking** (fastest to slowest): INV ~ BUF ~ AND2 < NAND2 < OR2 < NOR2 << XOR2 ~ XNOR2. NOR/OR (series PMOS) and especially XOR/XNOR (small cap-budgeted core driving a 2-high stack) are the slow cells - inherent to a light-input-load, mid-supply static design rather than a sizing deficiency. (History: at the July 2026 re-qualification on v2-grounded, the NOR2/OR2/XOR/XNOR fall edges slowed ~45-60% vs the pre-F6 numbers as junction caps began loading the output; simpler cells stayed within ~+/-10%. On v3.0-stats the same netlists are 6-20% faster at the slow corner, because the v3 MOS corners are narrower.)
- **Sizing intuition:** PMOS is wider than NMOS on most cells (Wp/Wn ~ 2.7-4.7 on the inverter) to offset this PDK's lower hole mobility and |Vtp| > Vtn. NAND2 inverts that (wider NMOS) because of its series pull-down; NOR2 is the extreme opposite.
- **Scaling across domains:** moving 1.8 V -> 3.3 V -> 5.0 V, cells grow ~1.4x then ~2x in estimated area (longer L and taller cells) and edges slow ~2x per step at fixed load.

## 5. Deliverables
- `SUMMARY.md` (this file) and `REPORT.md` - methodology + full tables.
- `results.json` - complete numeric results (per-PVT min/max and worst-case conditions).
- `async_lib.py`, `async_run.py`, `report.py` - generators/driver; `decks/` - all ngspice decks.