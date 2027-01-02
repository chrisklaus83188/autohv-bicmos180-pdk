# Sizing Guide -- AutoHV BiCMOS180 PDK

**What sizes make sense at uA-level currents and nominal supplies.** MOS rows from the
characterization harness (diode-connected mirror, gm/Id ~ 6); R/C/BJT from the measured
sheet resistance, density, Is and beta and the statistical model's mismatch closed forms
(`models/stat_model.json`). TT / 27 C at class-nominal supply. Nothing in this guide is typed.
MOS sigma(dI/I) is a Monte Carlo of the matched pair at the drawn width (`tools/mc_driver.py`,
mismatch, seed 0, scrambled Sobol, N = 200), so it includes Vth, beta, W and L mismatch. BSIM3 rows are drawn at
**L = 1.0 um (2xLmin-class, analog default)**; VDMOS at the process cell (200 V at L_REF = 8 um).

**How to choose:** MOS -- your device + bias current gives the **mirror** width W (gm/Id ~ 6);
for a gm stage size ~2x narrower (gm/Id 12-16), low-power ~4x wider (>= 20). sigma(dI/I) is the
matched-pair 1-sigma; halve it by 4x-ing area. Resistors default to **RPOLY_HI** (precision poly).
Capacitors: MIM for precision. BJT: AREA sets Vbe.

**Two floors (v2.2-defaults).** Each MOS/passive row carries two size floors: the **fab min**
(smallest buildable -- the [grounded]/[derived] `device_limits.csv` minimum; VDMOS = 3 um
min gate finger, so mirror widths below it are Wmin-clamped and flagged) and the **min sensible
(matched)** floor -- the size at which matched-pair **sigma(dI/I) crosses 20% for MOS**
pairs (at the device's lowest guide current) / **sigma(dR/R), sigma(dC/C) crosses 1% for
passives**. The analog floor is *guidance* (matching), not a hard rule; where it exceeds the fab min
you must size up for matched use, where it is below the fab min the fab floor governs. Full basis:
`docs/geometry-minima.md`.

---

## MOS -- mirror sizing (gm/Id ~ 6)  [21 devices]

W is Wmin-clamped to the fab floor where the gm/Id-6 width falls below it (\*).

| device | supply | fab Wmin (um) | min matched W (sig<20%) | I(lo) W/Vgs/gmId/sig | I(mid) W/Vgs/gmId/sig | I(hi) W/Vgs/gmId/sig |
|---|---|---|---|---|---|---|
| NDMOS20V | 10.0V | 3 | 2.86 | 10uA: 3.0um \* / 1.308 / 6.37 / 19.52% | 100uA: 10.3um / 1.326 / 6.07 / 6.29% | 1000uA: 106.2um / 1.32 / 6.16 / 1.99% |
| NDMOS40V | 10.0V | 3 | 2.97 | 10uA: 3.0um \* / 1.369 / 6.4 / 19.89% | 100uA: 10.3um / 1.387 / 6.09 / 6.26% | 1000uA: 106.2um / 1.381 / 6.18 / 1.99% |
| NDMOS60V | 10.0V | 3 | 3.05 | 10uA: 3.0um \* / 1.43 / 6.42 / 20.18% | 100uA: 10.3um / 1.449 / 6.12 / 6.22% | 1000uA: 106.2um / 1.443 / 6.21 / 1.97% |
| NDMOS80V | 10.0V | 3 | 3.06 | 10uA: 3.0um \* / 1.495 / 6.43 / 20.19% | 100uA: 10.3um / 1.516 / 6.12 / 6.05% | 1000uA: 106.2um / 1.51 / 6.21 / 1.92% |
| NDMOS120V | 10.0V | 3 | 2.84 | 10uA: 3.0um \* / 1.573 / 6.46 / 19.47% | 100uA: 10.3um / 1.597 / 6.16 / 5.57% | 1000uA: 106.2um / 1.59 / 6.25 / 1.77% |
| NDMOS200V | 10.0V | 3 | 2.83 | 10uA: 3.0um \* / 1.656 / 6.47 / 19.44% | 100uA: 10.3um / 1.684 / 6.17 / 5.32% | 1000uA: 106.2um / 1.675 / 6.26 / 1.69% |
| PDMOS20V | 10.0V | 3 | 1.12 | 10uA: 3.0um \* / 1.384 / 5.71 / 12.2% | 100uA: 29.1um / 1.379 / 5.8 / 3.85% | 1000uA: 299.5um / 1.374 / 5.89 / 1.22% |
| PDMOS40V | 10.0V | 3 | 1.22 | 10uA: 3.0um \* / 1.437 / 5.74 / 12.77% | 100uA: 29.1um / 1.431 / 5.83 / 4.03% | 1000uA: 299.5um / 1.426 / 5.92 / 1.27% |
| PDMOS60V | 10.0V | 3 | 1.05 | 10uA: 3.0um \* / 1.513 / 5.77 / 11.84% | 100uA: 29.1um / 1.506 / 5.86 / 3.72% | 1000uA: 299.5um / 1.5 / 5.94 / 1.18% |
| PDMOS80V | 10.0V | 3 | 1.0 | 10uA: 3.0um \* / 1.58 / 5.78 / 11.53% | 100uA: 29.1um / 1.573 / 5.87 / 3.62% | 1000uA: 299.5um / 1.567 / 5.95 / 1.15% |
| PDMOS120V | 10.0V | 3 | 0.84 | 10uA: 3.0um \* / 1.662 / 5.81 / 10.61% | 100uA: 29.1um / 1.655 / 5.9 / 3.32% | 1000uA: 299.5um / 1.647 / 5.99 / 1.06% |
| PDMOS200V | 10.0V | 3 | 0.74 | 10uA: 3.0um \* / 1.766 / 5.83 / 9.95% | 100uA: 29.1um / 1.757 / 5.92 / 3.11% | 1000uA: 299.5um / 1.749 / 6.0 / 0.99% |
| NMOS1V8 | 1.8V | 0.22 | 0.2 | 1uA: 1.0um / 0.615 / 17.08 / 8.87% | 10uA: 1.1um / 0.826 / 6.02 / 3.64% | 100uA: 10.3um / 0.836 / 5.71 / 1.17% |
| PMOS1V8 | 1.8V | 0.22 | 0.1 | 1uA: 1.0um / 0.749 / 10.26 / 6.15% | 10uA: 3.7um / 0.874 / 5.9 / 2.16% | 100uA: 37.7um / 0.867 / 6.02 / 0.68% |
| NMOS3V3 | 3.3V | 0.3 | 0.2 | 1uA: 1.0um / 0.858 / 13.1 / 8.76% | 10uA: 2.2um / 1.027 / 5.89 / 3.08% | 100uA: 22.4um / 1.016 / 6.04 / 0.98% |
| PMOS3V3 | 3.3V | 0.3 | 0.09 | 1uA: 1.0um / 1.058 / 7.44 / 5.88% | 10uA: 6.1um / 1.125 / 5.64 / 1.94% | 100uA: 63.2um / 1.117 / 5.76 / 0.61% |
| NMOS5V0 | 5.0V | 0.4 | 0.26 | 1uA: 1.0um / 1.168 / 8.85 / 10.0% | 10uA: 4.7um / 1.259 / 5.79 / 3.21% | 100uA: 48.8um / 1.25 / 5.92 / 1.02% |
| PMOS5V0 | 5.0V | 0.4 | 0.14 | 1uA: 1.3um / 1.382 / 5.6 / 6.46% | 10uA: 13.4um / 1.361 / 5.8 / 2.07% | 100uA: 137.6um / 1.354 / 5.92 / 0.66% |
| NMOS12V | 12.0V | 0.22 | 0.49 | 1uA: 3.7um / 1.709 / 5.8 / 7.36% | 10uA: 37.7um / 1.691 / 5.91 / 2.33% | 100uA: 388.1um / 1.685 / 5.99 / 0.73% |
| PMOS12V | 12.0V | 0.22 | 0.57 | 1uA: 8.0um / 1.935 / 5.62 / 5.35% | 10uA: 106.2um / 1.88 / 6.39 / 1.63% | 100uA: 844.6um / 1.917 / 5.79 / 0.53% |

### DNMOS20V (depletion) -- Vgs=0 self-biased current source
Idss = **118.439 uA/um** at Vgs=0. Not a mirror-Vov device; size for self-biased duty:

| target I | W (Vgs=0) | sigma(dI/I) | note |
|---|---|---|---|
| 1 uA | 3.0 um | 2.09% | W<3um: clamp to fab floor 3um + source-degen R to trim Idss to target |
| 10 uA | 3.0 um | 2.09% | W<3um: clamp to fab floor 3um + source-degen R to trim Idss to target |
| 100 uA | 3.0 um | 2.09% | W<3um: clamp to fab floor 3um + source-degen R to trim Idss to target |

## Resistors -- default RPOLY_HI (precision poly)

| target | layer | squares | area (um2) | min area (sig<1%) | sigma(dR/R) | tc1 (ppm/C) | drift -40..150C | area-saving alt |
|---|---|---|---|---|---|---|---|---|
| 1000 Ohm | **RPOLY_HI** | 0.8 | 3.0 | 1.13 | 0.58% | -1342 | -25.5% | RNWELL 0.6sq (WARN: 81.26% drift, structural VCR -- off signal only) |
| 10000 Ohm | **RPOLY_HI** | 8.3 | 33.0 | 1.13 | 0.18% | -1342 | -25.5% | RNWELL 5.5sq (WARN: 81.26% drift, structural VCR -- off signal only) |
| 100000 Ohm | **RPOLY_HI** | 83.2 | 333.0 | 1.13 | 0.06% | -1342 | -25.5% | RNWELL 55.5sq (WARN: 81.26% drift, structural VCR -- off signal only) |
| 1e+06 Ohm | **RPOLY_HI** | 832.3 | 3329.0 | 1.13 | 0.02% | -1342 | -25.5% | RNWELL 554.7sq (WARN: 81.26% drift, structural VCR -- off signal only) |

## Capacitors

| target | layer | area (um2) | side (um) | min area (sig<1%) | sigma(dC/C) | matching bits | fringe share |
|---|---|---|---|---|---|---|---|
| 0.1pF | CMIM_HI | 49.9 | 7.1 | 0.23 | 0.073% | 8.6 | 1.83% |
| 1pF | CMIM_HI | 499.3 | 22.3 | 0.23 | 0.026% | 10.1 | 0.59% |
| 10pF | CMIM_HI | 4993.3 | 70.7 | 0.23 | 0.011% | 11.3 | 0.19% |

### Fringe share at minimum geometry

Capacitance is `cj*area + cjsw*perimeter`, with the outline fringe derived from the dielectric (`cjsw = eps0*di` = 0.0664 fF/um, the same for every type). The perimeter term does not scale with area, so **C/area is not constant** and the fringe dominates at small plates. At the minimum legal geometry (2 x 2 um):

| layer | density (fF/um2) | fringe share at min geometry |
|---|---|---|
| CMIM_HI | 2.0027 | 6.2% |
| CMIM_STD | 1.0027 | 11.7% |
| CMOM | 0.3527 | 27.4% |
| CFRINGE | 0.1827 | 42.1% |

**Do not instantiate a matching-critical capacitor at minimum geometry.** That is physics, not a modelling artefact: a 2 um plate over a ~370 nm effective dielectric is necessarily fringe-dominated, and the fringe matches worse than the plate. Size from the table above, which picks area for the target sigma.

## BJT -- AREA per decade of Ic

| device | 10uA Vbe/beta | 100uA Vbe/beta | 1mA Vbe/beta | pair sig(dVbe) | eff fT |
|---|---|---|---|---|---|
| NPN_LV | 0.637/113 | 0.696/113 | 0.756/113 | 0.14 mV | ~1 GHz-class |
| PNP_LAT | 0.601/31 | 0.66/31 | 0.72/31 | 0.14 mV | ~1 GHz-class |
| NPN_HV | 0.678/62 | 0.738/62 | 0.797/62 | 0.14 mV | ~1 GHz-class |
| PNP_HV | 0.655/16 | 0.714/16 | 0.774/16 | 0.14 mV | ~1 GHz-class |

---

*Machine-readable: `docs/sizing-guide.json` (v6.0-v3-stats). Regenerate: `sizing_guide.py {vdmos,bsim}` then `gen_sizing_docs.py`.*
