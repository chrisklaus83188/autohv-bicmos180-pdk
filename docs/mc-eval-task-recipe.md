# Writing a statistical spec into an evaluation task

For authors of design tasks built on this PDK: how to turn a statistical requirement into a check
that a solution can be graded against, reproducibly and without grading noise. How to run the
tools themselves is in `docs/mc-application-note.md`.

## 1. Pick the spec type first

Every statistical requirement is one of three types, and each has one correct tool. Mixing them
— grading a corner spec with a random MC, or a yield spec with corners — is how a correct design
fails a task, or a wrong one passes.

| spec type | reads like | grade with | deterministic? |
|---|---|---|---|
| **corner** | "meets X at all process corners", "worst case over FF/SS/FS/SF" | `corner_sweep.py --preset <list>`, or `--exhaustive` for "any combination of device groups" | yes |
| **σ** | "offset σ ≤ 2 mV", "gain mismatch 3σ < 0.5 %" | `mc_driver.py --mode sensitivity` (RSS), checked against a fixed-seed MC if the output is non-linear | yes |
| **yield** | "≥ 99 % of parts meet X", "fraction within limits" | `mc_driver.py --mode mismatch\|process\|both --spec NAME:LO:HI`, fixed seed | yes, at a fixed seed |

- **Corner specs.** Name the presets (`case 1–4` for the classic FF/SS/FS/SF; 13–16 are the
  pessimistic multi-module sign-off corners) or say "exhaustive over the device groups used".
  A preset puts every variable at its own 3σ, so a corner spec is stricter than "3σ of the
  output" — set its limits knowing that (`docs/corners.md`).
- **σ specs.** Sensitivity mode is exact and noise-free for a near-linear output. Check the
  reference design's `curvature` column against its `sigma` column; if curvature is a sizeable
  fraction, grade with a sampled σ at a stated seed instead and widen the threshold for its
  sampling uncertainty (§3).
- **Yield specs.** The grader's yield is a binomial estimate from N samples. Do not write a
  yield requirement N cannot resolve: 200 samples cannot distinguish 99.9 % from 100 %.

## 2. Disclose the statistical conditions

The task statement (or its grader configuration, which the solver may read) states:

- tool and mode, and for sampled modes **seed, scheme and N** (defaults: seed 0, `sobol`, 200);
- the corner (`--at-case`/`--at-groups`) if the MC is centred off typical;
- the analysis and the exact measure (`*@probe` expression or `.meas` card);
- temperature and supply.

With those fixed, the grader's number is a pure function of the netlist: a repeat run is
byte-identical, so a solution cannot pass or fail on luck.

## 3. Keep thresholds off the noise floor

A threshold that sits where sampling noise decides the verdict grades the seed, not the design.

- **Sampled σ** at N = 200 is uncertain by roughly ±5 % (1σ) under iid draws, less under Sobol
  for smooth outputs. A σ threshold should sit at least 10–15 % away from the reference design's
  value — or grade the σ from sensitivity mode, which has no sampling noise.
- **Yield** at N = 200: one sample is 0.5 %. Thresholds such as "≥ 95 %" are resolvable; "≥ 99.5 %"
  is one sample's worth and is not.
- **Corner and sensitivity results** are deterministic; their margin only needs to cover
  simulator tolerance (keep it above ~0.1 % relative, or above `reltol` on the measure).
- Run the reference solution and at least one deliberately weakened variant (a device made
  smaller, a margin removed) and confirm the threshold separates them with room to spare.

## 4. What to withhold from the solver

The solver gets the PDK, the tools, and these notes. Withhold anything that hands over the
answer rather than the method:

- `docs/sizing-guide.md` / `.json` and the characterization reports
  (`MIRROR_CHAR.md`, comparator and delay reports) when the task is about sizing — they tabulate
  σ against geometry for the canonical circuits;
- the reference design's netlist and its sensitivity breakdown;
- the grader's weakened variants.

## 5. A worked mapping

"The current mirror's output must match its reference within 1 % (3σ) at typical, and stay
within 5 % of 10 µA at every classic corner."

1. Matching is a **σ spec**: grade `mc_driver.py --mode sensitivity` on `abs(i(Vout))`, pass if
   `3·sigma_rss/nominal ≤ 1 %`. A mirror in strong inversion is near-linear (B8 measured
   MC/RSS = 1.01 on one), so the RSS is the right grader; confirm on the reference design that
   curvature is small.
2. The corner clause is a **corner spec**: grade `corner_sweep.py --preset 1-4` on the same
   probe, pass if every run's value is within 10 µA ± 5 %.
3. Disclose: both tools, the probe, `case` list, 27 °C, the supply. No seed is needed — neither
   check samples.
