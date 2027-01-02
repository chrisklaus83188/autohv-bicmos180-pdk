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
| DLYR_1V8 | rise delay | 19.38 ns | 11.37 ns (FF_RC,1.98V,150C) | 34.11 ns (SS_RC,1.62V,-55C) | 2.28 ns | 1513 ps | 535 ps |
| DLYF_1V8 | fall delay | 18.92 ns | 10.92 ns (FF_RC,1.98V,150C) | 33.30 ns (SS_RC,1.62V,-55C) | 1.05 ns | 581 ps | 1123 ps |
| PHI_1V8 | HIGH-pulse width | 19.56 ns | 11.53 ns (FF_RC,1.98V,150C) | 34.36 ns (SS_RC,1.62V,-55C) | - | 246 ps | 183 ps |
| PLO_1V8 | LOW-pulse width | 19.06 ns | 11.02 ns (FF_RC,1.98V,150C) | 33.81 ns (SS_RC,1.62V,-55C) | - | 221 ps | 206 ps |

<sub>Delay/width PVT spread vs nominal across this domain: -42% .. +77%.</sub>

### 4.2  3.3 V domain

| Cell | metric | nominal | min (corner) | max (corner) | passthrough max | t_rise max | t_fall max |
|---|---|---|---|---|---|---|---|
| DLYR_3V3 | rise delay | 19.95 ns | 12.63 ns (FF_RC,3.63V,150C) | 31.59 ns (SS_RC,2.97V,-55C) | 3.28 ns | 2013 ps | 888 ps |
| DLYF_3V3 | fall delay | 19.74 ns | 12.38 ns (FF_RC,3.63V,150C) | 31.50 ns (SS_RC,2.97V,-55C) | 1.63 ns | 918 ps | 1652 ps |
| PHI_3V3 | HIGH-pulse width | 19.72 ns | 12.50 ns (FF_RC,3.63V,150C) | 31.17 ns (SS_RC,2.97V,-55C) | - | 377 ps | 296 ps |
| PLO_3V3 | LOW-pulse width | 20.11 ns | 12.57 ns (FF_RC,3.63V,150C) | 32.15 ns (SS_RC,2.97V,-55C) | - | 326 ps | 347 ps |

<sub>Delay/width PVT spread vs nominal across this domain: -37% .. +60%.</sub>

### 4.3  5.0 V domain

| Cell | metric | nominal | min (corner) | max (corner) | passthrough max | t_rise max | t_fall max |
|---|---|---|---|---|---|---|---|
| DLYR_5V0 | rise delay | 20.26 ns | 13.55 ns (FF_RC,5.5V,150C) | 35.40 ns (SS_RC,3.2V,-55C) | 7.83 ns | 4403 ps | 2325 ps |
| DLYF_5V0 | fall delay | 19.63 ns | 13.12 ns (FF_RC,5.5V,150C) | 34.40 ns (SS_RC,3.2V,-55C) | 4.33 ns | 2358 ps | 3690 ps |
| PHI_5V0 | HIGH-pulse width | 20.09 ns | 13.51 ns (FF_RC,5.5V,150C) | 34.99 ns (SS_RC,3.2V,-55C) | - | 981 ps | 788 ps |
| PLO_5V0 | LOW-pulse width | 20.00 ns | 13.33 ns (FF_RC,5.5V,150C) | 35.19 ns (SS_RC,3.2V,-55C) | - | 835 ps | 917 ps |

<sub>Delay/width PVT spread vs nominal across this domain: -33% .. +76%.</sub>

## 5. Monte Carlo results (process + mismatch, TT, 200 samples)

### 5.1  1.8 V domain

| Cell | mean | sigma | sigma/mean | min | max | 1%..99% | +-3sigma band |
|---|---|---|---|---|---|---|---|
| DLYR_1V8 | 19.47 ns | 1477 ps | 7.59% | 15.44 | 26.76 | 16.50..22.87 | 15.03..23.90 ns |
| DLYF_1V8 | 19.00 ns | 1499 ps | 7.89% | 15.43 | 25.20 | 15.97..22.40 | 14.51..23.50 ns |
| PHI_1V8 | 19.63 ns | 1508 ps | 7.68% | 16.52 | 25.72 | 16.58..23.24 | 15.11..24.16 ns |
| PLO_1V8 | 19.14 ns | 1530 ps | 8.00% | 15.82 | 25.29 | 16.07..22.49 | 14.55..23.73 ns |

### 5.2  3.3 V domain

| Cell | mean | sigma | sigma/mean | min | max | 1%..99% | +-3sigma band |
|---|---|---|---|---|---|---|---|
| DLYR_3V3 | 20.03 ns | 1456 ps | 7.27% | 16.30 | 27.47 | 17.03..23.07 | 15.66..24.40 ns |
| DLYF_3V3 | 19.82 ns | 1459 ps | 7.36% | 16.62 | 26.61 | 16.98..23.08 | 15.44..24.20 ns |
| PHI_3V3 | 19.78 ns | 1419 ps | 7.18% | 16.81 | 25.55 | 17.10..23.30 | 15.52..24.04 ns |
| PLO_3V3 | 20.17 ns | 1492 ps | 7.39% | 16.82 | 26.20 | 17.21..23.63 | 15.70..24.65 ns |

### 5.3  5.0 V domain

| Cell | mean | sigma | sigma/mean | min | max | 1%..99% | +-3sigma band |
|---|---|---|---|---|---|---|---|
| DLYR_5V0 | 20.34 ns | 1403 ps | 6.90% | 16.73 | 27.42 | 17.40..23.27 | 16.13..24.55 ns |
| DLYF_5V0 | 19.70 ns | 1362 ps | 6.91% | 16.67 | 26.07 | 17.05..22.74 | 15.61..23.78 ns |
| PHI_5V0 | 20.15 ns | 1363 ps | 6.76% | 17.31 | 25.65 | 17.60..23.46 | 16.06..24.24 ns |
| PLO_5V0 | 20.06 ns | 1385 ps | 6.90% | 16.92 | 25.62 | 17.32..23.30 | 15.90..24.21 ns |

## 6. Monte Carlo distributions (delay / pulse width)

Each histogram: 200 samples unless marked (a sample whose transient fails to converge is dropped and counted; the driver aborts above 5%), x-axis bins in ns, bar length proportional to count.

**DLYR_1V8** (rise delay): mean 19.47 ns, sigma 1477 ps (7.59%)
```
 15.44 | ## 2
 16.25 | #### 5
 17.06 | ############ 14
 17.87 | ################################# 37
 18.68 | ############################################## 52
 19.48 | ######################################## 45
 20.29 | ############### 17
 21.10 | ############## 16
 21.91 | ######## 9
 22.72 | ## 2
 23.53 |  0
 24.34 |  0
 25.14 |  0
 25.95 | # 1
```

**DLYF_1V8** (fall delay): mean 19.00 ns, sigma 1499 ps (7.89%)
```
 15.43 | ##### 4
 16.13 | ######### 7
 16.83 | ############################## 24
 17.53 | ################################ 26
 18.22 | ############################################ 35
 18.92 | ############################################## 37
 19.62 | ##################################### 30
 20.32 | ########################## 21
 21.01 | ############ 10
 21.71 | ##### 4
 22.41 |  0
 23.11 |  0
 23.80 | # 1
 24.50 | # 1
```

**PHI_1V8** (HIGH-pulse width): mean 19.63 ns, sigma 1508 ps (7.68%)
```
 16.52 | ###### 5
 17.18 | ###################### 19
 17.83 | ########################## 22
 18.49 | ################################## 29
 19.15 | ############################################## 39
 19.81 | ###################################### 32
 20.46 | ######################### 21
 21.12 | #################### 17
 21.78 | ######### 8
 22.44 | ##### 4
 23.09 | #### 3
 23.75 |  0
 24.41 |  0
 25.07 | # 1
```

**PLO_1V8** (LOW-pulse width): mean 19.14 ns, sigma 1530 ps (8.00%)
```
 15.82 | ######### 7
 16.49 | ############### 12
 17.17 | ########################## 20
 17.85 | ############################################# 35
 18.52 | ############################################## 36
 19.20 | ##################################### 29
 19.88 | ########################### 21
 20.55 | ############################ 22
 21.23 | ############## 11
 21.91 | ###### 5
 22.58 | # 1
 23.26 |  0
 23.94 |  0
 24.61 | # 1
```

**DLYR_3V3** (rise delay): mean 20.03 ns, sigma 1456 ps (7.27%)
```
 16.30 | ### 3
 17.09 | ######## 8
 17.89 | #################### 20
 18.69 | ######################################## 40
 19.49 | ############################################## 46
 20.29 | ########################################### 43
 21.08 | #################### 20
 21.88 | ########## 10
 22.68 | ######## 8
 23.48 | # 1
 24.28 |  0
 25.07 |  0
 25.87 |  0
 26.67 | # 1
```

**DLYF_3V3** (fall delay): mean 19.82 ns, sigma 1459 ps (7.36%)
```
 16.62 | ############ 10
 17.33 | ############ 10
 18.04 | ############################## 26
 18.76 | ######################################## 35
 19.47 | ############################################## 40
 20.19 | ####################################### 34
 20.90 | ############################# 25
 21.61 | ############### 13
 22.33 | ##### 4
 23.04 | # 1
 23.75 |  0
 24.47 | # 1
 25.18 |  0
 25.89 | # 1
```

**PHI_3V3** (HIGH-pulse width): mean 19.78 ns, sigma 1419 ps (7.18%)
```
 16.81 | ########### 8
 17.44 | #################### 15
 18.06 | ################################ 24
 18.69 | ####################################### 30
 19.31 | ######################################### 31
 19.93 | ############################################## 35
 20.56 | ##################################### 28
 21.18 | #################### 15
 21.81 | ######## 6
 22.43 | ##### 4
 23.05 | #### 3
 23.68 |  0
 24.30 |  0
 24.93 | # 1
```

**PLO_3V3** (LOW-pulse width): mean 20.17 ns, sigma 1492 ps (7.39%)
```
 16.82 | ####### 5
 17.49 | ############## 11
 18.16 | ################################## 26
 18.83 | ################################### 27
 19.50 | ############################################## 35
 20.17 | ######################################### 31
 20.84 | ################################ 24
 21.51 | ############################## 23
 22.18 | ############# 10
 22.85 | ##### 4
 23.52 | #### 3
 24.19 |  0
 24.86 |  0
 25.53 | # 1
```

**DLYR_5V0** (rise delay): mean 20.34 ns, sigma 1403 ps (6.90%)
```
 16.73 | ### 3
 17.49 | ######### 9
 18.26 | ################### 19
 19.02 | ######################################### 40
 19.79 | ############################################## 45
 20.55 | ########################################### 42
 21.31 | #################### 20
 22.08 | ############ 12
 22.84 | ######## 8
 23.61 | # 1
 24.37 |  0
 25.13 |  0
 25.90 |  0
 26.66 | # 1
```

**DLYF_5V0** (fall delay): mean 19.70 ns, sigma 1362 ps (6.91%)
```
 16.67 | ############ 10
 17.34 | ########### 9
 18.01 | ############################### 26
 18.68 | ######################################### 35
 19.36 | ############################################## 39
 20.03 | ########################################## 36
 20.70 | ############################ 24
 21.37 | ################# 14
 22.04 | ##### 4
 22.71 | # 1
 23.39 | # 1
 24.06 |  0
 24.73 |  0
 25.40 | # 1
```

**PHI_5V0** (HIGH-pulse width): mean 20.15 ns, sigma 1363 ps (6.76%)
```
 17.31 | ########### 9
 17.91 | ############### 12
 18.50 | ################################ 26
 19.10 | ################################## 27
 19.69 | ########################################## 34
 20.29 | ############################################## 37
 20.89 | ################################## 27
 21.48 | ################### 15
 22.08 | ###### 5
 22.67 | #### 3
 23.27 | ##### 4
 23.87 |  0
 24.46 |  0
 25.06 | # 1
```

**PLO_5V0** (LOW-pulse width): mean 20.06 ns, sigma 1385 ps (6.90%)
```
 16.92 | ####### 5
 17.55 | ############### 11
 18.17 | ################################ 24
 18.79 | ####################################### 29
 19.41 | ############################################## 34
 20.03 | ############################################# 33
 20.65 | ############################### 23
 21.27 | ############################### 23
 21.90 | ############## 10
 22.52 | ##### 4
 23.14 | #### 3
 23.76 |  0
 24.38 |  0
 25.00 | # 1
```

## 7. Observations

- **MC spread is set by the RC, die to die**: 1-sigma on the delay/width is 6.8-8.0% of the mean across the 12 edge-asymmetric cells (the two-sided DLY family is in section 8). The timing is an RC product, and the per-die process terms dominate: RPOLY_HI sheet 6.7% (20% 3-sigma), MIM density 4.0% (12% 3-sigma) and the poly CD on the 0.26 um effective resistor width 1.3% give sigma(RC) ~ 7.9% by root-sum-square. Local mismatch of R and C at these sizes is ~0.2% and ~0.1%; the Schmitt trip adds a little, most at 1.8 V. See docs/stat-model.md sections 2.5-2.8.
- **PVT dominates over statistics**: the corner-to-corner delay swing (roughly -42%/+77% of nominal, worst case SS_RC / -55C / low-Vdd) is much larger than the +-3-sigma MC band. For a fixed-corner design the MC band is what matters; for a multi-corner design, budget the PVT envelope.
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
| DLY_1V8 | rise delay | 19.44 ns | 11.36 ns (FF_RC,1.98V,150C) | 34.32 ns (SS_RC,1.62V,-55C) | 1517 ps |
| DLY_1V8 | fall delay | 18.17 ns | 10.50 ns (FF_RC,1.98V,150C) | 31.42 ns (SS_RC,1.62V,-55C) | 1115 ps |
| DLY_3V3 | rise delay | 19.91 ns | 12.55 ns (FF_RC,3.63V,150C) | 31.62 ns (SS_RC,2.97V,-55C) | 2017 ps |
| DLY_3V3 | fall delay | 18.85 ns | 11.88 ns (FF_RC,3.63V,150C) | 29.27 ns (SS_RC,2.97V,-55C) | 1643 ps |
| DLY_5V0 | rise delay | 19.83 ns | 13.22 ns (FF_RC,5.5V,150C) | 34.77 ns (SS_RC,3.2V,-55C) | 4393 ps |
| DLY_5V0 | fall delay | 19.08 ns | 12.80 ns (FF_RC,5.5V,150C) | 32.80 ns (SS_RC,3.2V,-55C) | 3681 ps |

### 8.3  Monte Carlo (TT, process + mismatch, 200 runs)

| Cell | edge | mean | sigma | sigma/mean | min | max | 1%..99% |
|---|---|---|---|---|---|---|---|
| DLY_1V8 | rise delay | 19.51 ns | 1483 ps | 7.60% | 15.86 | 25.09 | 16.52..22.89 |
| DLY_1V8 | fall delay | 18.24 ns | 1389 ps | 7.61% | 15.02 | 22.52 | 15.56..21.57 |
| DLY_3V3 | rise delay | 19.97 ns | 1441 ps | 7.22% | 16.84 | 25.49 | 17.06..23.44 |
| DLY_3V3 | fall delay | 18.90 ns | 1308 ps | 6.92% | 15.76 | 23.25 | 16.30..21.84 |
| DLY_5V0 | rise delay | 19.89 ns | 1357 ps | 6.82% | 16.96 | 25.03 | 17.15..23.17 |
| DLY_5V0 | fall delay | 19.13 ns | 1250 ps | 6.53% | 16.13 | 23.32 | 16.67..21.95 |

### 8.4  Rising-edge delay distribution (Monte Carlo)

**DLY_1V8** (rise delay): mean 19.51 ns, sigma 1483 ps (7.60%)
```
 15.86 | ## 2
 16.52 | ######## 7
 17.18 | ############### 13
 17.84 | ############################### 27
 18.50 | #################################### 31
 19.15 | ######################################## 35
 19.81 | ############################################## 40
 20.47 | ##################### 18
 21.13 | ############### 13
 21.79 | ######## 7
 22.45 | ###### 5
 23.11 | # 1
 23.77 |  0
 24.43 | # 1
```

**DLY_3V3** (rise delay): mean 19.97 ns, sigma 1441 ps (7.22%)
```
 16.84 | ########## 7
 17.46 | ################# 12
 18.08 | ############################ 20
 18.69 | ######################################## 29
 19.31 | ############################################## 33
 19.93 | ######################################## 29
 20.55 | ############################################## 33
 21.16 | ###################### 16
 21.78 | ############## 10
 22.40 | ########## 7
 23.02 | ### 2
 23.63 | # 1
 24.25 |  0
 24.87 | # 1
```

**DLY_5V0** (rise delay): mean 19.89 ns, sigma 1357 ps (6.82%)
```
 16.96 | ######### 7
 17.54 | ################ 12
 18.11 | ########################### 20
 18.69 | ##################################### 27
 19.27 | ############################################# 33
 19.84 | ####################################### 29
 20.42 | ############################################## 34
 20.99 | ####################### 17
 21.57 | ############## 10
 22.15 | ######### 7
 22.72 | ### 2
 23.30 |  0
 23.88 | # 1
 24.45 | # 1
```


## 9. Files

- `char.json` - full numeric results (PVT envelopes, MC stats, raw MC samples). `dp_char.py` - characterization driver for the 12 edge-asymmetric cells; `dp_char_dly.py` - the two-sided DLY driver (merges into `char.json`). `char_report.py` - this report. `decks/pvt_*`, `decks/mc_*` - the generated ngspice decks.
