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
| DLYR_1V8 | rise delay | 19.24 ns | 11.36 ns (FF_RC,1.98V,150C) | 33.37 ns (SS_RC,1.62V,-55C) | 2.20 ns | 1441 ps | 512 ps |
| DLYF_1V8 | fall delay | 18.83 ns | 10.96 ns (FF_RC,1.98V,150C) | 32.64 ns (SS_RC,1.62V,-55C) | 1.01 ns | 552 ps | 1079 ps |
| PHI_1V8 | HIGH-pulse width | 19.38 ns | 11.50 ns (FF_RC,1.98V,150C) | 33.49 ns (SS_RC,1.62V,-55C) | - | 233 ps | 177 ps |
| PLO_1V8 | LOW-pulse width | 18.89 ns | 11.02 ns (FF_RC,1.98V,150C) | 33.01 ns (SS_RC,1.62V,-55C) | - | 216 ps | 203 ps |

<sub>Delay/width PVT spread vs nominal across this domain: -42% .. +75%.</sub>

### 4.2  3.3 V domain

| Cell | metric | nominal | min (corner) | max (corner) | passthrough max | t_rise max | t_fall max |
|---|---|---|---|---|---|---|---|
| DLYR_3V3 | rise delay | 19.75 ns | 12.55 ns (FF_RC,3.63V,150C) | 30.99 ns (SS_RC,2.97V,-55C) | 3.17 ns | 1919 ps | 844 ps |
| DLYF_3V3 | fall delay | 19.62 ns | 12.36 ns (FF_RC,3.63V,150C) | 31.02 ns (SS_RC,2.97V,-55C) | 1.56 ns | 870 ps | 1578 ps |
| PHI_3V3 | HIGH-pulse width | 19.46 ns | 12.38 ns (FF_RC,3.63V,150C) | 30.49 ns (SS_RC,2.97V,-55C) | - | 366 ps | 295 ps |
| PLO_3V3 | LOW-pulse width | 19.89 ns | 12.48 ns (FF_RC,3.63V,150C) | 31.50 ns (SS_RC,2.97V,-55C) | - | 319 ps | 341 ps |

<sub>Delay/width PVT spread vs nominal across this domain: -37% .. +58%.</sub>

### 4.3  5.0 V domain

| Cell | metric | nominal | min (corner) | max (corner) | passthrough max | t_rise max | t_fall max |
|---|---|---|---|---|---|---|---|
| DLYR_5V0 | rise delay | 20.04 ns | 13.46 ns (FF_RC,5.5V,150C) | 34.43 ns (SS_RC,3.2V,-55C) | 7.53 ns | 4146 ps | 2188 ps |
| DLYF_5V0 | fall delay | 19.49 ns | 13.08 ns (FF_RC,5.5V,150C) | 33.61 ns (SS_RC,3.2V,-55C) | 4.12 ns | 2211 ps | 3484 ps |
| PHI_5V0 | HIGH-pulse width | 19.78 ns | 13.34 ns (FF_RC,5.5V,150C) | 33.79 ns (SS_RC,3.2V,-55C) | - | 943 ps | 766 ps |
| PLO_5V0 | LOW-pulse width | 19.70 ns | 13.17 ns (FF_RC,5.5V,150C) | 34.05 ns (SS_RC,3.2V,-55C) | - | 808 ps | 890 ps |

<sub>Delay/width PVT spread vs nominal across this domain: -33% .. +73%.</sub>

## 5. Monte Carlo results (process + mismatch, TT, 200 samples)

### 5.1  1.8 V domain

| Cell | mean | sigma | sigma/mean | min | max | 1%..99% | +-3sigma band |
|---|---|---|---|---|---|---|---|
| DLYR_1V8 | 19.31 ns | 1429 ps | 7.40% | 15.76 | 23.47 | 16.00..22.89 | 15.02..23.60 ns |
| DLYF_1V8 | 18.90 ns | 1460 ps | 7.73% | 14.94 | 23.96 | 15.76..22.43 | 14.52..23.28 ns |
| PHI_1V8 | 19.45 ns | 1447 ps | 7.44% | 15.66 | 24.02 | 16.20..23.76 | 15.11..23.80 ns |
| PLO_1V8 | 18.98 ns | 1549 ps | 8.16% | 15.04 | 24.42 | 15.55..23.10 | 14.33..23.63 ns |

### 5.2  3.3 V domain

| Cell | mean | sigma | sigma/mean | min | max | 1%..99% | +-3sigma band |
|---|---|---|---|---|---|---|---|
| DLYR_3V3 (n=198) | 19.79 ns | 1385 ps | 7.00% | 16.07 | 24.03 | 16.76..23.34 | 15.63..23.94 ns |
| DLYF_3V3 | 19.68 ns | 1412 ps | 7.17% | 15.78 | 24.71 | 16.83..23.18 | 15.45..23.92 ns |
| PHI_3V3 | 19.53 ns | 1392 ps | 7.13% | 15.93 | 24.17 | 16.50..23.39 | 15.35..23.70 ns |
| PLO_3V3 | 19.96 ns | 1500 ps | 7.52% | 16.37 | 24.84 | 16.43..23.91 | 15.46..24.46 ns |

### 5.3  5.0 V domain

| Cell | mean | sigma | sigma/mean | min | max | 1%..99% | +-3sigma band |
|---|---|---|---|---|---|---|---|
| DLYR_5V0 | 20.10 ns | 1331 ps | 6.62% | 16.49 | 24.21 | 17.22..23.49 | 16.11..24.09 ns |
| DLYF_5V0 | 19.55 ns | 1313 ps | 6.72% | 15.91 | 24.24 | 16.95..22.76 | 15.61..23.49 ns |
| PHI_5V0 | 19.84 ns | 1338 ps | 6.74% | 16.43 | 24.35 | 16.95..23.42 | 15.83..23.86 ns |
| PLO_5V0 | 19.77 ns | 1388 ps | 7.02% | 16.42 | 24.20 | 16.63..23.33 | 15.60..23.93 ns |

## 6. Monte Carlo distributions (delay / pulse width)

Each histogram: 200 samples unless marked (a sample whose transient fails to converge is dropped and counted; the driver aborts above 5%), x-axis bins in ns, bar length proportional to count.

**DLYR_1V8** (rise delay): mean 19.31 ns, sigma 1429 ps (7.40%)
```
 15.76 | ###### 4
 16.31 | ### 2
 16.86 | ############### 11
 17.41 | ######################### 18
 17.96 | ################################# 24
 18.51 | ########################################## 30
 19.06 | ############################################## 33
 19.61 | ################################# 24
 20.17 | ################################### 25
 20.72 | ################## 13
 21.27 | ####### 5
 21.82 | ########## 7
 22.37 | ### 2
 22.92 | ### 2
```

**DLYF_1V8** (fall delay): mean 18.90 ns, sigma 1460 ps (7.73%)
```
 14.94 | # 1
 15.58 | ####### 6
 16.23 | ######### 8
 16.87 | ####################### 20
 17.52 | ############################# 25
 18.16 | ############################################## 40
 18.81 | ############################################ 38
 19.45 | ######################### 22
 20.10 | ####################### 20
 20.74 | ######### 8
 21.39 | ####### 6
 22.03 | ###### 5
 22.68 |  0
 23.32 | # 1
```

**PHI_1V8** (HIGH-pulse width): mean 19.45 ns, sigma 1447 ps (7.44%)
```
 15.66 | #### 3
 16.26 | #### 3
 16.86 | ########### 9
 17.45 | ################### 16
 18.05 | ################################ 27
 18.65 | ################################ 27
 19.24 | ############################################## 39
 19.84 | ################################## 29
 20.44 | ########################### 23
 21.03 | ########### 9
 21.63 | ######### 8
 22.23 | #### 3
 22.82 | # 1
 23.42 | #### 3
```

**PLO_1V8** (LOW-pulse width): mean 18.98 ns, sigma 1549 ps (8.16%)
```
 15.04 | #### 4
 15.71 | #### 4
 16.38 | ########### 10
 17.05 | #################### 18
 17.72 | ########################################## 37
 18.39 | ############################################## 41
 19.06 | ############################ 25
 19.73 | ################################# 29
 20.40 | ################## 16
 21.07 | ###### 5
 21.74 | ######## 7
 22.41 | # 1
 23.08 | ## 2
 23.75 | # 1
```

**DLYR_3V3** (rise delay, n=198): mean 19.79 ns, sigma 1385 ps (7.00%)
```
 16.07 | # 1
 16.64 | #### 3
 17.20 | ######### 7
 17.77 | ########################## 19
 18.34 | ############################ 21
 18.91 | ############################################## 34
 19.48 | ######################################### 30
 20.05 | ######################################### 30
 20.62 | ################################ 24
 21.19 | ################### 14
 21.75 | ######## 6
 22.32 | ####### 5
 22.89 | ### 2
 23.46 | ### 2
```

**DLYF_3V3** (fall delay): mean 19.68 ns, sigma 1412 ps (7.17%)
```
 15.78 | # 1
 16.41 | ##### 4
 17.05 | ######### 8
 17.69 | ######################## 21
 18.33 | ############################## 26
 18.97 | ############################################## 40
 19.61 | #################################### 31
 20.25 | #################################### 31
 20.88 | ########################## 23
 21.52 | ####### 6
 22.16 | ### 3
 22.80 | ###### 5
 23.44 |  0
 24.08 | # 1
```

**PHI_3V3** (HIGH-pulse width): mean 19.53 ns, sigma 1392 ps (7.13%)
```
 15.93 | #### 3
 16.52 | #### 3
 17.11 | ############## 11
 17.70 | ######################### 20
 18.29 | ################################ 26
 18.88 | ############################################## 37
 19.46 | ############################################# 36
 20.05 | ############################### 25
 20.64 | ######################## 19
 21.23 | ######### 7
 21.82 | ######### 7
 22.41 | #### 3
 22.99 | # 1
 23.58 | ## 2
```

**PLO_3V3** (LOW-pulse width): mean 19.96 ns, sigma 1500 ps (7.52%)
```
 16.37 | ### 3
 16.98 | ####### 6
 17.58 | ############### 13
 18.19 | ############### 13
 18.79 | ########################################## 37
 19.40 | ############################################## 41
 20.00 | ########################### 24
 20.60 | ######################### 22
 21.21 | ######################### 22
 21.81 | ###### 5
 22.42 | ######## 7
 23.02 | #### 4
 23.63 | # 1
 24.23 | ## 2
```

**DLYR_5V0** (rise delay): mean 20.10 ns, sigma 1331 ps (6.62%)
```
 16.49 | # 1
 17.04 | #### 3
 17.59 | ######## 6
 18.14 | ########################## 19
 18.70 | ############################## 22
 19.25 | ############################################## 34
 19.80 | ########################################### 32
 20.35 | ######################################### 30
 20.90 | ############################### 23
 21.45 | #################### 15
 22.00 | ########### 8
 22.55 | #### 3
 23.11 | ### 2
 23.66 | ### 2
```

**DLYF_5V0** (fall delay): mean 19.55 ns, sigma 1313 ps (6.72%)
```
 15.91 | # 1
 16.50 | #### 4
 17.10 | ########## 9
 17.69 | #################### 18
 18.29 | ################################ 29
 18.88 | ############################################## 42
 19.48 | ############################### 28
 20.08 | ################################# 30
 20.67 | ######################### 23
 21.27 | ######## 7
 21.86 | #### 4
 22.46 | #### 4
 23.05 |  0
 23.65 | # 1
```

**PHI_5V0** (HIGH-pulse width): mean 19.84 ns, sigma 1338 ps (6.74%)
```
 16.43 | #### 3
 16.99 | ##### 4
 17.56 | ############### 12
 18.12 | ######################## 19
 18.69 | ################################### 28
 19.26 | ############################################## 37
 19.82 | ############################################ 35
 20.39 | ############################# 23
 20.95 | ######################### 20
 21.52 | ########### 9
 22.09 | ##### 4
 22.65 | #### 3
 23.22 | ## 2
 23.78 | # 1
```

**PLO_5V0** (LOW-pulse width): mean 19.77 ns, sigma 1388 ps (7.02%)
```
 16.42 | #### 3
 16.97 | ####### 6
 17.53 | ################ 13
 18.09 | ############### 12
 18.64 | ############################################## 37
 19.20 | ############################################ 35
 19.75 | ##################################### 30
 20.31 | ########################### 22
 20.87 | ########################## 21
 21.42 | ########### 9
 21.98 | ####### 6
 22.53 | #### 3
 23.09 | # 1
 23.64 | ## 2
```

## 7. Observations

- **MC spread is set by the RC, die to die**: 1-sigma on the delay/width is 6.6-8.2% of the mean across the 12 edge-asymmetric cells (the two-sided DLY family is in section 8). The timing is an RC product, and the per-die process terms dominate: RPOLY_HI sheet 6.7% (20% 3-sigma), MIM density 4.0% (12% 3-sigma) and the poly CD on the 0.26 um effective resistor width 1.3% give sigma(RC) ~ 7.9% by root-sum-square. Local mismatch of R and C at these sizes is ~0.2% and ~0.1%; the Schmitt trip adds a little, most at 1.8 V. See docs/stat-model.md sections 2.5-2.8.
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
| DLY_1V8 | 52.66 | 19.30 ns | 18.09 ns | 10 (8 FET + R + C) | 0.72 | 26.3 | 28.7 | **55.8** |
| DLY_3V3 | 54.84 | 19.68 ns | 18.72 ns | 10 (8 FET + R + C) | 1.89 | 27.4 | 28.7 | **58.0** |
| DLY_5V0 | 51.56 | 19.58 ns | 18.93 ns | 10 (8 FET + R + C) | 3.30 | 25.8 | 28.7 | **57.8** |

<sub>One fewer transistor than `DLYR`/`DLYF` (the bypass FET is gone); area is otherwise identical -- still RC-bound at ~55 um^2.</sub>

### 8.2  PVT envelope (both edges, 63 points/cell)

| Cell | edge | nominal | min (corner) | max (corner) | t_rise/fall max |
|---|---|---|---|---|---|
| DLY_1V8 | rise delay | 19.30 ns | 11.35 ns (FF_RC,1.98V,150C) | 33.56 ns (SS_RC,1.62V,-55C) | 1444 ps |
| DLY_1V8 | fall delay | 18.09 ns | 10.54 ns (FF_RC,1.98V,150C) | 30.78 ns (SS_RC,1.62V,-55C) | 1070 ps |
| DLY_3V3 | rise delay | 19.68 ns | 12.46 ns (FF_RC,3.63V,150C) | 30.99 ns (SS_RC,2.97V,-55C) | 1922 ps |
| DLY_3V3 | fall delay | 18.72 ns | 11.85 ns (FF_RC,3.63V,150C) | 28.81 ns (SS_RC,2.97V,-55C) | 1569 ps |
| DLY_5V0 | rise delay | 19.58 ns | 13.12 ns (FF_RC,5.5V,150C) | 33.78 ns (SS_RC,3.2V,-55C) | 4136 ps |
| DLY_5V0 | fall delay | 18.93 ns | 12.75 ns (FF_RC,5.5V,150C) | 32.02 ns (SS_RC,3.2V,-55C) | 3476 ps |

### 8.3  Monte Carlo (TT, process + mismatch, 200 runs)

| Cell | edge | mean | sigma | sigma/mean | min | max | 1%..99% |
|---|---|---|---|---|---|---|---|
| DLY_1V8 | rise delay | 19.37 ns | 1461 ps | 7.54% | 14.95 | 23.39 | 16.51..22.56 |
| DLY_1V8 | fall delay | 18.15 ns | 1402 ps | 7.73% | 14.77 | 23.06 | 15.15..21.72 |
| DLY_3V3 | rise delay | 19.74 ns | 1410 ps | 7.14% | 15.56 | 23.92 | 16.86..23.07 |
| DLY_3V3 | fall delay | 18.77 ns | 1308 ps | 6.97% | 15.39 | 23.35 | 15.89..21.97 |
| DLY_5V0 | rise delay | 19.64 ns | 1326 ps | 6.75% | 15.72 | 23.67 | 16.90..22.81 |
| DLY_5V0 | fall delay | 18.98 ns | 1240 ps | 6.53% | 15.70 | 23.23 | 16.21..21.95 |

### 8.4  Rising-edge delay distribution (Monte Carlo)

**DLY_1V8** (rise delay): mean 19.37 ns, sigma 1461 ps (7.54%)
```
 14.95 | ### 2
 15.55 |  0
 16.16 | ##### 4
 16.76 | ################ 12
 17.36 | ###################### 16
 17.97 | ################################## 25
 18.57 | ######################################### 30
 19.17 | ############################################## 34
 19.77 | ####################################### 29
 20.38 | ################################### 26
 20.98 | ######### 7
 21.58 | ######### 7
 22.19 | ######## 6
 22.79 | ### 2
```

**DLY_3V3** (rise delay): mean 19.74 ns, sigma 1410 ps (7.14%)
```
 15.56 | # 1
 16.16 | # 1
 16.75 | ##### 4
 17.35 | ################# 14
 17.95 | ########################## 21
 18.55 | ############################### 25
 19.14 | ######################################### 33
 19.74 | ############################################## 37
 20.34 | ################################ 26
 20.93 | ###################### 18
 21.53 | ############ 10
 22.13 | ######### 7
 22.72 | ## 2
 23.32 | # 1
```

**DLY_5V0** (rise delay): mean 19.64 ns, sigma 1326 ps (6.75%)
```
 15.72 | # 1
 16.28 | # 1
 16.85 | ###### 5
 17.42 | ################ 13
 17.99 | ########################### 22
 18.56 | ################################ 26
 19.12 | ############################################# 36
 19.69 | ############################################## 37
 20.26 | ############################## 24
 20.83 | ###################### 18
 21.40 | ########## 8
 21.97 | ####### 6
 22.53 | ## 2
 23.10 | # 1
```


## 9. Files

- `char.json` - full numeric results (PVT envelopes, MC stats, raw MC samples). `dp_char.py` - characterization driver for the 12 edge-asymmetric cells; `dp_char_dly.py` - the two-sided DLY driver (merges into `char.json`). `char_report.py` - this report. `decks/pvt_*`, `decks/mc_*` - the generated ngspice decks.
