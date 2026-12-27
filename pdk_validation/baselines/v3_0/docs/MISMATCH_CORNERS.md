# Deterministic mismatch corners: the per-instance knobs

Every PDK device takes per-instance mismatch knobs, all default 0, that place its local-mismatch
terms at a chosen number of σ instead of drawing them. This document covers what the knobs do,
how to build a worst-case mismatch pattern from them, and when that pattern can be trusted. Monte
Carlo and process corners are in `docs/mc-application-note.md` and `docs/corners.md`.

## 1. The knobs

One knob per *independent* mismatch term:

| family | knobs | moves |
|---|---|---|
| BSIM3 MOS | `Z_VT`, `Z_BETA`, `Z_W`, `Z_L` | Vth, current factor (via `mulu0`), width, length |
| VDMOS / LDMOS | `Z_VT` | Vth |
| resistors | `Z_R` | total resistance (body and heads) |
| capacitors | `Z_C` | total capacitance |
| BJT | `Z_VBE`, `Z_BF` | Vbe (as Is), β |
| diodes / Zeners | `Z_IS` | Is |

A knob is in σ units: `Z_VT=+1` puts that device's Vth at +1σ of *its own* mismatch distribution,
`Z_VT=-3` at −3σ. The wrapper scales the knob by the device's 1σ for its geometry, so the same
knob value means more millivolts on a small device than on a large one:

```
.param DVTH_MM={MM_ON*AGAUSS(0, A_VT/sqrt(AUM2), 1) + Z_VT*A_VT/sqrt(AUM2)}     ; AUM2 = W·L·M in µm²
```

The terms are independent — Vth, β, W and L come from different physical causes — so set each
knob on its own evidence; do not move them together by habit. Geometry scaling for every family
(M, NF, NS, AREA) is in `docs/mc-application-note.md` §5.

**Do not combine knobs with `MM_ON=1`.** The two add: a random draw plus a deterministic shift
describes no physical condition. `mc_driver.py` refuses a deck that sets `MM_ON`, and in a mismatch
run refuses an instance that sets its own knobs, because it drives them itself.

## 2. Building a worst case

1. **Find the sensitivities.** Run the deck through
   `python tools/mc_driver.py --deck x.cir --mode sensitivity --out s.json`. For every knob of
   every instance it reports the contribution to each output at ±1σ — its size and its sign — and
   the RSS σ. Doing this by hand (one `.step` per knob) gives the same numbers more slowly.
2. **Choose the pattern.** The sign of each contribution says which way that knob worsens the
   metric. There are two defensible worst cases, and they are different points:
   - **joint kσ**: `Z_j = k·s_j/σ_RSS` for each knob j with contribution s_j. The metric moves by
     exactly k·σ_RSS, and the point has kσ probability. Use this to check a "3σ offset" spec.
   - **per-term kσ**: `Z_j = k·sign(s_j)` on every knob. The metric moves by `k·Σ|s_j|`, which is
     up to √n times more than k·σ_RSS for n terms. This is a bracketing bound, not a probability.
3. **Lock it in the testbench** as fixed knob values on the instances, for fast deterministic
   iteration and CI.
4. **Re-check with Monte Carlo** at milestones: sensitivities are linear, and the pattern is only
   as good as that assumption (§4).

## 3. Patterns

The signs below are the usual answer; step 1 confirms them for your bias point.

**Differential pair, input offset.** The two halves move in opposite directions:

```spice
XM1 d1 g1 s b NMOS5V0 W=100u L=2u Z_VT=+3 Z_BETA=-3
XM2 d2 g2 s b NMOS5V0 W=100u L=2u Z_VT=-3 Z_BETA=+3
```

The Vth part of the input-referred offset is the threshold difference itself:
`ΔVos = 2·3·A_VT/√(W·L)` for this per-term pattern (6σ of one device). The β part converts through
the overdrive: `ΔVos ≈ (Id/gm)·Δβ/β`, so it matters at high overdrive and fades in weak inversion.
`Z_W` and `Z_L` enter like β (through W/L); their coefficients are small next to `A_BETA` at
these sizes, which step 1 will show.

**Current mirror, output error.** Reference and output move opposite ways:

```spice
XMREF c  c 0 b NMOS5V0 W=100u L=2u Z_VT=+3 Z_BETA=-3
XMOUT o  c 0 b NMOS5V0 W=100u L=2u Z_VT=-3 Z_BETA=+3
```

The current error is `ΔI/I ≈ (gm/Id)·ΔVth + Δβ/β`: gm/Id is what turns the threshold difference
into a current error, which is why a mirror biased at low overdrive (high gm/Id) matches worse.

**Cascoded mirror.** Put the pattern on the mirror pair; the cascode pair's mismatch moves the
output current very little, because a cascode raises output impedance rather than setting the
current. Step 1 confirms its contribution is small.

**Stacked devices with a shared gate drive** (headroom or SOA of the top device): all `Z_VT=+3`
maximises the gate drive the chain needs. Every device's sensitivity has the same sign here.

## 4. When the pattern can be trusted

**Joint probability.** Putting many terms at ±3σ simultaneously is far rarer than 3σ: ten terms
each beyond 3σ in the bad direction is about 10⁻²⁹. A circuit that passes such a pattern is
over-bounded — fine for bracketing, meaningless as a yield statement. Two terms at ±2σ each is
already about 5·10⁻⁴; use the joint-kσ pattern (§2) when the spec is probabilistic.

**Linearity.** A ±3σ shift extrapolates the ±1σ sensitivity. For small-signal DC metrics (offset,
gain error, CMRR) that is accurate. For exponential or saturating outputs — subthreshold currents,
a comparator near its threshold, settling, headroom at the edge of saturation — it can be
optimistic or pessimistic. Sensitivity mode reports a `curvature` per knob; when it is a sizeable
fraction of the contribution, check with Monte Carlo. (B8: an NMOS1V8 mirror at 1 nA has MC σ
1.24× its linear RSS.)

**Operating point.** A device's sensitivity can change sign between saturation and triode, or
across a supply ramp. Repeat step 1 at each operating condition in the spec; if the worst pattern
differs between them, keep one pattern per condition.

**Process is a separate axis.** The knobs move local mismatch only. Die-to-die variation comes
from the process corners (`case`, `c_<GROUP>`) or `mc_driver.py --mode process`. Typical practice:
mismatch patterns at typical; process corners with knobs at 0; then the few combinations that are
plausibly marginal (a slow corner with the worst offset pattern, for an offset-critical block).
`mc_driver.py --mode mismatch --at-case 2` runs mismatch Monte Carlo centred on the SS corner.

## 5. Knobs or Monte Carlo

| | mismatch knobs | `mc_driver.py` |
|---|---|---|
| runs | one per pattern (sensitivity mode: 1 + 2 per knob) | N, default 200 |
| reproducible | exactly | exactly, at a stated seed and scheme |
| CI gating | yes | yes at a fixed seed; set thresholds off the sampling noise |
| non-linear effects | extrapolated | sampled |
| unexpected modes | only those you test | found by sampling |
| yield | no | yes |

A common split: knob patterns on every change, Monte Carlo at milestones.

## 6. Implementation

The knob terms are generated by `tools/gen_wrappers.py` from `models/stat_model.json`; every
coefficient in the `.lib` is a 1σ value with AGAUSS scale 1 (`AGAUSS(0, σ, 1)`: the third argument
scales σ, it does not clip). Per family:

- **BSIM3 MOS:** `DVTH_MM`, `DBETA_MM`, `DWREL_MM`, `DLREL_MM`, each `coef/√(W·L·M)`. Vth through
  `delvto`, β through `mulu0`, W and L through the per-finger width and the gate length.
- **VDMOS:** `DVTH_MM = coef/√((W/10 µm)·M)` — a width norm at the 10 µm reference cell, not a
  Pelgrom area (`docs/stat-model.md` §3.2).
- **Resistors:** `RMM = 1 + Z_R·σ_R`, with `σ_R² = (A_RSH² + A_W² + NS·(A_LEND² + σ_HEAD²))/(W·L·M)`,
  applied to the body and the heads together.
- **Capacitors:** `CMM = 1 + Z_C·σ_C`, with `σ_C² = (A_C²/A + A_CPER²/P)/M`; the wrapper solves the
  scale of L and W that realises CMM with the area and perimeter densities.
- **BJT:** `DIS` (on `area`, sign such that +Z_VBE is a higher Vbe) and `DBF` (β through a
  current-controlled source on the base), each `coef/√(AREA·100·M)`.
- **Diodes:** `DIS` on `area`, `coef/√(AREA·100·M)`, with the coefficient `A_VBE/(n·V_T)` from each
  card's own emission coefficient.

## 7. Regression coverage

`pdk_validation/regression/transients/mismatch_corner.cir` puts NMOS5V0 pairs at `Z_VT=±3` and at
`Z_W=±3 Z_L=±3` and checks, on the inner device, that every knob reaches it, that the shifts are
exactly antisymmetric, and that each goes the right way. The magnitudes are checked against
`stat_model.json` by the liveness gate and by acceptance B2–B7 (`docs/acceptance-results.md`).

One caution from that deck: in BSIM3 a `delvto` shift does not move the drain current exactly as
an equal gate-voltage shift would (the mobility-degradation term carries Vth separately), so
`(gm/Id)·ΔVth` under-predicts the current change by about 18 % at Vgs = 2 V on NMOS5V0. Use the
simulated sensitivity, not the hand formula, for a number you will sign off.
