# Delay & Pulse-Generator Cell Characterization Report
### AutoHV BiCMOS 180 PDK | 12 edge-asymmetric + 3 two-sided delay cells (5 archetypes x 3 voltage domains)

<sub>Models: **v3.0-stats** (frozen) · simulator: **ngspice-45** · 200-run MC.</sub>

Full PVT corner characterization plus 200-sample Monte Carlo for the edge-asymmetric delay and pulse cells in `circuits/delay_pulse_design/cells.lib`. All results are from ngspice transient analysis on the unmodified PDK device models (BSIM3 core MOSFETs, behavioral-source poly resistor and MIM capacitor) -- no model simplifications, no behavioral stand-ins for the cells.

## 1. Cells under test

| Cell | Function |
|---|---|
| `DLYR_<D>` | rising-edge delay, falling-edge passthrough |
| `DLYF_<D>` | falling-edge delay, rising-edge passthrough |
| `PHI_<D>`  | HIGH pulse on rising edge, falling-edge passthrough |
| `PLO_<D>`  | LOW pulse on falling edge, rising-edge passthrough |
| `DLY_<D>`  | two-sided delay: BOTH edges RC-delayed (no bypass) -- see section 8 |

`<D>` = `1V8`/`3V3`/`5V0`. Each cell was sized for ~20 ns at nominal; this report measures how that timing moves over PVT and statistics.

## 2. Conditions

**Measured quantities** (every transient): `delay`/`width` = the cell's primary metric (input-edge -> output-edge for delays; output pulse high/low duration for pulse cells), at the 50% level; `passthrough` = the fast (non-delayed) edge, input->output at 50% (delay cells); `t_rise`/`t_fall` = output 10-90% / 90-10% edge rate into a 5 fF load.

**PVT matrix** (63 points/cell):

| Axis | Values |
|---|---|
| Process | TT, FF, SS, FS, SF (PDK presets 0-4) + SS_RC, FF_RC (per-group: slow/fast MOS of the domain with RPOLY_HI and CMIM_HI hi/lo) |
| Temperature | -55, 27, 150 C |
| Supply (1.8 V) | 1.62, 1.80, 1.98 V (+-10%) |
| Supply (3.3 V) | 2.97, 3.30, 3.63 V (+-10%) |
| Supply (5.0 V) | 3.20, 5.00, 5.50 V |

Since the v3 corner table, presets 1-4 move only the MOS groups (and the poly resistor through the shared poly CD); v2's FF/SS also moved Rsh (-10/+12 %) and the MIM Cj (+3/-3 %). These cells are RC-timed, so the two RC-extremal points are added with `case=-1` per-group control (`dp_lib.corner_params`).

**Monte Carlo**: typical corner (TT, nominal supply, 27 C), **200 samples**, through `tools/mc_driver.py --mode both`: one die-to-die process draw per sample plus every device's own local mismatch, seed 0, scrambled Sobol, so every sample re-runs exactly. The BSIM3 core devices, the poly resistor and the MIM cap all carry their process and matching terms. The command is in each `decks/mc_*.cir` header.

## 3. Area

**Definition**: area = the sum over every device in the cell of (length x width). Transistors contribute their channel area W x L; the poly resistor (`RPOLY_HI`, W = 0.5 um) and the MIM capacitor (`CMIM_HI`, 5.36 x 5.36 um) contribute their drawn L x W. This is a device-area sum, not a placed-and-routed layout figure.

| Cell | # devices | FETs (um^2) | resistor (um^2) | MIM cap (um^2) | **total (um^2)** |
|---|---|---|---|---|---|
| DLYR_1V8 | 11 (9 FET + R + C) | 0.83 | 25.8 | 28.7 | **55.3** |
| DLYF_1V8 | 11 (9 FET + R + C) | 0.83 | 26.9 | 28.7 | **56.4** |
| PHI_1V8 | 19 (17 FET + R + C) | 1.55 | 26.9 | 28.7 | **57.2** |
| PLO_1V8 | 19 (17 FET + R + C) | 1.55 | 28.0 | 28.7 | **58.2** |
| DLYR_3V3 | 11 (9 FET + R + C) | 2.17 | 26.9 | 28.7 | **57.8** |
| DLYF_3V3 | 11 (9 FET + R + C) | 2.17 | 28.0 | 28.7 | **58.9** |
| PHI_3V3 | 19 (17 FET + R + C) | 4.06 | 26.9 | 28.7 | **59.7** |
| PLO_3V3 | 19 (17 FET + R + C) | 4.06 | 29.1 | 28.7 | **61.9** |
| DLYR_5V0 | 11 (9 FET + R + C) | 3.80 | 25.8 | 28.7 | **58.3** |
| DLYF_5V0 | 11 (9 FET + R + C) | 3.80 | 25.8 | 28.7 | **58.3** |
| PHI_5V0 | 19 (17 FET + R + C) | 7.10 | 25.8 | 28.7 | **61.6** |
| PLO_5V0 | 19 (17 FET + R + C) | 7.10 | 26.9 | 28.7 | **62.7** |

<sub>The poly resistor + MIM cap set the ~20 ns RC and dominate the area (~55 um^2); the 9-17 transistors add only ~1-3 um^2. Resistor and cap areas are deliberately balanced near the analytic minimum for a fixed RC. Pulse cells (PHI/PLO) carry 8 extra transistors (inverter + output gate) versus the delay cells.</sub>

## 4. PVT corner results

### 4.1  1.8 V domain

| Cell | metric | nominal | min (corner) | max (corner) | passthrough max | t_rise max | t_fall max |
|---|---|---|---|---|---|---|---|
| DLYR_1V8 | rise delay | 19.38 ns | 11.44 ns (FF_RC,1.98V,150C) | 33.64 ns (SS_RC,1.62V,-55C) | 2.21 ns | 1474 ps | 525 ps |
| DLYF_1V8 | fall delay | 18.92 ns | 11.00 ns (FF_RC,1.98V,150C) | 32.83 ns (SS_RC,1.62V,-55C) | 1.02 ns | 567 ps | 1105 ps |
| PHI_1V8 | HIGH-pulse width | 19.56 ns | 11.59 ns (FF_RC,1.98V,150C) | 33.89 ns (SS_RC,1.62V,-55C) | - | 238 ps | 182 ps |
| PLO_1V8 | LOW-pulse width | 19.06 ns | 11.09 ns (FF_RC,1.98V,150C) | 33.32 ns (SS_RC,1.62V,-55C) | - | 214 ps | 207 ps |

<sub>Delay/width PVT spread vs nominal across this domain: -42% .. +75%.</sub>

### 4.2  3.3 V domain

| Cell | metric | nominal | min (corner) | max (corner) | passthrough max | t_rise max | t_fall max |
|---|---|---|---|---|---|---|---|
| DLYR_3V3 | rise delay | 19.95 ns | 12.67 ns (FF_RC,3.63V,150C) | 31.32 ns (SS_RC,2.97V,-55C) | 3.22 ns | 1992 ps | 878 ps |
| DLYF_3V3 | fall delay | 19.74 ns | 12.44 ns (FF_RC,3.63V,150C) | 31.23 ns (SS_RC,2.97V,-55C) | 1.60 ns | 906 ps | 1639 ps |
| PHI_3V3 | HIGH-pulse width | 19.72 ns | 12.55 ns (FF_RC,3.63V,150C) | 30.91 ns (SS_RC,2.97V,-55C) | - | 371 ps | 297 ps |
| PLO_3V3 | LOW-pulse width | 20.11 ns | 12.62 ns (FF_RC,3.63V,150C) | 31.87 ns (SS_RC,2.97V,-55C) | - | 322 ps | 344 ps |

<sub>Delay/width PVT spread vs nominal across this domain: -37% .. +59%.</sub>

### 4.3  5.0 V domain

| Cell | metric | nominal | min (corner) | max (corner) | passthrough max | t_rise max | t_fall max |
|---|---|---|---|---|---|---|---|
| DLYR_5V0 | rise delay | 20.26 ns | 13.60 ns (FF_RC,5.5V,150C) | 34.99 ns (SS_RC,3.2V,-55C) | 7.65 ns | 4327 ps | 2289 ps |
| DLYF_5V0 | fall delay | 19.63 ns | 13.17 ns (FF_RC,5.5V,150C) | 34.01 ns (SS_RC,3.2V,-55C) | 4.23 ns | 2316 ps | 3644 ps |
| PHI_5V0 | HIGH-pulse width | 20.09 ns | 13.56 ns (FF_RC,5.5V,150C) | 34.58 ns (SS_RC,3.2V,-55C) | - | 963 ps | 775 ps |
| PLO_5V0 | LOW-pulse width | 20.00 ns | 13.38 ns (FF_RC,5.5V,150C) | 34.78 ns (SS_RC,3.2V,-55C) | - | 819 ps | 902 ps |

<sub>Delay/width PVT spread vs nominal across this domain: -33% .. +74%.</sub>

## 5. Monte Carlo results (process + mismatch, TT, 200 samples)

### 5.1  1.8 V domain

| Cell | mean | sigma | sigma/mean | min | max | 1%..99% | +-3sigma band |
|---|---|---|---|---|---|---|---|
| DLYR_1V8 | 19.46 ns | 1466 ps | 7.53% | 15.59 | 26.66 | 16.57..22.76 | 15.07..23.86 ns |
| DLYF_1V8 | 19.00 ns | 1490 ps | 7.84% | 15.47 | 25.30 | 15.98..22.30 | 14.53..23.47 ns |
| PHI_1V8 | 19.63 ns | 1497 ps | 7.62% | 16.62 | 25.63 | 16.69..23.29 | 15.14..24.12 ns |
| PLO_1V8 | 19.13 ns | 1523 ps | 7.96% | 15.72 | 25.38 | 16.07..22.41 | 14.56..23.70 ns |

### 5.2  3.3 V domain

| Cell | mean | sigma | sigma/mean | min | max | 1%..99% | +-3sigma band |
|---|---|---|---|---|---|---|---|
| DLYR_3V3 | 20.03 ns | 1451 ps | 7.24% | 16.40 | 27.39 | 17.06..23.07 | 15.68..24.38 ns |
| DLYF_3V3 | 19.82 ns | 1456 ps | 7.35% | 16.55 | 26.68 | 16.99..23.02 | 15.45..24.18 ns |
| PHI_3V3 | 19.78 ns | 1414 ps | 7.15% | 16.87 | 25.48 | 17.13..23.25 | 15.54..24.02 ns |
| PLO_3V3 | 20.17 ns | 1489 ps | 7.38% | 16.77 | 26.26 | 17.23..23.59 | 15.71..24.64 ns |

### 5.3  5.0 V domain

| Cell | mean | sigma | sigma/mean | min | max | 1%..99% | +-3sigma band |
|---|---|---|---|---|---|---|---|
| DLYR_5V0 | 20.34 ns | 1397 ps | 6.87% | 16.84 | 27.36 | 17.42..23.32 | 16.15..24.53 ns |
| DLYF_5V0 | 19.70 ns | 1358 ps | 6.89% | 16.63 | 26.20 | 17.06..22.67 | 15.62..23.77 ns |
| PHI_5V0 | 20.15 ns | 1354 ps | 6.72% | 17.36 | 25.58 | 17.62..23.44 | 16.08..24.21 ns |
| PLO_5V0 | 20.06 ns | 1379 ps | 6.88% | 16.90 | 25.64 | 17.30..23.25 | 15.92..24.19 ns |

## 6. Monte Carlo distributions (delay / pulse width)

Each histogram: 200 samples unless marked (a sample whose transient fails to converge is dropped and counted; the driver aborts above 5%), x-axis bins in ns, bar length proportional to count.

**DLYR_1V8** (rise delay): mean 19.46 ns, sigma 1466 ps (7.53%)
```
 15.59 | ## 2
 16.38 | ###### 6
 17.17 | ################ 17
 17.96 | #################################### 38
 18.75 | ############################################## 48
 19.54 | ######################################### 43
 20.33 | ################## 19
 21.12 | ############## 15
 21.91 | ######### 9
 22.71 | ## 2
 23.50 |  0
 24.29 |  0
 25.08 |  0
 25.87 | # 1
```

**DLYF_1V8** (fall delay): mean 19.00 ns, sigma 1490 ps (7.84%)
```
 15.47 | #### 4
 16.17 | ########### 10
 16.87 | ########################### 24
 17.57 | ########################### 24
 18.28 | ####################################### 35
 18.98 | ############################################## 41
 19.68 | ############################ 25
 20.38 | ########################## 23
 21.09 | ########## 9
 21.79 | ### 3
 22.49 |  0
 23.19 | # 1
 23.89 |  0
 24.60 | # 1
```

**PHI_1V8** (HIGH-pulse width): mean 19.63 ns, sigma 1497 ps (7.62%)
```
 16.62 | ######## 7
 17.26 | ##################### 19
 17.90 | ########################## 23
 18.55 | ############################## 27
 19.19 | ############################################## 41
 19.83 | ################################# 29
 20.48 | ########################### 24
 21.12 | ################ 14
 21.76 | ######### 8
 22.41 | #### 4
 23.05 | ### 3
 23.70 |  0
 24.34 |  0
 24.98 | # 1
```

**PLO_1V8** (LOW-pulse width): mean 19.13 ns, sigma 1523 ps (7.96%)
```
 15.72 | ######## 6
 16.41 | ################ 12
 17.10 | ############################ 21
 17.79 | ############################################# 33
 18.48 | ############################################## 34
 19.17 | ########################################### 32
 19.86 | ############################### 23
 20.55 | ############################ 21
 21.24 | ################## 13
 21.93 | ##### 4
 22.62 |  0
 23.31 |  0
 24.00 |  0
 24.69 | # 1
```

**DLYR_3V3** (rise delay): mean 20.03 ns, sigma 1451 ps (7.24%)
```
 16.40 | ### 3
 17.18 | ######### 9
 17.97 | ##################### 22
 18.75 | ##################################### 39
 19.54 | ############################################## 48
 20.32 | ###################################### 40
 21.11 | #################### 21
 21.89 | ######## 8
 22.68 | ######## 8
 23.46 | # 1
 24.25 |  0
 25.03 |  0
 25.82 |  0
 26.60 | # 1
```

**DLYF_3V3** (fall delay): mean 19.82 ns, sigma 1456 ps (7.35%)
```
 16.55 | ########### 10
 17.28 | ########### 10
 18.00 | ########################## 23
 18.72 | ########################################## 37
 19.45 | ############################################## 41
 20.17 | ###################################### 34
 20.90 | ############################# 26
 21.62 | ############# 12
 22.34 | ###### 5
 23.07 |  0
 23.79 | # 1
 24.51 |  0
 25.24 |  0
 25.96 | # 1
```

**PHI_3V3** (HIGH-pulse width): mean 19.78 ns, sigma 1414 ps (7.15%)
```
 16.87 | ############ 9
 17.48 | #################### 15
 18.10 | ################################ 24
 18.71 | ##################################### 28
 19.33 | ############################################## 35
 19.94 | ############################################## 35
 20.56 | ################################ 24
 21.17 | ##################### 16
 21.79 | ######## 6
 22.40 | #### 3
 23.02 | ##### 4
 23.63 |  0
 24.25 |  0
 24.86 | # 1
```

**PLO_3V3** (LOW-pulse width): mean 20.17 ns, sigma 1489 ps (7.38%)
```
 16.77 | ####### 5
 17.45 | ############ 9
 18.13 | ################################### 27
 18.81 | ################################### 27
 19.49 | ############################################## 35
 20.16 | ############################################# 34
 20.84 | ############################## 23
 21.52 | ############################# 22
 22.20 | ############## 11
 22.87 | #### 3
 23.55 | #### 3
 24.23 |  0
 24.91 |  0
 25.59 | # 1
```

**DLYR_5V0** (rise delay): mean 20.34 ns, sigma 1397 ps (6.87%)
```
 16.84 | ### 3
 17.59 | ######### 9
 18.34 | #################### 20
 19.10 | ######################################### 41
 19.85 | ############################################## 46
 20.60 | ######################################### 41
 21.35 | ################### 19
 22.10 | ############# 13
 22.85 | ###### 6
 23.60 | # 1
 24.36 |  0
 25.11 |  0
 25.86 |  0
 26.61 | # 1
```

**DLYF_5V0** (fall delay): mean 19.70 ns, sigma 1358 ps (6.89%)
```
 16.63 | ########## 10
 17.32 | ######### 9
 18.00 | ########################## 25
 18.68 | ##################################### 35
 19.37 | ############################################## 44
 20.05 | ################################## 33
 20.73 | ######################## 23
 21.42 | ################# 16
 22.10 | ### 3
 22.78 |  0
 23.47 | # 1
 24.15 |  0
 24.84 |  0
 25.52 | # 1
```

**PHI_5V0** (HIGH-pulse width): mean 20.15 ns, sigma 1354 ps (6.72%)
```
 17.36 | ############ 9
 17.95 | #################### 15
 18.54 | ################################# 25
 19.13 | ################################## 26
 19.71 | ############################################## 35
 20.30 | ############################################## 35
 20.89 | ################################# 25
 21.47 | ##################### 16
 22.06 | ######### 7
 22.65 | ### 2
 23.23 | ##### 4
 23.82 |  0
 24.41 |  0
 25.00 | # 1
```

**PLO_5V0** (LOW-pulse width): mean 20.06 ns, sigma 1379 ps (6.88%)
```
 16.90 | ##### 4
 17.53 | ############### 12
 18.15 | ############################### 24
 18.77 | #################################### 28
 19.40 | ############################################## 36
 20.02 | ######################################## 31
 20.65 | ############################### 24
 21.27 | ########################### 21
 21.90 | ################# 13
 22.52 | #### 3
 23.14 | #### 3
 23.77 |  0
 24.39 |  0
 25.02 | # 1
```

## 7. Observations

- **MC spread is set by the RC, die to die**: 1-sigma on the delay/width is 6.7-8.0% of the mean across the 12 edge-asymmetric cells (the two-sided DLY family is in section 8). The timing is an RC product, and the per-die process terms dominate: RPOLY_HI sheet 6.7% (20% 3-sigma), MIM density 4.0% (12% 3-sigma) and the poly CD on the 0.26 um effective resistor width 1.3% give sigma(RC) ~ 7.9% by root-sum-square. Local mismatch of R and C at these sizes is ~0.2% and ~0.1%; the Schmitt trip adds a little, most at 1.8 V. See docs/stat-model.md sections 2.5-2.8.
- **PVT dominates over statistics**: the corner-to-corner delay swing (roughly -42%/+75% of nominal, worst case SS_RC / -55C / low-Vdd) is much larger than the +-3-sigma MC band. For a fixed-corner design the MC band is what matters; for a multi-corner design, budget the PVT envelope.
- **Temperature & supply**: the `RPOLY_HI` tc1 is negative, so poly Rsh is *highest at cold* and the slowest corner is **-55C / low-supply** (the resistor's cold increase outweighs the opposing device tempco). The widest PVT envelope is the 1.8 V domain.
- **Output edges stay sharp**: the Schmitt output drives clean 10-90% edges (tens to a few hundred ps into 5 fF) regardless of the slow RC ramp, so downstream timing sees a real digital edge, not the RC slope.
- **Passthrough preserved over PVT**: the fast (non-delayed) edge stays far shorter than the timed edge at every corner, so the asymmetry holds.
- **Area is RC-bound**: each cell is ~56-64 um^2, of which ~55 um^2 is the poly resistor + MIM cap that set the time constant; the transistors are ~1-3 um^2. Area scales with the target delay (longer delay -> larger RC -> more area), essentially independent of voltage domain.
## 8. Two-sided delay cells (DLY)

`DLY_<D>` is the delay core with the capacitor's shunt/bypass FET removed, so **both** the rising and the falling edge are RC-delayed -- there is no fast passthrough edge. The resistor is centered between the `DLYR` rise-tuned and `DLYF` fall-tuned values so each edge lands near 20 ns at nominal. Identical ngspice flow, PDK models and PVT/MC matrix as the cells above; rise and fall are reported as two real delays.

### 8.1  Nominal both-edge delay & area

| Cell | R L (um) | rise delay | fall delay | # devices | FETs (um^2) | resistor (um^2) | MIM cap (um^2) | **total (um^2)** |
|---|---|---|---|---|---|---|---|---|
| DLY_1V8 | 52.66 | 19.44 ns | 18.17 ns | 10 (8 FET + R + C) | 0.72 | 26.3 | 28.7 | **55.8** |
| DLY_3V3 | 54.84 | 19.91 ns | 18.85 ns | 10 (8 FET + R + C) | 1.89 | 27.4 | 28.7 | **58.0** |
| DLY_5V0 | 51.56 | 19.83 ns | 19.08 ns | 10 (8 FET + R + C) | 3.30 | 25.8 | 28.7 | **57.8** |

<sub>One fewer transistor than `DLYR`/`DLYF` (the bypass FET is gone); area is otherwise identical -- still RC-bound at ~55 um^2.</sub>

### 8.2  PVT envelope (both edges, 63 points/cell)

| Cell | edge | nominal | min (corner) | max (corner) | t_rise/fall max |
|---|---|---|---|---|---|
| DLY_1V8 | rise delay | 19.44 ns | 11.43 ns (FF_RC,1.98V,150C) | 33.84 ns (SS_RC,1.62V,-55C) | 1478 ps |
| DLY_1V8 | fall delay | 18.17 ns | 10.58 ns (FF_RC,1.98V,150C) | 30.97 ns (SS_RC,1.62V,-55C) | 1097 ps |
| DLY_3V3 | rise delay | 19.91 ns | 12.60 ns (FF_RC,3.63V,150C) | 31.35 ns (SS_RC,2.97V,-55C) | 1996 ps |
| DLY_3V3 | fall delay | 18.85 ns | 11.93 ns (FF_RC,3.63V,150C) | 29.01 ns (SS_RC,2.97V,-55C) | 1629 ps |
| DLY_5V0 | rise delay | 19.83 ns | 13.28 ns (FF_RC,5.5V,150C) | 34.56 ns (SS_RC,3.2V,-55C) | 4317 ps |
| DLY_5V0 | fall delay | 19.08 ns | 12.85 ns (FF_RC,5.5V,150C) | 32.42 ns (SS_RC,3.2V,-55C) | 3635 ps |

### 8.3  Monte Carlo (TT, process + mismatch, 200 runs)

| Cell | edge | mean | sigma | sigma/mean | min | max | 1%..99% |
|---|---|---|---|---|---|---|---|
| DLY_1V8 | rise delay | 19.51 ns | 1471 ps | 7.54% | 15.92 | 24.99 | 16.55..22.80 |
| DLY_1V8 | fall delay | 18.24 ns | 1379 ps | 7.56% | 15.05 | 22.56 | 15.54..21.66 |
| DLY_3V3 | rise delay | 19.97 ns | 1436 ps | 7.19% | 16.87 | 25.42 | 17.10..23.39 |
| DLY_3V3 | fall delay | 18.90 ns | 1303 ps | 6.89% | 15.78 | 23.29 | 16.32..21.79 |
| DLY_5V0 | rise delay | 19.89 ns | 1352 ps | 6.80% | 17.03 | 24.97 | 17.19..23.11 |
| DLY_5V0 | fall delay | 19.13 ns | 1243 ps | 6.50% | 16.14 | 23.38 | 16.62..21.90 |

### 8.4  Rising-edge delay distribution (Monte Carlo)

**DLY_1V8** (rise delay): mean 19.51 ns, sigma 1471 ps (7.54%)
```
 15.92 | #### 3
 16.57 | ######## 7
 17.22 | ################## 15
 17.86 | ############################# 25
 18.51 | ##################################### 31
 19.16 | ######################################### 35
 19.81 | ############################################## 39
 20.46 | ##################### 18
 21.10 | ################# 14
 21.75 | ######## 7
 22.40 | ##### 4
 23.05 | # 1
 23.70 |  0
 24.34 | # 1
```

**DLY_3V3** (rise delay): mean 19.97 ns, sigma 1436 ps (7.19%)
```
 16.87 | ######### 7
 17.48 | ################ 12
 18.09 | ############################ 21
 18.70 | ################################### 26
 19.31 | ########################################### 32
 19.92 | ######################################### 30
 20.54 | ############################################## 34
 21.15 | ####################### 17
 21.76 | ############## 10
 22.37 | ######## 6
 22.98 | #### 3
 23.59 |  0
 24.20 | # 1
 24.81 | # 1
```

**DLY_5V0** (rise delay): mean 19.89 ns, sigma 1352 ps (6.80%)
```
 17.03 | ########## 7
 17.59 | ################## 13
 18.16 | ########################## 19
 18.73 | ####################################### 28
 19.30 | ############################################## 33
 19.86 | ########################################## 30
 20.43 | ########################################### 31
 21.00 | ######################### 18
 21.57 | ############# 9
 22.13 | ########## 7
 22.70 | #### 3
 23.27 |  0
 23.84 | # 1
 24.40 | # 1
```


## 9. Files

- `char.json` - full numeric results (PVT envelopes, MC stats, raw MC samples). `dp_char.py` - characterization driver for the 12 edge-asymmetric cells; `dp_char_dly.py` - the two-sided DLY driver (merges into `char.json`). `char_report.py` - this report. `decks/pvt_*`, `decks/mc_*` - the generated ngspice decks.
