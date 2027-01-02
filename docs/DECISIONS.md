# Decisions log (v3.0-stats program)

From 2026-12-21 the program runs in a single working session. Rulings no longer arrive as
relayed handoff documents; engineering calls are made in the session, recorded here with their
basis, and listed in `CHANGELOG.md`. Calls that change scope or what the PDK claims to model are
put to Chris first and marked **(Chris)**.

Each entry: the decision, the evidence, and what it replaces. Newest first.

---

## D-2027-01-02-3 — Layout program: open-source flow, bulk DTI, 3LM + thick Cu RDL, explicit substrate/tub pins (Chris)

Chris opened a layout track: "design needs to consider the layout too, and what's realistic
and what's not." His rulings:

- **Tools: open source.** KLayout (layout, DRC, LVS, p-cells); Magic and Netgen (extraction,
  second LVS); xschem (schematics; the PDK already ships symbols); FasterCap (3-D field
  solver, to calibrate HV-to-LV coupling capacitance); ngspice (simulation).
- **Isolation: bulk silicon with deep-trench isolation** for AutoHV, as in Chris's automotive
  work. A junction-isolated variant comes later, as a separate process option. SOI is a
  different PDK, recorded in `docs/backlog/FUTURE_soi_pdk.md` and out of scope here.
- **Metal: three AlCu layers plus a thick Cu RDL.** Chris doesn't recall the real thicknesses,
  so conventional values are used (`docs/layout/process-stack.md`).
- **Terminals: every device carries explicit substrate (and tub, where it is not hard-wired)
  pins, in every isolation variant**, so one schematic netlists into either process. Chris:
  "it's better to just have more details ... be explicit across everything."

**Reuse, as stated to Chris.**
- A metal option is a back-end change: layer map, metal rules, extraction tech, via stacks,
  pad/RDL and EM rules. Reuse is about 90–95 %. The device models exclude metal; MIM/MOM
  density and power-device metal Ron come from extraction.
- Junction isolation reuses most of the intrinsic device physics (about 70–80 %) and most of
  the tooling (about 90 %). It needs new wrappers with tub/substrate parasitics (substrate
  PNP, lateral NPN, substrate injection, voltage-dependent tub capacitance) and new
  voltage-scaled spacing rules. Rules, p-cells and LVS reuse about 40–50 %.

**Not yet decided:** the pin migration. Adding pins changes every wrapper's interface, and
therefore every committed deck and xschem symbol. That is put to Chris before any wrapper
changes.

---

## D-2027-01-02-1 — Overstress / SOA checker, `tools/soa_check.py` (Chris)

Chris asked for an overstress check ("the overstress/SOA checker"). ngspice has no SOA flow,
and `pdk_validation/device_limits.csv` (v2 schema) was read by nothing.

**What it does.** The checker runs a deck, or reads a raw file, and compares every PDK
instance's terminal-pair voltages with the device's limits over the whole analysis. That
includes instances inside the deck's own subcircuits, expanded to ngspice's hierarchical
node names. The rules are in the tool's docstring:
- **ERROR:** the abs-max window is exceeded at any time point, or Tj is outside its range.
- **WARN:** the dc-max window is exceeded for more than 100 ns of continuous time, or at
  all in a DC or OP analysis.
- **Per-device-class pairs:**
  - MOS gate oxide checks Vgs, Vgd and Vgb.
  - VDMOS checks Vds with a 1.0 V body-diode allowance, plus Vgs and Vgd.
  - BJT checks Vce, Vcb and reverse Vbe.
  - Diode checks Vr; a zener sitting in breakdown is a NOTE.
  - R/C checks Vop and Vabs.

Currents are not checked yet. The exit code is the ERROR count. `--selftest` covers the
pass, gate-oxide and Vds/Vgd cases.

**Sanity checks done while building it.**
- Two of my self-test expectations were wrong; the tool was right: an 8 V gate fails
  NMOS5V0 Vgs and Vgb plus NDMOS200V Vgs (3 errors), and 240 V fails Vds and Vgd (2).
- The first VDMOS Vgd rule flagged a normally-on NDMOS (Vgd = −5 V). Vgd's negative side is
  now the gate-oxide window, because the gate can legitimately sit above the drain.
- AC-only and `$`-loop decks fall back to `.op`, with a printed note.

**Result over the 276 committed circuit decks.** Only the two level-shifter decks report
errors: `tb_levelshifter.cir` has 88 and its op deck 52. Everything else is clean. The 33
comparator decks with HYSK=0 note a node that is absent from the raw file; that is the
disabled hysteresis branch, checked, and not a gap. What the level shifter shows, reported
as observations, not changes:
- 5 V devices in the 12 V BOOT–SW domain: the buffers see 12 V Vds and Vgs, and the latch
  devices up to about 23 V.
- The VDD = 5 V delay cell receives S5/S6 inputs at about 16–23 V.
- NDMOS200V Vgs reaches −18 V and PDMOS200V −12 V, against ±7 V.

---

## D-2027-01-01-1 — Thick-oxide A_VT rule (5 V 8.0, 12 V 21.3 mV·µm); VDMOS cjo derived per cell; VDMOS gate-cap anchors at 11 nm (Chris)

Chris accepted the three recommendations on the open statistics and DMOS-capacitance
questions ("1-3 sound good to me, please do them"). Working them through changed two of
them, as recorded here.

**1a. Thick-oxide A_VT: one rule for the 5 V and 12 V oxides.** `models/stat_model.json`
`local_mismatch`. A_VT = √(A_RDF² + (c_ox·t_ox)²). A_RDF is the existing random-dopant
derivation (f_RDF = 0.30), kept in each entry as `rdf_derived`. The second term is
oxide/interface charge, which grows with t_ox and is not in the fixed-f_RDF form.
- c_ox = 0.4851 mV·µm/nm, calibrated once: NMOS5V0 = 8.0 mV·µm. Measured 0.18 µm thick-oxide
  single-device data read about 8–10 (D-2026-12-28-2). The origin mirror's σ/µ had landed at
  2.48 % against a pre-registered 4.3–5.0 %, and that drop traces to this coefficient.
- Results (mV·µm): NMOS5V0 5.96 → 8.00; PMOS5V0 6.41 → 8.34; NMOS12V 15.02 → 21.26;
  PMOS12V 15.84 → 21.84.
- Cross-check: the 1 mV·µm-per-nm pair rule, converted to single-device (÷√2), gives 7.8 at
  11 nm and 21.9 at 31 nm.
- PMOS5V0 was briefly 8.6 by NMOS-ratio scaling. It is now on the rule, as Chris asked for
  the 12 V to be consistent with the 5 V.
- Not applied to the thin oxides (1.8 V, 3.3 V): the literature check puts them inside the
  published range. The same rule would give 4.01/4.20 (1.8 V) and 5.57/5.82 (3.3 V), +17 to
  +24 %. Reported to Chris.

**1b. Global σ(VTH) widened 1.5× on all 21 VTH variables (Chris, 2027-01-02).** I had first
recommended widening σ so the FF/SS corners land near 4σ. That premise was wrong, and the
question went back to Chris.
- The FF/SS presets are box corners: every variable sits at 3σ at once. For one device's
  Idsat that is 3·Σ|g|/‖g‖ σ, 5–7σ for 4–6 levers, and B9 confirms this within ±15 %. So the
  distance comes from how the corners are built, and widening σ widens the corners too.
- The basis that remains: our FF/SS VTH windows were ±55–88 mV against published 0.18 µm
  windows of ±100–130 mV. Chris chose 1.5×, which keeps D-2026-12-22-9's corner construction.
- `sigma` and `sigma_3` are ×1.5. The physics value is kept as `sigma_derived`, and each entry
  records the reason in `sigma_scale`.
- MOS and VDMOS are widened together because they share the Q_f + channel-charge
  construction.
- `corners.json` is unchanged: the corners are stored in σ units and widen through σ.
- Measured FF/SS windows after the change (constant current, 100 nA·W/L, V_DS 0.1 V):
  - NMOS1V8: −82/+81 mV (L 0.18 µm), −71/+71 mV (10 µm).
  - PMOS1V8: ±89 mV (0.18 µm).
  - NMOS5V0: ±113 mV (0.5 µm), ±110 mV (10 µm).
  - NMOS12V: −280/+283 mV (2 µm).
- The 12 V window is the widest. Its private VTH term is already 43 mV (1σ) before the
  widening; no published 12 V window was found to compare it against.

**2. VDMOS `cgdmin`: anchor amended (P4-2), card unchanged.** The recommendation was to move
the cards to the field-plate basis. They are already on it: `cgdmin` = `cgdmax`/4 on all 13
cards.
- The anchor's 2.9 fF came from an assumed 30 nm gate oxide (audit §2.4, "tox 20–50 nm").
  The 5 V gate oxide was ruled 11 nm in Z2.
- At ε_ox/11 nm = 3.1391 fF/µm² the anchor's own formulas give `cgs` 28.25, `cgdmax` 31.39
  and `cgdmin` 7.85 fF. The cards hold these to four digits.
- All three anchors were amended; the ±3× band is kept for the geometry assumptions. Card and
  anchor now share one derivation, so the row checks consistency, not independent physics.

**3. VDMOS `cjo` derived per W_REF cell.** The hand ladder fell 140 → 18 fF from 20 to 200 V.
Each card is now C = W_REF·pitch·√(qε_si·N_d/(2·V_bi)), with:
- N_d = 1e17·(20/BV) cm⁻³ (RESURF), the card's TT BV, V_bi = 0.7 V;
- the pitch ladder of audit §2.2: 5/7/9/11/15/22 µm.

The new values run 49.3–71.6 fF: NDMOS20V 140 → 49.8, NDMOS200V 22 → 71.6, PDMOS200V
18 → 70.8. They reproduce the anchors to 0.3 %. Same caveat as item 2: it is the anchor's
formula. The independent content is the pitch ladder and the RESURF doping, which is why the
band stays ±3×.

**Result.** Scorecard: 339 pass, 60 warn, **0 hard-fail** (was 5). The measured `cjo` at 0.1 V
reverse bias reads 46.9–67.5 fF. The 200 V level shifter converges and switches: set 35 → 45 ns,
reset 22 → 26 ns, from the 3× larger drain junction capacitance on the 200 V devices.

**Regeneration.** `tools/regenerate_all.py` ran 45/45 steps with rc 0, and the B12 manifest
was rewritten. `scan_results.py` found 10 findings: 10 accepted, 0 new, 0 stale. Scorecard: 340
pass, 59 warn, 0 hard-fail. What moved against fd440d2, and why:
- **Mismatch (A_VT, item 1a).**
  - The 5 V comparators' offset σ rose 31–32 %, against a 34 % rise in A_VT. For example,
    general_purpose `nin_gp` went 2.32 → 3.05 mV, `pin_gp` 2.89 → 3.79, and `rail_to_rail_5v0`
    `gp` 2.29 → 3.01.
  - The mirror MC clouds widened on 5 V/12 V devices only.
  - 1.8/3.3 V MC figures are unchanged. Nominal delays and gain are unchanged (TT, same
    draws).
- **Global σ ×1.5 (item 1b).** Every PVT window widens because the FF/SS box corners scale
  with σ:
  - async V_M 45–56 % → 44–57 % of Vdd;
  - the slowest async edge 581/1049/2538 → 590/1063/2584 ps;
  - comparator saturation margins and ICMR move slightly (e.g. the 3.2 V worst case
    2.70 → 2.53, still > 1.4);
  - the TG PVT and limits tables, and the delay_pulse PVT characterization, move for the same
    reason.
- **VDMOS cjo (item 3).** The 200 V level shifter's set delay went 35 → 45 ns and its reset
  delay 22 → 26 ns: the cjo ladder now grows with BV instead of shrinking. The latch still
  powers up reset.
- **Anchors (item 2)** moved no simulated number. They change only the scorecard rows.

**Corner directions re-measured.** The first acceptance run after the regen failed B11
liveness L3 (driver = JSON): `models/stat_directions.json` held per-σ gradients measured
before σ(VTH) ×1.5, and these disagreed with the driver by up to 9.4e-3 per σ (PMOS1V8;
limit 2e-6). `tools/measure_stat_directions.py` was re-run (40/40 groups, 2 min 42 s), and
`tools/build_corners.py` was rebuilt. Now the worst |dg| is 1.7e-11.
- As expected, VTH's share of each 3σ direction grew. NMOS5V0 went −0.94 → −1.33,
  PMOS1V8 +1.29 → +1.74 and NDMOS200V −0.32 → −0.47. The other components shrank, so the
  direction length stays at 3. PNP_LAT and the passives did not move.
- Only the informational `z_direction`/`excluded` fields of `corners.json` changed. The preset
  z-vectors are ±3 per variable (ruling Q1) and were not touched. `gen_models --check` still
  passes, so no simulated number depends on this and the regeneration above stands.
- `measure_stat_directions.py` is not part of `regenerate_all.py`. That gap is how this went
  stale. Recommendation: rerun it, or at least run liveness, whenever `stat_model.json` σ
  values change.

---

## D-2026-12-28-2 — How we know the PDK stays good: results scan and a monthly audit (Chris)

Chris asked how we would know the work is good enough, since the Monte Carlo problem was
found only by running simulations. He adopted three of five proposed steps: settle the
scorecard hard-fails (D-2026-12-28-1), check the statistics against published values, and
scan results for warning signs automatically. There is no Cadence license, so the
reference-simulator comparison is out. He asked for a regular, roughly monthly audit.

**The limit, stated.** The PDK is derived from physics and other processes, not fitted to
silicon. Every check here tests it against physics, published ranges and itself; none can
show it matches a fab.

**Results scan, `tools/scan_results.py`.** It mechanises what found the last two problems by
eye (the 48 pA cascode mirror; the comparator bias pin at −8 V).
- Layer 1, no simulator, seconds. It reads every committed results JSON and flags:
  non-finite values; recorded errors and solver-failure text; PVT summaries with
  n < n_total; level metrics more than 100× from their PVT-group median; impossible
  voltages; and stale `model_tag`s.
- Layer 2 (`--ops`, `--pvt`). It re-runs every committed testbench deck as an operating
  point, at 5 corners × (−40, 27, 150) °C, and flags any node more than 0.3 V outside the
  deck's own source range.
- **Self-test on every run.** The scan must flag the B_100n MIR_CW degenerate solutions in
  the frozen v2.2 mirror results and find nothing in the v3.0 freeze; otherwise it stops.
- **Accepted list.** `pdk_validation/scan/accepted.json` holds every explained finding with
  its reason. The exit code counts only new findings, and the report lists acceptances that
  no longer match anything.

**Monthly audit.** `.github/workflows/regression.yml` also runs at 06:00 UTC on the 1st of
every month. It runs the full B1–B12 acceptance and scan layers 1 and 2 at PVT, on top of the
usual regression suite. Every push runs scan layer 1.
- Unchanged files simulate deterministically. The monthly run therefore catches drift outside
  the repo (numpy/scipy are unpinned and drive the MC draws; the runner image), newly
  committed results, and stale acceptances.
- The model fingerprint (B12) still catches the main risk on every push: a model change
  without regeneration.

**Literature check of the statistical layer (step 3).** Every published A is quoted for a
pair; these comparisons convert to single-device (÷√2).
- **Inside the published range:** A_VT for 1.8 V (3.44/3.66 mV·µm) and 3.3 V; MIM
  matching; BJT β matching.
- **Conservative:** A_β 1.5 %·µm (0.18 µm data: ≤0.5–1.3); NPN Is matching (about 2–3×
  good BiCMOS); MOM matching.
- **Possibly optimistic: 5 V A_VT 5.96 mV·µm.** It is consistent with the reference-process
  cross-check of P3-5 (5.1), but measured 0.18 µm thick-oxide data (GF180 6 V) read about
  8–10. Reported, not changed.
- **Possibly optimistic: global σ(VTH).** The values are 10.3 mV (1.8 V) and 16.5 mV (5 V).
  Published 0.18 µm corner windows are ±100–130 mV; if those are ±3σ, the published σ is
  33–43 mV. The windows are spec limits and the sources do not say 3σ. Put to Chris.
- **No numeric literature source:** LDMOS matching (the reference cross-check P3-5 gives
  about 20 mV·µm), and well/diffusion resistor matching.

---

## D-2026-12-28-1 — Scorecard hard-fails 24 → 5: NQS off, BJT avalanche rebuilt, zener C per cell; harness bugs fixed

Step 1 of D-2026-12-28-2: every characterization hard-fail was triaged to a model defect, a
harness defect, or a wrong anchor. Chris's rulings: "Im fine with your recommendations".

**Model changes (templates and generators; the .lib/.inc regenerated):**
- **BSIM3 `nqsmod=1` → `0`, all 8 MOS cards.** ngspice-45's BSIM3 NQS ignores `elm` and rolls
  Cgg off about 100× below the channel's distributed-RC frequency.
  - PMOS12V 10/10 µm Cgg: 1.142 fF/µm² flat to 100 kHz, then 1.007 at 1 MHz and 0.084 at 10 MHz.
  - A 20-segment quasi-static channel (no NQS model) stays flat to about 30 MHz. g_ds gives
    τ = 6.0 ns and RC/12 ≈ 300 MHz. `elm` 0.5/5/50 gave identical curves.
  - Item #2 (2026-05-30) introduced it. It made long-channel and fast-edge circuits
    optimistic. Quasi-static charge is the textbook default at these geometries.
- **BJT avalanche, `tools/gen_wrappers.py`.** The old wrapper sensed a current that included
  its own avalanche current. The loop ran away at M = 2, so every device broke down at
  0.841·BVCBO. Both PNPs injected current in the NPN direction, so they had no breakdown.
  - Now: a sense source `Vq` in series with the intrinsic collector, and a polarity-aware
    Miller term M = 1/(1−(V/BVCBO)^4).
  - Plus a softplus space-charge knee at BVCBO. R_sc = W²/(2·ε·v_sat·A), with W from the
    plane BV law (Sze). R_sc per µm²: NPN_LV 11 490 Ω, PNP_LAT 20 650 Ω, NPN_HV 175 160 Ω,
    PNP_HV 79 060 Ω.
  - Measured BVCBO: 13.86, 44.93, 17.88 and 31.91 V (NPN_LV, NPN_HV, PNP_LAT, PNP_HV), on target.
  - BVCEO, as the sustaining voltage after snapback: 5.18, 16.67, 7.94 and 15.47 V. The implied
    β+1 agrees with the cards: PNP_LAT 26 vs bf 35, PNP_HV 18 vs 18, NPN_HV 53 vs 62–80.
- **Zener `cjo` per 100 µm² cell (D3 AREA=1).** The old values (1.2e-10, 5.5e-11, 2.8e-11 F)
  belong to a discrete packaged part: 360–575× the junction. Now C = A·√(qεN/(2·Vbi)), with N
  from inverting Sze's plane BV law.
  - DZ_5V6: 3.333e-13 F (N = 1e18, tunnelling regime). DZ_12V: 9.556e-14 F (8.55e16).
    DZ_24V: 5.944e-14 F (3.39e16).
  - All five corner values are scaled by the same factor.

**Harness fixes (no model effect):**
- `exp_lib.vclass()` matched the pre-rename voltage suffix. D4 (theta extraction) had failed on
  all 13 devices since the September rename, and no one saw it.
- VDMOS `theta` is scored from D4's isolated copy (rd = rs = 1e-9), not from terminals.
  Terminal theta includes RD/RS, so it was 2–5× the card. With isolation, all 13 devices are
  within 0.3–4.5 % of the card, R² ≈ 1. The terminal value is kept, unscored, as
  `theta_terminal`.
- Zener `bv` is read at the card's I_ZT, not at 1 µA. Now 5.600, 12.000 and 24.000 V.
- Diode and zener C per area divided by 1 µm²; the cell is 100 µm² (D3). It read 100× high.
- BJT BVCEO was interpolated across the snapback jump (8.25 V on NPN_LV). The criterion crossing
  inside a jump is now refused, and the headline is the sustaining voltage.

**Anchor amended (P4-1, `docs/anchor-amendments-reference.md`).** The NMOS12V/PMOS12V `cox`
anchor was (0, 0.95, 0) fF/µm². It could never pass against TOX_50 = 31 nm (1.114). It is now
target 1.1139, range 1.0053–1.1696; the measured values are 1.140 and 1.142.

**Result:** 334 pass, 60 warn, **5 hard-fail**, 0 errors (574 measurements). Smoke 800/800,
corners 76/76, passives 9/9, transients 13/13. The five left are put to Chris; not changed:
- **VDMOS `cgdmin_per_cell` ×4** (DNMOS20V, NDMOS20V, PDMOS20V, PDMOS40V: 8.6–9.4 fF vs hi 8.6).
  - The anchor basis is field-plate oxide (about 2.9 fF). The cards were derived as gate
    Cox·W·0.25 µm, so they were always 2.3–2.7× the anchor; Z2 (998dd0e) scaled them over the
    bound.
  - Physics decides which basis is right. The choice sets the level shifter's high-voltage
    Miller plateau.
- **PDMOS200V `cjo_per_cell`** (16.97 vs lo 20.2). Across the classes, card cjo falls 8×
  (1.4e-13 → 1.8e-14 F). The physics anchor rises 50 → 71 fF, since per-cell C ∝ BV^(1/3).
  This sets Coss on the 200 V devices.

**Regenerated (`tools/regenerate_all.py`, 12-28).** Every mover is a MOS transient or AC
number; no circuit uses BJTs or zeners. DC is unchanged: the mirrors move ≤ 0.5 %, on λ only,
because `nqsmod=0` drops the internal charge node.
- **Comparators:** tpd rises, as expected now that NQS no longer hides gate charge.
  - General-purpose 5 V: tpd up to +29 %.
  - 3.3 V: up to +33 %.
  - 1.8 V: up to +36 %.
  - Rail-to-rail: tpd_lh up to +15 %.
  - The slow, low-current variants move most (e.g. 5 V `results[4]` tpd_hl 63.7 → 89.1 ns).
  - Gain, Iq and the DC-trip offsets are unchanged (≤ 1e-6 dB, 0 µA, ≤ 1e-8 mV).
  - Only the hysteretic variants' offsets move, by ≤ 0.067 mV (e.g. 1.8 V nin_hyst 0.30 → 0.23
    mV). Their offset is the hysteresis centre from a 100 µs transient ramp.
- **Async cells:** trise max up to +41 % (XOR2/XNOR2 at SS, low V, 150 °C); tfall ±4 %. At
  SS 3.2 V 150 °C, XOR2 5 V 10–90 % rise is 1.666 → 2.306 ns (reproduced in isolation).
  - Most of it is earlier 10 % crossing. The 20 ps input edge now couples through the full
    gate-drain charge (10 % at 2.020 ns vs 2.606 ns). The 90 % point moves only 4.271 →
    4.326 ns (+1.3 %).
  - The cell is barely slower; the 10–90 % metric now includes the feedthrough. Reported; the
    measurement definition is the designer's.
- **Delay cells (`char.json`):** delays +0.5 to +1.6 %, edges up to +10 % (1.8 V PHI tf).
  - MC σ of the edges moves by up to ±20 % (3.3 V PLO tf: 6.91 → 5.54 ps; mean unchanged).
  - No statistical variable was added, so the draws are the same and these are model effects.
    With n = 200 the sampling error on σ is about ±5 %.
- **Transmission gates:** on-state C +11.3 % (all sizes), because the inverted channel's
  charge is now fully present.
  - Charge injection at the lowest signal level moves up to +63 % (5 V 10R:
    0.279 → 0.454 pC). At every other level it moves ≤ 4 %.
- **HV level shifter:** the 0 → 200 V ramp now leaves the latch reset, not set. That makes the
  set delay measurable for the first time: 35 ns. Reset delay is 22 ns (was 21).
  - A model detail decides the power-up state, so the design does not determine it. Reported
    to Chris, not changed.
- **Delay-cell voltage ramp, 100 µA (`tb_100u.cir`): window lengthened (Chris).** MIR_CS
  starts 28 ns later: 0.1 V at 132.6 vs 104.6 ns. That is the cascode bias node charging real
  gate capacitance.
  - On the old 200 ns window, reset re-asserted at 181 ns, before the 3 V crossing (208 ns), so
    the `.meas` failed.
  - Chris ruled 400 ns. In `gen_delay_cells.py` TIMING: PW 80 → 280 ns, period 400 → 600 ns,
    tstop 200 → 400 ns. Only `tb_100u.cir` changed; the cell netlists are byte-identical.
  - MIR_CS is now 50.26 V/µs (was 52.72, −4.7 %). MIR_S is 48.66 and MIR_CW is 59.04, both
    unchanged.

**Results scan (D-2026-12-28-2), on these outputs.**
- Layer 1: 10 findings, all accepted.
- Layer 2 `--ops`: clean.
- Layer 2 `--ops --pvt` (270 decks × 15 points): 10 findings, all on the 1.8 V
  general-purpose comparator's `ibn` pin, at the SS/FS/FF points D-2026-12-27-2 found by hand.
  - That is R7's positive control. They are accepted as the known testbench compliance
    artifact.
  - Two scanner bugs were found while running it and fixed: `{VDD}`-style levels went
    unresolved and PULSE times were read as levels; floating sources (BOOT on SW) were not
    added to the range.

---

## D-2026-12-27-2 — B12: every published number regenerated under a model fingerprint; movers attributed

Close-out item B12 of the brief: every published number regenerated, with provenance that
shows it is current.

**Why a fingerprint.** Results files carry `model_tag: v3.0-stats`, but the library changed
six times under that one tag (D-2026-12-26-1 … D-2026-12-27-1). A tag cannot say whether a
number is current.

**Mechanism.**
- `tools/regenerate_all.py` reruns every generator in dependency order: characterization,
  sizing, comparators, mirror, delay/pulse, ramp, async, transmission gates, level shifter,
  then `report_refresh`. After a complete run with every exit code 0, it writes
  `pdk_validation/acceptance/b12_manifest.json`. The manifest holds sha256 hashes of the two
  model files (CRLF folded to LF), a hash of every output, and each step's exit code and
  wall time.
- `pdk_validation/acceptance/b12_published.py` (acceptance B12) fails on any of these:
  - the library changed since the run;
  - an output no longer matches its hash (a hand edit or a partial rerun);
  - a step is missing, out of order or failed;
  - `report_refresh --check` is red.

  A negative control confirms that a perturbed fingerprint is caught. Change a model, and
  B12 stays red until the script is run again.
- **Not rerun, by rule.** Geometry is never re-sized (Chris, 2026-12-24: "resimulate"), so
  `build_designs.py`, `dp_run.py` and `async_run.py` are excluded. The delay/pulse
  `results.json`/`REPORT.md` stay the labelled design-time record; the current numbers are in
  `CHARACTERIZATION.md`. `circuits/mc_mismatch_check/` and `pdk_validation/baselines/` are
  the program's frozen "before" evidence.

**A defect found by the first run.** `characterization/run_all.py` exits with the
scorecard's hard-fail count. That is 24, the same known literature-anchor rows as before, and
it is not a run failure. The step is now split in two:
- `run_all.py --no-score`, which now exits 1 if any module crashed;
- `score.py --exit-zero`, a new flag.

A nonzero exit code now always means a crash.

**Movers against the last committed outputs** (runs of 12-22 to 12-24; models changed since:
D-2026-12-26-1/3/4/5/6, D-2026-12-27-1). Each was attributed by bisecting the library
across those commits on the affected deck:

- **Mirror, B_100n wide-swing cascode at SS −55 °C (4 of 1440 DC sweeps).**
  - The output went from 48 pA, a collapsed state, to 100 nA. The bisection lands on
    `c89a036`, the junction-breakdown B-sources.
  - At these biases the B-sources carry ~0 A (an 8 fA floor at Vout = Vdd). They remove a
    zero-current DC solution of this self-biased cell; they don't change device physics.
  - The other 1436 sweeps agree within 6 ppm. MIRROR_CHAR.md already said this corner
    "holds 1.0000" on v3; the committed data had not.
- **Mirror MC.**
  - `procmm` σ/µ moved by 0.07 points at most; `mismatch` is unchanged.
  - Process statistics changed after the 12-22 run.
- **1.8 V comparators, PMOS-input, 1.62 V: ICMR upper edge 0.74 → 0.78 V.**
  - The NIN/PIN "gap" flag at 1.62 V flipped to False; the two ranges now touch at 0.78 V.
  - Cause: the comparator testbench feeds the bias pin from an ideal 5 µA source through
    the enable series switch `Xser`. At SS −40 °C and 1.62 V, `Xser` has about 0.85 V of
    gate drive and cannot pass 5 µA, so the ideal source drives the pin out of the rails.
  - Before the breakdown model, the pin sat at −11.98 V: 13.6 V across a 1.8 V device, with
    5 µA forced through. It now breaks down at the −40 °C BV, landing at −8.17 V with
    1.59 µA in the junction. The tail then carries 6.45 µA instead of 9.26 µA.
  - **Neither value is physical.** The tolerance tests (reltol to 1e-6, gmin 1e-15) leave
    both unchanged to 6 digits, so this is the testbench, not the solver.
- **Bias-pin compliance scan** (operating point at mid-rail CM, 5 corners × 3 temperatures
  × 3 supplies; pin outside the rails):

  | family | PVT points out of compliance |
  |---|---|
  | 3.3 V | none |
  | 5 V | `pin_gp` 1/45, `pin_fast` 7/45, all at the 3.2 V UVLO supply |
  | 1.8 V | `pin_gp` 6/45 (SS −40 °C at 1.80 V among them), `pin_lp` 1/45, `pin_fast` 16/45 (TT −40 °C at 1.80 V among them), `nin_fast` 2/45 (pin above VDD) |

  ICMR and saturation numbers at those points are testbench artifacts, before and after this
  change. This is reported to Chris as an observation. Nothing in the circuits or
  testbenches was changed (design is his).
- **Delay/pulse MC.**
  - The distributions are unchanged: means within 0.2 %, σ within 4 %.
  - Individual samples moved because the BV statistical variables (`bb11fb2`) extend the
    draw vector, so sample k is a different die.
  - 3.3 V DLYR now completes 200/200 samples (198 before).
  - PVT extremes moved by 2 % at most.
- **Small, not bisected.** Async 5 V OR2/NOR2 Cin +0.36 %; TG charge injection +0.2 %;
  comparator systematic offsets within ±0.03 mV.

**Pre-registered mover (brief §11), measured on the final models.**
- The origin case, an NMOS5V0 4.7/1 µm mirror at 10 µA, now gives σ/µ = 2.48 %. Brief §11
  pre-registered 4.3–5.0 % (v2.2: 4.33 %).
- Cause: A_VT went 11.0 (v2.2) → 6.89 (G1) → 5.96 mV·µm, RDF-derived at f_RDF = 0.30
  (ruling Z1, `db2e2eb`). A_BETA 1.5 %·µm was added.
- Reported, not tuned.

---

## D-2026-12-27-1 — Junction BV from the exact cylindrical edge, not Sze–Gibbons (Chris)

Chris ruled on the side finding of D-2026-12-26-6 §4: switch the junction breakdown
voltages to the exact calculation. He has no gate-grounded BVdss figures, so gate-edge
lowering stays out (D-2026-12-26-6 §4 stands).

**Change** (`gen_wrappers.junction_bv`, `junction_tcbv`, new `_oc_cyl_bv`):
- BV = Sze's plane BV_pp (unchanged, measurement-anchored) × the exact cylinder/plane
  ratio. Both terms of the ratio are Okuto–Crowell ionisation integrals at the card's
  `nsub`: the cylinder of radius r_j = xj (depletion approximation,
  E(r) = qN(r_d² − r²)/(2ε r)) against the plane. The Sze & Gibbons 1966 closed form is
  gone.
- **TCBV now comes from the same cylindrical-edge integral.** The edge is where the
  junction breaks down. Its peak field is higher than a plane junction's, and ionisation
  there depends less on temperature, so TCBV fell by about 40 %. Pairing an exact-edge BV
  with a plane-junction tempco would have been inconsistent.
- R_sc (space-charge resistance), sigma, the corners and the form are unchanged.
- **Numerics:** the cylinder solve was checked three ways.
  - Grid: 8000 against 2000 points agree to 3e-4.
  - Large radius: at r_j = 50 µm the ratio is 0.991, approaching 1.
  - Against the study's independent numpy reference
    (`pdk_validation/gated_diode/cylinder_exact.py`): NMOS5V0 ratio 0.585 vs 0.589, the
    0.7 % gap coming from the grid and ε_Si.

| Card | Sze–Gibbons ratio | Exact ratio | BV 27 °C before → after (V) | TCBV before → after (1/K) | BV −40 / 27 / 150 °C (V) |
|---|---|---|---|---|---|
| NMOS1V8 | 0.482 | 0.614 | 8.05 → 10.27 | 5.52e-4 → 3.10e-4 | 10.04 / 10.24 / 10.61 |
| PMOS1V8 | 0.505 | 0.638 | 7.91 → 9.99 | 5.40e-4 → 3.13e-4 | 9.75 / 9.95 / 10.31 |
| NMOS3V3 | 0.478 | 0.594 | 10.13 → 12.61 | 5.93e-4 → 3.48e-4 | 12.31 / 12.59 / 13.11 |
| PMOS3V3 | 0.514 | 0.632 | 9.81 → 12.08 | 5.75e-4 → 3.53e-4 | 11.78 / 12.05 / 12.55 |
| NMOS5V0 | 0.487 | 0.585 | 13.49 → 16.22 | 6.36e-4 → 3.96e-4 | 15.79 / 16.21 / 16.98 |
| PMOS5V0 | 0.522 | 0.624 | 13.09 → 15.64 | 6.20e-4 → 4.02e-4 | 15.21 / 15.62 / 16.37 |
| NMOS12V | 0.542 | 0.625 | 19.33 → 22.31 | 6.73e-4 → 4.67e-4 | 21.61 / 22.30 / 23.56 |
| PMOS12V | 0.577 | 0.670 | 17.95 → 20.84 | 6.53e-4 → 4.71e-4 | 20.17 / 20.81 / 22.00 |

- The Sze–Gibbons ratios are before/BV_pp. The measured BVs are ngspice at 1 µA, with
  gate, source and bulk grounded, W/L = 10/1 µm.
- ±3σ is unchanged at ×1.051 / ×0.951 (NMOS5V0 17.04 / 15.42 V).
- **Every BV rose by 15–27 %.** The 5 V devices now sit at 16 V. That is above the
  12–14 V usually quoted for 5 V CMOS drains, which reflects that the cards' abrupt
  `nsub`/`xj` junction is an idealisation: real drains are graded and break down at their
  gate edge (D-2026-12-26-6 §4). This value is the exact answer for the junction the
  cards describe, not a claim about silicon.
- The DZ_12V cross-check of D-2026-12-26-6 (+5.9e-4/K) compared a plane-like Zener with
  plane MOS values. The MOS edge values now sit below it, as the higher edge field
  predicts.

**Level shifter** (design unchanged; observations only):

| | −40 °C | 27 °C | 150 °C |
|---|---|---|---|
| Latch low side (DC set/reset) | BOOT − 15.02 V | BOOT − 15.39 V | BOOT − 16.28 V |
| Leg nodes before ON (transient) | 15.6 V | 16.0 V | 16.9 V |

- **Cold is still the least margin, now 3.02 V above the 12 V bootstrap** (was 0.35 V).
- **27 °C:** sets and resets as before (REPORT.md: reset in 21 ns).
- **−40 °C transient:** sets and resets.
- **150 °C transient no longer resets.** The ramp powers the latch up set; OFF leaves
  Q at SW − 4.28 V and OFF_HS low.
  - Under D-2026-12-26-6 it reset.
  - **Ablation** on scratch library copies: restoring only the PMOS5V0 BV (13.09 V)
    restores the reset; restoring only the NMOS5V0 BV changes nothing.
  - **Swept PMOS5V0 BV27:** reset at 13.5 and 14.0 V; no reset at 14.5, 14.87 (case 17)
    and 15.2 V.
  - **Mechanism:** nothing in the circuit limits the latch low side except the PMOS drain
    junction. The cross-coupled PMOS gate drive is therefore BOOT minus that breakdown
    (≈16 V at 150 °C), and the reset leg cannot overpower it hot.
- The 150 °C DC "set" still settles in the reset state (1.07 mA from BOOT), as before.
- **Not modelled:** the PDK has no gate-oxide breakdown or overstress check. The latch
  PMOS gates see ≈15–16 V here, far above a 5 V gate's rating.
- Per the standing rule, these are reported, not designed around.

---

## D-2026-12-26-6 — Junction breakdown: temperature coefficient, statistics and corners; gate-edge lowering studied, not adopted (Chris)

Chris asked for everything D-2026-12-26-5 listed as not modelled: BV temperature
dependence, BV statistics and corners, and gate-edge (gated-diode) lowering on the
thin-oxide devices.

*Superseded in part by D-2026-12-27-1:* the 27 °C BV and the TCBV now both come from the
exact cylindrical edge, so the BV values and tempcos in the table below, and the
level-shifter levels at the end, are historical. The statistics, corners and gate-edge
study stand.

**1. Temperature coefficient.** BV(T) = BV27 · (1 + TCBV · (T − 27 °C)).
- TCBV is computed by `gen_wrappers.py` per card from the Okuto–Crowell (1975) Si
  ionisation coefficients and their temperature terms (a, b, c, d for electrons and holes;
  the COMSOL/Sentaurus default set).
- The plane-junction ionisation integral is solved at the card's `nsub` at −40, 27 and
  150 °C; TCBV is the secant normalised to 27 °C. Only the ratio is taken: the 27 °C BV is
  still the Sze/Sze–Gibbons value.
- It is linear to 0.06 % over −40…150 °C.
- **Cross-check:** this PDK's DZ_12V Zener measures +7.12 mV/°C, i.e. 5.9e-4/K.

| Card | TCBV (1/K) | BV −40 °C | BV 27 °C | BV 150 °C |
|---|---|---|---|---|
| NMOS1V8 | 5.52e-4 | 7.74 | 8.02 | 8.54 |
| PMOS1V8 | 5.40e-4 | | 7.90 | |
| NMOS3V3 | 5.93e-4 | | 10.16 | |
| PMOS3V3 | 5.75e-4 | | 9.80 | |
| NMOS5V0 | 6.36e-4 | 12.91 | 13.48 | 14.51 |
| PMOS5V0 | 6.20e-4 | 12.53 | 13.07 | 14.04 |
| NMOS12V | 6.73e-4 | | 19.30 | |
| PMOS12V | 6.53e-4 | | 17.88 | |

BV values in V are ngspice measurements at 1 µA, gate, source and bulk grounded, W/L = 10/1 µm.
- The factor sits inside the B-source expression. ngspice evaluates `temper` in a
  `.param` only once at setup; in a B source it evaluates it at each temperature.

**2. Statistics.** JBV = BV27 · exp(σ · Z_BV_<dev>), with σ = 0.0167 (5 % at 3σ).
- This is the same lognormal form, sigma and basis as every other BV in this PDK
  (`_BV_template`, ruling AD1).
- The 8 BSIM3 devices join `_BV_template` with a new `wrapper_JBV` target. There is one
  process variable per device, because the well doping that sets BV is lot-level.
- Monte Carlo draws it through `ZP_BV_<dev>`. No driver change was needed:
  `deckkit.pdk_variables` reads it from the wrapper body.
- Verified: ±3σ moves NMOS5V0 BV to 14.17 / 12.82 V (×1.051 / ×0.951).
- **Cross-check against the reference PDK** (details in the gitignored
  `LOCAL_bv_reference_crosscheck.md`):
  - Is its core-junction BV sigma tighter than 1.67 %? Yes.
  - Does it carry BV statistics with ±3σ corners? Yes.
  - Does it carry a BV tempco on its MOS junctions? No.
  This PDK keeps its single, wider BV tolerance class.

**3. Corners.**
- Breakdown has no lever on the Id benches. BV_<mos> measures |g| < 1e-5 there and is
  pruned from the speed direction, so FF/SS/FS/SF do not move it.
- Each MOS group is now also measured on a current-driven BVdss bench (1 µA; gate,
  source and bulk grounded), like the Zeners.
- `build_corners.py` turns those benches into 8 new groups `<DEV>_BV`:
  - kind `mos_bv`, manual knob `c_<DEV>_BV`;
  - **case 17 "MOS junction breakdown lo"** and **case 18 "… hi"**, each at ±3σ on the
    8 BV_<mos>.
- **Noise floor:** the knee solve has noise of about 1e-5 per sigma. DW_ACT_LV and
  TOX_50 measured −1.0e-5 and +2.0e-5 on it, though JBV reads neither. The breakdown
  bench therefore uses a 1e-4 no-lever floor; BV_<mos> itself measures 0.0167.
- **Refresh:** the directions were regenerated for all 40 groups. The committed file
  predated the sizing-guide regeneration in b90a4cc, so the BJT benches moved by up to
  0.05 in z, VDMOS and resistors by ≤ 1.4e-4. No sign flipped, so presets 0–16 are
  unchanged.

**4. Gate-edge lowering: studied, not adopted.** See `pdk_validation/gated_diode/`.
- **Method:** a 2D gated-diode Poisson solve (NMOS5V0 card), with breakdown where the
  Okuto–Crowell ionisation integral along field lines reaches 1.
- **Validation:** with the gate removed it reproduces the exact cylindrical junction to
  0.6 % (17.47 vs 17.57 V).
- **Grove's thin-oxide slope holds:** with the gate, BV − V_G is constant (slope 1.00
  from V_G = 0 to 2 V).
- **The level depends entirely on the drain profile:**

  | Drain | BV at V_G = 0 |
  |---|---|
  | Abrupt 1e20 | 3.70 V |
  | Gaussian-diffused | 6.33 V |

  Both are below NMOS5V0's rated 7.0 V absolute maximum. The silicon fields there
  (1.5–2.9 MV/cm, in a few-nm layer) are gate-induced drain leakage territory, where a
  local avalanche model overstates the current.
- **Why not adopted:**
  - A real 5 V device survives 7 V because of a lightly doped drain, which no card
    describes.
  - Does the reference PDK model gate-edge lowering on its core MOS? No.
  - Adopting it would need a declared, reference-class BVdss per device, which only Chris
    can supply.
- **Side finding:** the exact cylinder-to-plane ratio for this card is 0.589. The
  Sze–Gibbons closed form the generator uses gives 0.487, so the shipped junction BVs are
  about 17 % conservative (16.3 V exact against 13.49 V). Adopted in D-2026-12-27-1.

**Level shifter** (design unchanged). The latch low side follows the PMOS5V0 breakdown:

| | −40 °C | 27 °C | 150 °C |
|---|---|---|---|
| Latch low side | BOOT − 12.35 V | BOOT − 12.84 V | BOOT − 13.95 V |
| Leg nodes | 12.74 V | 13.27 V | 14.47 V |

- **Cold is now the least margin:** 0.35 V above the 12 V bootstrap. That is the real
  avalanche direction; with no tempco, hot had looked worst.
- 27 °C is identical to c89a036.
- At 150 °C the DC "set" still settles in the reset state (1.07 mA from BOOT, unchanged
  by this decision); the 150 °C transient sets and resets.

## D-2026-12-26-5 — BSIM3 MOS drain/source junction avalanche breakdown, from each card's doping (Chris)

**Decision.** All 8 BSIM3 wrappers gain drain-bulk and source-bulk avalanche breakdown.
BSIM3 (level 49) has none, so a 5 V drain pushed to 60 V conducted nothing.
`gen_wrappers.py` computes BV from the card's own `nsub` (bulk/well doping, the lightly
doped side) and `xj`. A changed card therefore moves its breakdown, with no typed copy.
- **Plane junction** (Sze, abrupt one-sided Si): BV_pp = 60·(N/1e16)^−3/4 V, with
  W_pp = 2.67e10·N^−7/8 cm.
- **Cylindrical edge** at r_j = xj (Sze & Gibbons 1966), r = r_j/W_pp:
  BV/BV_pp = ½(r² + 2r^(6/7))·ln(1 + 2r^(−8/7)) − r^(6/7).
- **Above BV:** the avalanche space-charge resistance R_sc = W²/(2·ε_Si·v_sat·A), with A
  the breakdown edge, perimeter × (π/2)·xj. Scaled by the field-oxide junction perimeter
  PDF·NF·M.

| Card | nsub (cm⁻³) | xj (µm) | BV (V) | Vds_absmax (V) | R_sc (Ω·µm) |
|---|---|---|---|---|---|
| NMOS1V8 | 5.5e16 | 0.14 | 8.05 | 2.3 | 7.9e4 |
| PMOS1V8 | 6.0e16 | 0.15 | 7.91 | 2.3 | 6.3e4 |
| NMOS3V3 | 4.0e16 | 0.18 | 10.13 | 4.3 | 1.07e5 |
| PMOS3V3 | 4.6e16 | 0.20 | 9.81 | 4.3 | 7.6e4 |
| NMOS5V0 | 2.8e16 | 0.26 | 13.49 | 7.0 | 1.39e5 |
| PMOS5V0 | 3.2e16 | 0.29 | 13.09 | 7.0 | 9.8e4 |
| NMOS12V | 2.0e16 | 0.50 | 19.33 | 15 | 1.30e5 |
| PMOS12V | 2.4e16 | 0.55 | 17.95 | 15 | 8.6e4 |

Every BV sits 1.2–3.5× above the rated Vds. The 5 V value is in the usual 12–14 V range
for 5 V CMOS drains.

**Form: a behavioral current, not a diode.** I = (V_T/R)·[max(x,0) + ln(1+e^−|x|)],
x = (V_rev − BV)/V_T.
- It is exponentially negligible below BV (≈e^−38 at 1 V below), has a knee at BV, and
  follows R above it.
- A first version used breakdown-only diodes. ngspice puts its global gmin (1e-12 S) on
  every diode, so each junction leaked 1 pA/V far below BV, and BSIM3 subthreshold swing
  moved up to 13 mV/dec (PMOS12V 229.6 → 242.8). That changes the device below BV, which
  breakdown must not do. The behavioral form adds no gmin.
- Forward conduction, leakage and capacitance stay with the BSIM3 junction.

**Check** (NMOS5V0, 10 µm, gate off, 27 °C): 7.0 pA at 7 V, unchanged from no breakdown
(BSIM3 gmin); 1.4 µA at 13.49 V; 120 µA at 15 V (R ≈ 12.6 kΩ). PMOS5V0: 2.0 µA at −13.09 V.

**Effect.**
- Characterization identical to the previous commit: the scorecard has no value change.
- Smoke 800/800, corners 76/76, passives 9/9, transients 13/13, acceptance 0 FAIL.
- Delay/pulse timing and ramp slopes identical; 200 V reproducers unchanged.
- **Level shifter** (all from the runs; see REPORT.md):
  - The leg nodes stop at the 5 V NMOS drain breakdown, 13.3 V, instead of 25–58 V.
  - The latch low side sits at BOOT − 12.84 V, at the 5 V PMOS drain-junction breakdown
    (13.09 V) on Q/QB, whose n-well is at BOOT. The 12 V bootstrap leaves 1.09 V to it.
  - Idle returns the balanced point Q = QB even when seeded with the full reset state:
    with both legs off nothing pulls the low side down.
  - The transient powers up set, and resets in 21 ns.
  - −40 °C and 150 °C both simulate. At 150 °C the DC "set" stays in the reset state with
    1.1 mA from BOOT, while the 150 °C transient sets and resets normally.

**Not modelled** (as of this decision; D-2026-12-26-6 adds the tempco, statistics and
corners, and studies the gate-edge lowering without adopting it).
- **No BV temperature coefficient:** avalanche BV rises with temperature, so hot results
  with ~1 V of margin (the level shifter's latch) are pessimistic.
- **No statistics or corners on BV.**
- **No gated-diode (gate-edge) lowering**, which can bring thin-oxide drain BV below the
  cylindrical value.

## D-2026-12-26-4 — VDMOS off-state leakage `rds` re-grounded: 3 pA/µm at the class voltage, n_i(T) law (Chris)

**Decision.** All 13 VDMOS cards: `rds` = V_class / (3 pA/µm × 10 µm W_REF cell) at 27 °C,
scaled by the intrinsic-carrier law n_i(T) ∝ T^1.5·exp(−Eg/2kT), Eg = 1.12 eV.

| Class | old `rds` (Ω, any T) | new at 27 °C (Ω) |
|---|---|---|
| 20 V (N/P/DN) | 1e9 | 6.667e11 |
| 40 V | 2e9 | 1.333e12 |
| 60 V | 5e9 | 2e12 |
| 80 V | 7e9 | 2.667e12 |
| 120 V | 1e10 | 4e12 |
| 200 V | 2e10 | 6.667e12 |

**Basis.**
- The old ladder came from the initial commit with no source: 1–2 nA/µm at the rated
  voltage, at every temperature.
- 3 pA/µm is the off-state current of the 0.18 µm BCD LDMOS (Dongbu HiTek BD180LV, 12 V
  class). It is the nearest published integrated-LDMOS figure found; a 135 V SOI LDMOS
  reports 0.92 pA/µm. No 200 V-class figure was found, so the class-voltage scaling is an
  assumption.
- Generation leakage follows n_i. The law gives R(150 °C) = R(27 °C)/906 and
  R(−40 °C) = 25×R(27 °C). The old card had no temperature dependence, which understated hot
  leakage once the 27 °C value is physical.
- `rds` stays linear in V. That stands in for the depletion-width (≈√V) law and is exact
  at the class voltage.

**Check** (off, drain at the class voltage, 10 µm cell, gmin 1e-15):

| Device | −40 °C | 27 °C | 150 °C |
|---|---|---|---|
| NDMOS200V | 0.23 pA | 30.1 pA | 100 nA |
| NDMOS20V | 0.06 pA | 30.5 pA | 394 nA |

At 150 °C `rds` supplies about 27 nA of the 200 V figure; the rest is the card's existing
channel and body-diode leakage at temperature.

**Effect.**
- Characterization verdicts unchanged (hard-fail 24, warn 63, pass 306, 6 errors).
- VDMOS subthreshold moved inside its bands: swing −1.9 to −8.1 mV/dec, gm/Id ceiling
  +0.2 to +1.0 /V. The 20 V classes moved most: there the old nA floor sat closest to the
  subthreshold currents being fitted. Example: NDMOS20V 92.29 → 86.18 mV/dec.
- Level shifter: the latch low level is set by the balance of off-state leakages, so it
  moves with this term (D-2026-12-26-2 addendum).

**Replaces.** The initial-commit `rds` ladder, and the open model question in D-2026-12-26-2.

## D-2026-12-26-3 — MIM/MOM voltage coefficient written as a charge: the C={…} form aborted transients

**Finding.** With the legs clamped in a scratch test, the level-shifter transient still
aborted at ≈20.8 µs. The reported node moved to `e.x1.xdelay.xcb.ecextra#branch`, inside
the CMIM_STD wrapper in the delay cell, which switches at that time. Removing `Cextra`
alone, the VCC term, let the unchanged circuit run the full 40 µs in about 1 s. Removing
RPOLY_HI's `BVCR` did not.

**Mechanism.** ngspice expands `C={expr(V)}` into an E source copying V(p,n) onto an
internal 1 F capacitor, plus a B source injecting i(E)·C(V). On a 5 V edge that internal
branch carries currents of order 1e8 A, and the timestep collapsed on it. Of all the
reported abort nodes in D-2026-12-26-2, this was the real one. The C={…} form also
under-read the VCC in transient-ramp measurements by 10×, as already recorded in
`passives.py`.

**Decision.** All four capacitor wrappers (CMIM_STD, CMIM_HI, CMOM, CFRINGE) now write
the same law as a charge: `Q = C0NOM·(VCC1·½(V·√(V²+1e-6) + 1e-6·asinh(1e3·V)) + VCC2·V³/3)`.
That is the exact integral of the old C(V). ngspice expands Q={…} through a G source and a
1 H inductor, which conserves charge.

**Check.**
- AC capacitance at −5…+5 V: old and new identical to 6 digits on all four devices.
- Transient-ramp charge at 5 V: identical. CMIM_STD reads 5.01447e-11 C on both forms,
  against 5.01451e-11 C from integrating C(V) by hand.
- Passives 9/9.
- Delay/pulse cells: A/B old vs new library, 11 of 12 identical at 0.01 ns; DLYF_3V3
  moves one count, 19.63 → 19.62 ns.
- Voltage-ramp slopes identical to 6–7 digits.

**Replaces.** The C={…} `Cextra` form, which the ngspice-compat pass had kept to preserve
the VCC. The VCC is preserved.

## D-2026-12-26-2 — 200 V level shifter: v2 results were artifacts; two design gaps; regenerated as designed

> **Addendum (2026-12-26, after D-2026-12-26-3/-4).** Superseded on three points:
> - **Transient abort:** the cause was the MIM-cap VCC formulation (D-2026-12-26-3), not
>   the floating legs. The transient now completes to 40 µs on default options.
> - **Redesign framing:** withdrawn **(Chris)**. The level shifter is a PDK qualification
>   vehicle. Its verdicts are simulation verdicts (OP converges with outputs resolved;
>   transient completes). Latch and leg levels are reported as observations, and design
>   changes are the designer's call.
> - **rds question:** answered by D-2026-12-26-4. The transient test bench also drops the
>   v2 convergence aids (`rshunt=1e10`, `gmin=1e-11`, gear): `rshunt` alone put 20 nA on
>   every 200 V node, about 700× the device off-state leakage.
>
> Current results (27 °C, default options):
> - OP: all three states converge; ON_HS/OFF_HS resolve to SW and BOOT. The latch low
>   level is −64.4 V from SW in DC.
> - Transient: set delay 34 ns; both outputs reach BOOT; Q/QB low −3.4/−3.6 V.
> - −40 °C and 150 °C: both decks also simulate. At 150 °C the unbiased leg nodes charge
>   to 88–206 V before the edge, and the set pulse does not flip the latch. That is a
>   circuit observation on the physical leakage model.
> - The 5 V BSIM3 cards carry no junction breakdown, which in silicon would clamp those
>   nodes. Adding it is an open model question for Chris.
> - **Superseded by D-2026-12-26-5:** junction breakdown added; current level-shifter numbers are there.

**Finding.** With the PDK fix (D-2026-12-26-1) the level shifter simulates, and the results
show the v2 numbers were simulation artifacts. Both v2 results came from the 1 MΩ `Rcond`:

- **v2 set/reset:** the low latch side sat at SW − 0.04 V only because `Rcond` (1 MΩ)
  tied Q/QB to SW. Nothing in the circuit holds Q/QB at or above SW.
  - The PDMOS200V drain-source leakage pulls the low side toward the grounded leg:
    SW − 1.2 V at `Rcond` = 3e7, −33 V at 1e9, −196 V at 1e12.
  - At −196 V the 5 V PMOS gates on Q/QB see about 200 V.
- **v2 idle (Q ≈ QB ≈ 210.65 V, 691 µA):** this was the unstable balanced solution with
  current through both sides, not a held state. Idle has two latched solutions besides it.
  The OP deck now seeds the reset state with `.nodeset`, documented in the deck.
- **Transient:** it now runs through the 0 → 200 V ramp and the set edge. ON_HS rises
  43 ns after ON (v2 died at 0.50 µs). It then aborts at 20.77 µs, while nothing is
  switching.
  - **Cause:** just before the edge (committed run, as designed), the HV-cascode
    sources, which are also 5 V NMOS drains, sit at S5 = 31.3 V, S6 = 23.5 V and
    S9 = S12 = 62.0 V. With ON = OFF = 0 both legs are
    off, so the ramp couples charge onto them through the DMOS capacitances (and `rds`
    leakage), and nothing discharges them.
  - **Model gap:** the BSIM3 5 V cards model no junction breakdown, so nothing limits
    those nodes.
  - **Not a DMOS term:** removing each 200 V DMOS term in turn (`rq`, `mtriode`,
    `ksubthres`, `bv`, `rds`, `theta`, flat Cgd, `tt`, `cjo`, `rg`) leaves the abort at
    20.7–20.9 µs; only the reported node wanders. With `rds` removed the legs still float
    to 23–45 V.

**Scratch clamp test.** A Zener from SW (anode) to Q and to QB. DZ_24V conducts only
forward within the 12 V bootstrap supply. It holds the low side at SW − 0.44 V (idle)
and −0.50 V (set/reset), with 12–22 nA standing bootstrap current, in all three states, at
every `Rcond` from 1e9 to 1e15. DZ_12V is wrong for this: its 12 V breakdown conducts
48.5 µA against the high side.

**Decision.**
- Regenerate as designed: no clamp, no circuit change. The harness now computes its
  verdicts from the runs:
  - OP **FAIL**: the low latch level is not at SW.
  - Transient: records the abort, the leg voltages, and the set delay.
- The redesign items (Q/QB clamp to SW; a DC path or clamp for the level-shift legs) are
  listed in the report. Changing the circuit is left to Chris.
- Harness fixes:
  - `t_on_hs` triggered on an absolute 206 V, which ON_HS can cross during the ramp.
    It now uses V(ON_HS,SW) after 19.9 µs.
  - The transient result lines carried no `state`, so the harness could never mark the
    transient converged.
  - Every transient measure now has a sentinel, so an abort reports what was reached
    instead of an ngspice error.

**Open model question (Chris).** `rds` is an initial-commit ladder with no anchor or
documented source: 1e9 Ω per 10 µm cell at 20 V up to 2e10 at 200 V, i.e. 1–2 nA/µm
at rated voltage. An integrated LDMOS at room temperature leaks on the order of
pA/µm, through a junction whose current is nearly flat with voltage, not linear. Changing
it alters what the PDK models, so it is not done here.

## D-2026-12-26-1 — 200 V DMOS: the 1e-6 Ω `Rdrift` floor was the convergence failure; `Rcond` → 1e12

**Finding.** The 200 V wrappers put `Rdrift d dd {RDRIFT}` in series with the drain, with
`RDRIFT = max(K·(Leff/L_REF − 1)/mtot, 1e-6)`. At or below `L_REF` = 8 µm, which includes
the default L = 5.4 µm and every 200 V device in the circuits, the element sat at 1e-6 Ω,
or 1e6 S. Double-precision rounding of a 200 V node voltage is about 5e-14 V. Times 1e6 S,
that leaves about 50 nA of current error that Newton cannot remove, so any floating,
high-impedance node near the rail failed to converge. Every 200 V failure on record traces
to it:

- the June "`vshift#branch` singular matrix" in multi-instance floating mirrors. That
  handoff's own boundary fits: 10 MΩ pull-down failed, 100 kΩ converged.
- the fast-transient micro-stepping (backlog item 2), and the four `repro_*.cir` decks.
- the floating-mirror soft-start transient, written off in July as a numerical limit.
- the 200 V level shifter's OP (D-2026-12-23-5).

`Rcond` (2026-06, 1e7 → 1e6 → 1e9) only stiffened those nodes enough to hide it, at the
cost of the gate leak D-2026-12-22-14 found.

**Removal test** (`Rcond` = 1e9, scratch copies of the case lib, 150 s per case). The level
shifter ran three states, with and without an output clamp, plus a 1 µA PDMOS200V mirror:

| variant | converged |
|---|---|
| as shipped | 1 of 7 |
| `Rdrift` replaced by a short | **7 of 7, each < 1 s** |
| `rds` removed | 5 of 7 |
| `rq` removed | 5 of 7 |
| `mtriode`, `ksubthres`, `bv`, `theta` removed | 1 of 7 or worse |

Solver options at the shipped library did not fix it: `gmin` 1e-10 and 1e-9, `gminsteps`,
source stepping, `itl1`, `optran`, `rshunt`, and `.nodeset`. Sweeping `Rcond` from 1e6 to
1e12 converged at no single value for all three states. A plain 3-device PDMOS200V mirror
at 1 µA failed at 1e9 and converged at 3e8 and 1e12.

**Decision.**
- **Floor:** `RDRIFT = K/mtot·max(Leff/L_REF − 1, 1e-4)`, i.e. 1e-4 of the L_REF drift R
  (0.30 Ω/m NDMOS200V, 0.93 Ω/m PDMOS200V). On-resistance moves by 1e-4. The floor scales
  with 1/m, the same as the device current, so the ratio of rounding error to signal
  current is size-independent.
- **`Rcond`:** 1e9 → 1e12 in all 13 DMOS wrappers, the SPICE `gmin` convention (1e-12 S).
  It is no longer a convergence aid. Gate leak becomes ~1 pA/V (5.0 pA at 5 V, was 5.0 nA).
  With the floor fixed, every case above converges at 1e9, 1e12 and 1e15 alike.
- Mirror cost of each `Rcond` value, 10 µm NDMOS200V, outputs at V_ds = 10 V, relative
  to 1e12, at 10 µA / 1 µA (swept on the pre-fix floor):
  - 1e6: −39 % / collapses to 2 nA
  - 3e7: −1.3 % / −12 %
  - 1e8: −0.4 % / −3.6 %
  - 3e8: −0.14 % / −1.25 %
  - 1e9: −0.05 % / −0.5 %

**Evidence** (all on the new library unless stated).
- Level shifter OP: all three states converge in ≤ 1 s at every `Rcond` from 1e9 to 1e15.
- `repro_{slew,delay}_vin{100,200}.cir`: all four complete (260–500 s on a loaded machine).
  The old library times out at 600 s at both 1e9 and 1e12. New-library results at 1e9
  and 1e12 agree to 4–5 digits.
- `multi_mirror_floating.cir`: the soft-start transient fails on the old library at the
  initial timepoint ("trouble with node `v.x_mcascc.vshift#branch`"). It completes in
  0.3 s on the new one, V(voutA) = 2.633 V, as in D-14. The deck now runs that transient
  and prints `TRAN_OK` only if all four outputs are defined and on-scale. It used to run
  only `op` and echo `TRAN_OK` unconditionally.
- Characterization, 561 measurements, verdicts unchanged except the `Rcond` artifact
  values:
  - `rcond_gate_current` 5.0 nA → 5.0 pA in all 13 classes.
  - 200 V subthreshold moved inside its bands: NDMOS200V swing 97.81 → 96.97 mV/dec and
    gm/Id ceiling 26.04 → 24.40; PDMOS200V 99.67 → 98.04 and 25.27 → 24.28.
  - Attributed by removal: the floor alone gives the whole shift, `Rcond` alone gives 0.
    On the old library, 165 of 351 NDMOS200V Id-Vg points read exactly 0 A, and PDMOS200V
    carried a 10–20 pA offset. The new low-current floor is 5.2 pA, which is `rds` at
    0.1 V. The new values are the model's own; the old ones were extracted from
    rounding noise.
  - The VDMOS family ran in 120 s, against 982 s in the committed run.
- Regression: transients 13/13 (BSIM3 inverter over its time budget under machine load;
  A/B on the old library is just as slow), smoke 800/800, corners 76/76, passives 9/9.
  Preflight, liveness, naming and plausibility all pass.

**Replaces.** The `Rcond` value from D-2026-12-22-14, and the "numerical limit" verdicts
in CHANGELOG 2026-07-24 and backlog item 2.

## D-2026-12-23-5 — resistor contact heads lead the chain; the 200 V level shifter is still open

**Correction (2026-12-26).** Two statements below are wrong.

- *"Nothing is modelled differently."* The VCR control moved from the terminal voltage
  V(p,n) (547ede0 onward) to the body voltage V(ph,n). That is the intended law, per the
  generator comment, but it changes terminal behaviour: the terminal voltage coefficient
  is now the card value times the body fraction. Measured `vcr1`, before → after:
  - RNPLUS 1470 → 1430 ppm/V (card 1500)
  - RPOLY_LO 50.7 → 49.5 (card 50)
  - RPPLUS 1777 → 1753 (card 1800)
  - RNWELL 7994 → 7987 (card 8000)
  - RPOLY_HI 199.8 → 199.5 (card 200)

  The passive goldens still agree to ≤ 3.8e-5 (`golden_crosscheck`), and no scorecard
  verdict changed.
- *The bisect's culprit.* 547ede0 tipped the level shifter over, but the underlying
  cause was the `Rdrift` floor (D-2026-12-26-1), which leaves the 200 V nodes on a
  numerical knife-edge that a small change elsewhere could tip either way.

**Finding.** The level shifter's DC operating point at 200 V (`tb_levelshifter_op.cir`)
converged on v2.2 in 7 s: dynamic gmin stepping failed, then true gmin stepping succeeded.
On v3 every stepping method failed. ngspice fell back to its transient-OP search, which
took about 30 min per run. In the Phase 7 pipeline that time, plus the transient timeout,
stopped the harness.

**Bisect.** Running the idle OP on each commit's library: good at 5d442df (3 s), bad at
547ede0, Phase 3d, which put the contact heads `RHD` in series *after* the VCR source. The
source was re-pointed to end on an internal node `nh`, while its controlling voltage
V(p,n) still ran to the terminal beyond the heads.

**Tests on a scratch copy of HEAD.**

| variant | idle OP |
|---|---|
| as shipped | no result in 150 s |
| `RHD` removed | 3 s |
| VCR controlled by V(p,mid) | 3 s |
| VCR controlled by V(p,nh) (exactly the body) | 146 s, transient-OP fallback |
| `VDMOS Rcond` back to 1e6 | no result in 600 s |
| **heads first: `RHD p ph`, `R0 ph mid`, `BVCR mid n` controlled by V(ph,.)** | **1 s, true gmin stepping, as v2.2** |

**Decision.** Generate the last variant for all five resistors. A series chain is
indifferent to element order, so nothing is modelled differently. The body R0 + BVCR
returns to the pre-3d structure, ending on the terminal, and its VCR law spans exactly
the body, as the generator comment already intended. `gen_wrappers.py` raises if an
authored BVCR stops referencing V(p,.). The V(p,mid) variant was rejected: it redefines
the VCR law at second order, 0.27 % on RNWELL at 5 V, which fails the 1e-3 passive goldens.

**Evidence.**
- Passive regression: 9/9, largest R(V) deviation 2.6e-4 (RNPLUS, −5 V).
- B5: 35 gated, 0 FAIL. B8: 9 gated, 0 FAIL.
- `gen_wrappers.py --check` passes.
- Two delay/pulse decks (`DLYR_NMOS5V0`, `DLYF_NMOS1V8`) give identical timing on the
  old and new library to 6 digits, so the committed delay/pulse results stand.
- Level-shifter idle OP on the 4db0d40 library with the heads moved: Q 210.69 V (v2 210.65),
  I_BOOT 707.6 µA (v2 690.8).

**Second cause, open.** On the current library the OP still fails, because of VDMOS
`Rcond` = 1e9 (D-2026-12-22-14). With `Rcond` back at 1e6 the idle OP converges in 1 s
to the values above. With 1e9 it does not.

`rshunt` as a testbench aid did not settle it. At 1e10 and 1e12 there was no result.
At 1e11 the OP converged, but I_BOOT was 14.6 µA instead of 707.6. The idle state is
a metastable latch with more than one DC solution, so its operating point depends on
the numerical path. The three-state deck also gave no result within 200 s at
`Rcond` = 1e6 and 1e7; those runs were cut off by a timeout, so their output may have
been lost.

D-14's reason stands: 1e6 leaked about 1.3 µA per gate into µA mirrors. The
level-shifter results stay at their v2 values until this is settled. The harness's OP
check passed an empty run, because it tested only that the keys existed. It now
requires numeric values and set/reset latch voltages within 0.5 V of the rails.

**Not fixed.** The switching transient still does not converge. On v2 it aborted at
0.50 µs with "timestep too small"; on v3 it micro-steps from the start and gives no result
within 10 min even with tstop = 1 µs. This was already the recorded redesign scope. The
harness now records a timeout as non-convergence instead of raising.

## D-2026-12-23-4 — circuit re-measures: every mover attributed by removing its cause

**Decision.** Phase 7 part 3 re-simulates the remaining circuit libraries on v3.0-stats
without re-sizing. A value that moves by more than the v3 statistics explain is traced to
the model change that moved it. The trace removes that one change from a scratch copy of
the library and reruns the same deck. A mover is not explained until the scratch run gets
the v2 value back.

**Movers and their causes:**

| circuit | v2 → v3 | cause | check |
|---|---|---|---|
| comparator `*_hyst` window | 10.1 → 27.2 mV (5 V `nin`) | `K3`/`W0` grounding (bsim3-defaults-audit §4) | 1 µm steering tail: 0.32 → 0.90 µA of 1.0 µA design |
| comparator Vos σ, 5 V | 4.11 → 2.32 mV (`nin_gp`) | A_VT 11.0 → 5.96 mV·µm (stat-model §3.1) | closed form 2.2 mV |
| comparator Vos σ, 3.3 V | 1.36 → 1.85 mV (`nin_gp`) | A_VT 4.0 → 4.51, plus the new A_β | closed form 1.87 mV |
| RR comparator Iq | 91.9 → 80.9 µA (5 V) | `K3`/`W0` grounding | `K3` = 80 in scratch: 91.7 µA |
| ramp `S_100U` slope | 52.7 → 48.7 V/µs | gate resistance (ruling Q-B) on one 795 µm finger, 1.06 kΩ | RG removed: 54.2 |
| ramp `CS/CW_100U` slope | +2.8 / +3.0 % | drain perimeter (ruling Q1) | v2 PD formula: 51.0 / 57.0 |
| TG 1.8 V dead zone | 94–243× → 60–62× typical | `K3`/`W0` grounding | 1K/100R step 34× → 10.4× (≈ 1/W) |
| TG 10R injected charge | 5.44 → 3.90 pC (5 V) | gate resistance slows the turn-off edge | RG removed: 4.88 pC; the remaining 10 % is not attributed |
| async slowest-corner edges | −6 to −20 % | narrower v3 MOS corners (NMOS3V3 SS vth0 +60 mV, was +80) | — |

**Report text.** Hard-coded v2 numbers in the TG report generator (§5–§7, §11) and in the
async generators are replaced by values computed from the results JSON. The TG §7
finding ("narrow-width Vth is uncalibrated, the dead zone scales worse than 1/W") is
rewritten as history, because the grounding resolved it. `transmission_gates/report.py`
was stored double-encoded (UTF-8 read as cp1252, then saved again). It produced correct
output only because `write_text` defaults to cp1252 on Windows. It is repaired, writes
UTF-8 explicitly, and regenerates REPORT.md byte-identically.

**Sizing is not revisited.** The ramp mirror's single 795 µm finger and the TG classes
(`TG_1K_*` now 970–1002 Ω) are reported as measured. Fingering the mirror (NF = 8 cuts RG
to ≈ 17 Ω) is a layout choice and is not made here.

## D-2026-12-23-3 — async `cells.lib` is written from the characterized widths (Chris)

**Decision.** `cells.lib` held the June 5 fF sizing, hand-edited after dd13f73. The July
6.5 fF re-qualification (9e8f6ae) characterized different widths and never wrote them
back, so the netlist consumers used was not the one characterized. Chris chose to update
`cells.lib`. All 24 bodies are now generated from `results.json` by
`async_lib.cell_netlist`, the builder the characterization uses. Masking W, the structure
is identical, with 142 device lines changed. `async_char.py` re-characterizes without
re-sizing; provenance records `sized_on: v2-grounded`.

**Follow-on.** The 24 `xschem/logic/*.sch` were regenerated from the new `cells.lib`.
Only W values changed. The regeneration also removed malformed knob text. Commit
b67004c's mass replace of the retired single-knob default had left `Z_VT=0} Z_W=0} Z_L=0}` in those
sheets and in two example sheets (`device_sheet.sch`, `tb_nmos12_idvg.sch`); the two
examples were repaired by hand. The consumers (comparators, ramp) re-ran on the new
library.

## D-2026-12-23-2 — comparator offset MC runs through the driver

**Decision.** The six comparator families' Vos σ comes from `tools/mc_driver.py`: mismatch
mode, N = 200, seed 0, Sobol, `--max-fail 0.05`, through `comparators/cmp_mc.py`. The DC
trip `.meas` is the measured quantity. It replaces the native `MM_ON=1` loop, whose
clock-seeded draws could not be reproduced. All 45 variants (36 general-purpose, 9 rail-to-rail) returned 200/200 samples.

## D-2026-12-23-1 — the driver keeps `.endif` and fails a sample on an ngspice error

**Decision.** Two `tools/deckkit.py` defects, found when the first comparator MC smoke
gave σ = 0.00 mV:

1. **Elaboration dropped every `.endif`.** The `.end` filter used
   `startswith(".end") and not startswith(".ends")`, so any subckt with `.if` was left
   unterminated. It now matches the `.end` card exactly.
2. **An errored measure was accepted as 0.** ngspice prints a failed `.meas` as 0 and
   carries on. The parser now marks the sample failed on any `Error:` line between the
   sample's markers, with reason "ngspice error during the sample: …".

Elaboration also notes `.if` blocks, because the driver enumerates (and draws knobs for)
the devices in every branch. **Exposure check:** the 11,992 cached delay/pulse values
include no exact zero, so earlier results are unaffected. B8 after the change: 13 checks,
9 gated, 0 FAIL, byte-identical repeat.

## D-2026-12-22-14 — VDMOS `Rcond` 1e6 -> 1e9: the gate leak was eating µA bias currents

Found while sanity-checking the regenerated sizing guide. PDMOS20V at 10 µA gave σ(dI/I) =
15.3 %, against 11.3 % from gm/I_D·√2·σ_VT. Cause: every DMOS wrapper carries
`Rcond g_int s 1e6`, and `g_int` sits at about V_gs, so each gate draws V_gs/1 MΩ ≈ 1.3 µA.
In the sizing pair, three gates share a 10 µA reference: the reference device ran at about
6.5 µA and the outputs mirrored 6.55 µA. After the change they mirror 10.60 µA; the remaining
+6 % is channel-length modulation at V_ds = 10 V against the diode's V_gs.

- **What the record got wrong.** The 2026-06-06 CHANGELOG entry estimated the leak as
  "~1 µA per V of DVTH_MM", i.e. ~5 nA. But Rcond runs from `g_int` to `s`, not across
  `Vshift`, so the leak scales with the whole V_gs. The phase-2 harness measured it correctly
  (`rcond_gate_current`, 5.0 µA at 5 V), but filed it as a known artifact rather than as a
  bias error.
- **Why 1e9, and what was checked.** The value is the same as `Rgmin`. The leak becomes
  1.3 nA per gate, ≤ 0.4 % at a 1 µA reference with three gates.
  - The 4-front-end acceptance test from the original handoff converges at 1e6, 1e7, 1e9 and
    1e12, and also with Rcond removed (MM_ON=0 and MM_ON=1). V_out moves 2.525 -> 2.633 V from
    1e6 to 1e9, the same 4 % gate-current error.
  - `regression/transients/multi_mirror_floating.cir` gives TRAN_OK in 2 s at both 1e6 and
    1e9.
  - The four root-level micro-stepping reproducers (`repro_{slew,delay}_vin{100,200}.cir`)
    time out at 600 s at **both** values, so 1e6 no longer rescues them. Phase 3b's
    drift-R re-ladder had already made that topology's fast 0 -> 200 V transient a
    documented numerical limit (CHANGELOG 2026-07-24).
  - SH_ON=1 fails the 4-front-end test at every Rcond value, including with it removed.
    That failure predates this change and is not addressed by it.
- **Rcond is still needed.** With it removed, SH_ON=1 reports a singular `vshift#branch`.
- **What changed downstream.** Characterization: only the 13 `rcond_gate_current` values
  moved (5.0 µA -> 5.0 nA); the other 542 measurements are bit-identical, and the scorecard
  is unchanged. Sizing guide: the DMOS 10 µA points drop to σ 19–20 % (N) and 10–13 % (P) at
  the 3 µm floor, matching the closed form. The `vdmos.py` probe now reads Rcond from the lib
  instead of typing 1e6.

## D-2026-12-22-13 — mirror regeneration: geometry held, differential pair, self-bias finding

The PMOS current-mirror study (`circuits/current_mirror_char`) is regenerated on v3.0-stats:
phase 0, the DC matrix, metrics, plots and the Monte Carlo.

- **The geometry is held; `build_designs.py` is not re-run.** The designs were sized on
  v2-grounded and the geometry is the design. On v3 the same geometry runs at V_ov = 188–193 mV
  (sized for 200), and MIRROR_CHAR §2 says so instead of re-sizing silently.
- **MC through the driver.** `mismatch` = `--mode mismatch`, `procmm` = `--mode both`, seed 0,
  Sobol, `--analysis dc` on the deck's own `.meas` cards. λ_eff is the band-metric
  least-squares slope reproduced exactly, as 21 FIND points plus a `param=` measure (driver
  0.0191421 against polyfit 0.0191429). Checked against the closed form
  (gm/I_D)·√(2/WL)·√(A_VT² + (A_β/(gm/I_D))²): 0.741/7.24/1.572 % predicted against
  0.758/7.39/1.581 % measured for B_10u/B_100n/A_100n.
- **Differential pair (ruled 2026-10-16) with k = 3/√2.** The reference device gets `+k` and
  the output `−k` (and the reverse), so the pair's ΔV_th is 3σ of the *difference*
  distribution and is comparable with 3× the MC σ/µ. Measured: 2.253 % against 2.275 %
  (B_10u MIR_S); within 7 % everywhere.
- **Finding: the self-biased wide-swing build does not reproduce the ideal bias.** The report
  quoted "gain 1.001, V_out,max 4.50 V" for it with no script or data behind it. Measured
  (`run_sb_check.py`): gain 1.0031, λ 2.4×10⁻³ and V_out,max 4.13 V, against 1.0001,
  9.5×10⁻⁵ and 4.70 V with the ideal source. W/4 sets the top devices exactly at V_SD = V_ov.
  MIRROR_CHAR now states the ideal-bias MIR_CW as a best case.
- **Report defect:** the `mirror_dc` table had no Vdd filter and showed the 5.5 V row as
  "nominal" (gain 1.0278 against 1.0237). The phase-0, PVT and UVLO tables are now generated
  too.

## D-2026-12-22-12 — RC-timed cells get RC-extremal PVT points; delay MC is process + mismatch

Since the v3 preset table, cases 1–4 move only the MOS groups, plus the poly resistors through
the shared poly CD. v2's FF/SS also moved Rsh (−10/+12 %) and the MIM Cj (+3/−3 %). The delay
and pulse cells (`circuits/delay_pulse_design`) are RC-timed, so cases 1–4 alone would
understate their PVT spread. Their process axis is now TT/FF/SS/FS/SF plus two per-group points:

- `SS_RC`: slow NMOS and PMOS of the domain, with RPOLY_HI and CMIM_HI high.
- `FF_RC`: fast NMOS and PMOS of the domain, with RPOLY_HI and CMIM_HI low.

In both, the MOS and the poly resistor pull the shared `DL_POLY` opposite ways, so it sits at
typical (the set-not-sum rule). One group alone (`c_NMOS1V8=2`) reproduces `case=2` exactly, in
both Id and R. These are local process-point labels, not PDK case numbers.

The delay MC runs `tools/mc_driver.py --mode both`, which is what the report always described
("PROC_ON=1 + MM_ON=1"). Native PROC_ON drew per use rather than per die (D-2026-12-21-2), and
the native loop's time-seeded RNG made it unrepeatable. Cell sizing (`results.json`,
`REPORT.md`, `cells.lib`) is the v2 design record and is not re-run, because re-running it would
re-size L_R.

**Result (2026-12-23, 15 cells, 63 PVT points and 200 MC samples each).** These are v2-grounded → v3.0-stats changes:

- **Nominal:** down 0.2–1.0 ns (−1 to −5 %). The drop is largest at 1.8 V, so it comes from the MOS recalibration, not the RC.
- **MC σ/µ:** 5.3–6.1 % → 6.5–8.2 %. A root-sum-square of the per-die terms predicts σ(RC) ≈ 7.9 %: RPOLY_HI sheet 6.7 %, MIM density 4.0 %, and 1.3 % from the poly CD on the 0.26 µm effective width. R and C mismatch are about 0.2 % and 0.1 %. The old report text credited the spread to Schmitt-trip mismatch; the generated observation now says the die-to-die RC sets it.
- **PVT window:** widens from about −31/+46 % to −42/+75 % of nominal (1.8 V domain). The extremes are now FF_RC/150 °C/high Vdd and SS_RC/−55 °C/low Vdd. RC at +3σ is ×1.38 (R ×1.22, C ×1.13), against v2's ×1.15.
- **Failed samples:** DLYR_3V3 lost 2 of 200 (samples 85 and 161, no transient). Their largest draws are moderate MOS terms plus JS_MOS −3.1σ, which is irrelevant to delay. Neither is an RC tail draw, so σ is not biased by dropping them. The report marks the cell n=198.

## D-2026-12-22-11 — characterization harness: rename fallout, per-family corners, no machine paths

The characterization results had not been regenerated since the September device rename, and
the harness had broken in four places that nothing reported:

- `_cls` matched `dev[-2:]`.
- VDMOS `_vclass` matched `endswith("20")`, which threw 26 errors: every VDMOS lost its
  strong-inversion and V_A blocks.
- The 12 V companion decks matched `endswith("12")`, so the L = 1 µm companion was never run.
- `score.py` put DNMOS20V in "Other".

**The corner spreads were measured on presets that cannot move the device.** BJT β and I_s
spreads, and resistor Rsh spreads, ran over presets 1–4. Since v3 those move only MOS, so the
spreads read exactly 0.0. They now use their own family's presets: 7/8 for resistors and 11/12
for BJTs and diodes. Results: RPOLY_HI +22 %, RNWELL +31 %, NPN_LV β ±27 %, V_BE 12 mV.

**No machine paths in committed output.** Decks are written with a relative `.include`. The
results JSON and `models/stat_directions.json` record the ngspice name and version, not its
path. Two docs quoting another user's home directory are redacted to `<user>`. The ~900 decks
committed before this still carry the path in git history; rewriting history is not done here.

61 orphaned generated files were removed: the old MOS-preset BJT and resistor corner decks,
the native-MC `_s0` decks, an untraceable `idsschk` deck and two stale isolation models.

## D-2026-12-22-10 — the Zener BV tempco sources are restored; the generator guards `*KEEPLINE`

Phase 3h (8900a64) generated the diode wrappers from the template, but the diode emitter never
placed `*KEEPLINE` lines. All three Zeners lost their series `B_tc` source, the breakdown
tempco that ngspice-45's D model cannot carry (`tbv1` is ignored). The template comments that
described it survived, so the file still read as if it modelled the tempco. Measured BV tempco:

| | before Phase 3h | Phase 3h – now | restored |
|---|---|---|---|
| DZ_5V6 | +0.53 mV/K | −1.17 | +0.53 |
| DZ_12V | +7.12 | −0.88 | +7.12 |
| DZ_24V | +19.27 | −0.73 | +19.27 |

The values are the pre-3h sources, restored unchanged; no recalibration. `gen_wrappers.py` now
fails if any `*KEEPLINE` in the template is missing from the generated library, matched on its
first two tokens so that BVCR's deliberate node re-point still matches. Negative control:
removing the B_tc lines from the output trips it. Found by regenerating the characterization:
the scorecard carried the sign flip as a `warn`, because the anchor is tagged `[industry]`.

## D-2026-12-22-9 — A14 band retired; scrambled Sobol is the default scheme (Chris)

**Decision 1 — corners stay per-variable 3σ; A14's 3–4.3σ band is retired.** The FF/SS presets
keep putting every process variable at its own 3σ (`z_corner`). A single device's metric then
sits at, to first order, 3·Σ|gᵢ|/√Σgᵢ² MC-sigma from the process mean: ≥ 3 by construction and
up to 3√k for k levers. A14 assumed one lever per device; with the 4–6 levers the cards now
carry it cannot hold, and it was never re-ruled after ruling U1 retired the ρ-decomposition it
came from. B9 now **reports** each corner's distance per device and **gates** the mean of the FF
and SS distances against that linear prediction within 15 % — the presets and the process MC
must move the same levers by the same amounts. Curvature makes FF sit farther than SS for
Idsat; the mean cancels it to first order. The joint-3σ point (`z_direction`) stays available
for anyone who wants a "3σ of this metric" corner. Replaces ruling A14's band and D-8's open
item. Measured (N = 200, Sobol): FF/SS 7.06/5.82 (NMOS1V8), 6.95/5.45 (PMOS1V8), 6.04/5.35
(NMOS5V0), 5.83/5.20 (NMOS12V), 6.21/5.32 (NDMOS20V); the means sit −1.8 % to +1.2 % from the
predictions 6.48 / 6.13 / 5.80 / 5.61 / 5.72.

**Decision 2 — `mc_driver.py --scheme` defaults to `sobol` (scrambled, seeded PCG64).** LHS
fixes each column's marginal but leaves chance correlation between columns (|0.24| at N = 200),
so σ of a multi-term output wandered 6.9 % seed to seed; scrambled Sobol balances the columns
jointly and wandered 1.1 % on the same output. Every column is still N(0,1) through the normal
inverse CDF; `lhs` and `iid` remain selectable. The acceptance suite and `run_mc.py --axis proc`
now run under Sobol, and B9c gates the variance identity at N = 200 too. Replaces the brief's
LHS default and D-8's open item. Measured at seed 0, N = 200: B9c identity 1.032 (LHS 1.252);
B8 MC/RSS 0.988 / 1.005 / 0.996 on op / tran / ac (LHS 1.011 / 1.064 / 0.993). Driver wall time
is unchanged (mirror, 200 samples: 9.0 / 8.8 s Sobol vs 9.0 / 8.8 s LHS, back to back).

## D-2026-12-22-8 — acceptance B1–B11 as scripts; three items reported, not forced

**Decision.** Acceptance (brief §10) runs from `pdk_validation/acceptance/`, one script per
item and `run_all.py` for the table (`docs/acceptance-results.md`). Every row carries its
measured value and bound. Three items are reported as written rather than bent to pass:

- **B5 "Z_DL shift 10× at NS=10" is not applicable.** No resistor length-bias variable exists:
  stat-model §2.5 rules that the poly CD acts on a poly resistor's *width*, and diffusion/well
  resistors carry no edge variable. A width bias is the same on every segment, so B5 checks what
  the ruling implies instead — the absolute body shift under `Z_DL_POLY` is NS-invariant
  (exact) — and the co-movement of MOS L and poly-R W (both exactly +σ).
- **B9 FF/SS distance is outside ruling A14's 3–4.3σ band** (4.8–7.3σ on NMOS1V8, PMOS1V8,
  NMOS5V0, NMOS12V, NDMOS20V). This is the per-variable corner construction, not a defect: a
  preset puts every variable at its own 3σ, so a single device's metric sits at
  3·Σ|g|/|g| — 5.6–6.5σ from the recorded levers, which the measurement follows. A14 dates
  from the ρ-decomposition era that ruling U1 retired (`docs/corners.md`, History); it was never
  re-ruled. **Resolved by D-2026-12-22-9** (Chris: band retired, distance reported).
- **B8 timing.** 200 `op` samples take ~7 s wall here (12 ms marginal per sample plus ~4.7 s
  start-up on this loaded machine) against the brief's "< 2 s", which was set elsewhere. Reported.

**B9c sampling.** At N = 200 plain LHS cannot resolve a 10 % variance identity on a 12-term
output: it fixes each column's marginal but leaves chance correlations of |0.16–0.24| *between*
columns, and σ wanders ±7 % seed to seed (1.275 / 1.144 / 1.052 / 1.198 / 1.174 µA around a
true 1.176). The driver itself is exact — on the z it drew, σ equals the linear prediction to
0.4 % — so B9c gates that, plus the identity at N = 2000 (1.019). Scrambled Sobol at N = 200
spreads 1.1 % instead of 6.9 %; **resolved by D-2026-12-22-9**: Sobol is the default (the
brief had chosen LHS).

## D-2026-12-22-7 — `_DIODES.A_IS` (2.0 %·µm) marked superseded

**Decision.** The declared diode `A_IS = 2.0 %·µm` in `local_mismatch._DIODES` carries a
`status: SUPERSEDED` note. Ruling Q4 (Phase 3h) derived the diode coefficient as
`A_VBE/(n·V_T)` per card (3.17–3.76 %·µm), and the generator reads only that; the 2.0 value
was read by nothing but still presented itself as a live declaration in the authored source
of truth. Found writing B7. No generated output changes.

## D-2026-12-22-6 — capacitor M copies are `m` copies, not one bigger cap

**Decision.** The capacitor wrappers pass `M` to the element's own multiplier
(`C0 … L={L*KS} W={W*KS} m={M}`) and solve the scale factor for the mismatch alone,
`k²(1−f) + k·f = CMM`. The voltage-coefficient element scales with `M` as well
(`Cextra … C={M*C0NOM*(…)}`).

**Physics.** M parallel copies carry M perimeters. The Phase 3e solve used `M·CMM`, i.e. drew
the copies as one cap of ~M times the area: the nominal total was right, but its perimeter was
only ~√M copies' worth, so a `CPER` (cjsw) process shift moved M copies no more than one
M-times-area cap — the opposite of B6. ngspice honours `m` on a model capacitor (m=4 of
2×2 µm CMIM_STD = 18.125 fF = 4 × 4.531; one 4×4 µm = 17.063 fF). `Cextra` used one copy's
nominal, so at M=4 the VCC term was a quarter of its value.

**Evidence.** B6 now: under `Z_CPER=+3`, M=4 copies of 2×2 µm shift 1.58–1.94× as much as one
4×4 µm cap, and exactly as much as a single copy. Against the pre-fix wrapper the same check
gives 0.90–0.99× (negative control). Nominal C, σ/C and M=1 results are unchanged; no tracked
deck uses an arrayed capacitor, so no published number moves.

## D-2026-12-22-5 — MOS width bias applies per finger

**Decision.** The BSIM3 wrappers add the active-CD bias to each finger:
`WF = (W/NF)·(1+DWREL) + σ_DW·Z_DW_*`. It was added to the total width before dividing by NF.

**Physics.** All NF gates cross one active strip whose edges carry the CD bias, so each finger
gains the full bias and the total width moves NF-fold — the same reason B3's wint prediction is
`2(NF−1)·wint/W`. The old form gave an NF-finger device 1/NF of its bias. Identical at NF=1, so
the measured directions (NF=1 benches) and every corner are unchanged; the length bias was
already per gate.

**Evidence.** B4 now: `Z_DW=+3` moves Id 4.02× (NMOS1V8), 4.03× (PMOS1V8), 4.07× (NMOS12V) as
much at NF=4 as at NF=1 (the excess over 4 is narrow-width Vth at 5 µm fingers); against the
pre-fix wrapper, 1.005–1.017× (negative control). `Z_DL_POLY` stays NF-invariant (1.000).
No tracked deck uses NF > 1.

## D-2026-12-22-4 — a variable needs a real lever to enter a corner

**Decision.** `measure_stat_directions` excludes a variable from a group's direction when its
measured lever is below **|g| = 1e-5 per σ** (a 3σ draw moves the bench metric by < 0.003 %),
recording the measured value in the exclusion reason. The floor was 1e-9.

**Evidence.** The old floor was set while BJT `BV`, zener `VF` and similar variables were
excluded *by assertion* and never measured. Measuring everything through `ZP_` (D-2026-12-22-1)
gave them small non-zero levers — BJT `BV` 5e-8 … 6e-6 with mixed signs, 12/24 V zener `VF`
3e-9, zener `RS` ≤ 2.2e-6 — and `build_corners` then set each to ±3σ with a sign decided by
solver noise: "BJT and diodes lo" put `VF_DZ_5V6` at −3 and `VF_DZ_24V` at +3, and set every
BJT's breakdown voltage by a coin flip. The smallest term kept is `RPAR_NPN_LV` at 2.7e-5;
`RHEAD` (≥ 8.4e-5) and `VF_DZ_5V6` (2.3e-5) stay in. A relative floor was considered and
rejected: at 1e-3 of the group norm it would also drop BJT `RPAR` (3e-4 … 9e-4 relative),
which acts with a physical sign.

**Replaces.** `NO_LEVER = 1e-9`. Zener `RS` leaves the zener directions (it was a term at
75d7af3 with |g| ≤ 2.2e-6), so it now sits at typical in the diode presets.

## D-2026-12-22-3 — VDMOS KP follows the 5 V oxide (Chris)

**Decision.** `KP_<vdmos>_STAT` follows `TOX_50`: `ΔKP/KP = −Δt_ox/t_ox`, emitted as a second
term in the exponent, `{KP_TT*exp(σ_U0·Z_U0 − 0.0133·Z_TOX_50)}`, on all thirteen VDMOS
(including the four with σ(U0) = 0, where it is the only term). No polarity sign: a thinner
oxide raises C_ox, and so |I_D|, for either channel type.

**Evidence.** `KP = µ·C_ox` and `C_ox = ε_ox/t_ox`. `docs/stat-model.md` §1.2 stated the
loading; `dependent_parameters` in `models/stat_model.json` did not, so the generator never
emitted it. With it the `TOX_50` draw moves the 5 V MOS and the VDMOS drive together. On
NDMOS20V the measured oxide lever is −0.0135 per σ = KP part −0.0093 (−0.0133 × the measured
U0 slope 0.70) + VTO part −0.0042 (12.3 mV × −0.344 /V).

## D-2026-12-22-2 — oxide coupling calibrated on the total bench shift (Chris)

**Decision.** The `vth0 ← TOX_<class>` coefficient is calibrated so that the **total** oxide
shift of |Vth| at each card's classic bench equals the analytic `k1·√(2φ_F)·Δt_ox/t_ox`, with
the `k1 ← TOX` coupling in place. `applied = analytic − residual`, where the residual is
everything else the generated model does to |Vth| when `TOX_<class>` moves. Measured and
written by the new `tools/calibrate_oxide_vth.py`; `--check` is CI-gated.

**Evidence.** Once the couplings were actually emitted (D-2026-12-22-1), the 1σ oxide step at
the bench (sizing-guide W, L = Lmin, |Vgs| = |Vds| = supply, `@m.xm1.m0[vth]`) gave:

| card | analytic | k1 held fixed | k1 coupled (Phase 2 coefficients) | after recalibration |
|---|---|---|---|---|
| NMOS1V8 | 7.177 mV | 6.440 | 9.570 (+33 %) | 7.177 |
| PMOS1V8 | 8.127 | 7.437 | 11.091 (+36 %) | 8.127 |
| NMOS3V3 | 7.784 | 7.062 | 8.928 (+15 %) | 7.784 |
| PMOS3V3 | 8.850 | 8.215 | 10.354 (+17 %) | 8.850 |
| NMOS5V0 | 8.339 | 7.454 | 8.911 (+7 %) | 8.339 |
| PMOS5V0 | 9.645 | 8.794 | 10.495 (+9 %) | 9.645 |
| NMOS12V | 18.787 | 16.324 | 19.691 (+5 %) | 18.787 |
| PMOS12V | 20.889 | 17.797 | 21.573 (+3 %) | 20.889 |

Two separate faults: the Phase 2 residuals had gone stale against the current cards (with `k1`
fixed the bench shift was 7–13 % *below* analytic), and they were measured with `k1` held
fixed, so they missed the `k1` path. In BSIM3 that path acts through the lateral-doping term
`k1ox·(√(1+nlx/Leff)−1)·√φ_s` — a depletion charge divided by C_ox, so its oxide dependence is
physical — and it shrinks with length as that term does: on NMOS1V8 it adds 3.13, 0.59 and
0.12 mV per σ at L = 0.18, 1 and 5 µm. New `applied` (mV per σ): NMOS1V8 6.384, PMOS1V8 6.755,
NMOS3V3 7.621, PMOS3V3 8.305, NMOS5V0 8.938, PMOS5V0 9.917, NMOS12V 19.787, PMOS12V 22.122
(were 8.777, 9.719, 8.765, 9.809, 9.510, 10.767, 20.691, 22.806). The residual is no longer
negative on every card: on the 1.8 V and 3.3 V cards the `k1` path outweighs the short-channel
terms.

**Options put to Chris.** Keep the Phase 2 coefficients literally (bench oxide term +3…+37 %
over analytic), recalibrate (chosen), or drop the `k1` coupling (contradicts its ruling).

**Consequence.** By construction the oxide term is analytic at the bench. At long L it runs
above analytic, because the short-channel terms the calibration offsets have faded (NMOS1V8 at
L = 5 µm: 8.96 mV per σ against 7.18). That is the same trade the Phase 2 calibration made.

## D-2026-12-22-1 — every declared statistical term reaches its card

**Decision.** `tools/gen_models.py` emits every coupling in `dependent_parameters` and every
declared term whose parameter has a card line, and `emit_check()` refuses to generate if any
fails to reach its card. The direction harness realises every variable through its `ZP_`
input in the shipped model — the path `mc_driver` uses — instead of perturbing private copies
of single card parameters.

**Evidence: approved terms that were never generated.** Since Phase 2 the stat model declared,
and corners.json claimed, terms that no card read:

- `vth0 ← TOX_<class>` and `k1 ← TOX_<class>` on all 8 MOS cards (ruling AB1 §2.1, 1.2) and
  `VTO_<vdmos>_STAT ← TOX_50` on all 13 VDMOS;
- `cj`, `cjsw ← VTH_<device>` at 0.3× (ruling 3.4) on all 8 MOS cards — `Δcj/cj = 0.3·ΔVth/Vth`
  with the signed vth0, so a +z draw raises an n-channel's |Vth| and its junction doping and
  lowers both on a p-channel, the same polarity rule as the oxide terms;
- `TOX_12` and `JS_MOS` on NMOS12V/PMOS12V, whose template carried `tox` and `js` as bare
  numbers. The generator owned only lines the template marked with `_isTT`/`P_`, so the 12 V
  cards' oxide never varied although every FF/SS preset set `TOX_12` to ±3.

The harness never applied the couplings either, so it agreed with the generator and not with
the model; nothing could notice. `emit_check` now fails with the list of missing terms (negative
control: dropping the `TOX_12` couplings is caught on all four lines). `tools/inc_parse.py`
parses the new multi-term forms, and the static generator gates now run in CI, where they did
not before.

**Evidence: what realising through `ZP_` changed (Step A, before any coupling).** Every
difference from the committed directions was attributed:

- **Multiplicative terms** grow by σ/ln(1+σ). The harness perturbed `tt·(1+σ)`, the cards
  carry `tt·exp(σz)`: TOX +0.66 %, U0 +1.33 %, RDSW +2.48 %, RSH/CDEN up to +4.4 %.
- **`DL_POLY` on poly resistors halves.** The harness moved `narrow`, which acts on both edges,
  by the full σ, so it measured 2×; the wrapper's `WEFF = W + 3.33e-9·Z_DL_POLY` is right.
- **`RHEAD` becomes a term** on all five resistors: "contact-head resistance has no wrapper
  term yet" was stale — the wrappers read `RHEAD`.
- NMOS12V/PMOS12V lose `TOX_12` (the model never read it) until the generator fix restores it.

**Effect on the directions** (3σ swing of the classic-bench metric, 75d7af3 → now): MOS
9.24→10.49 % (NMOS1V8), 11.72→13.11 % (PMOS1V8), 6.68→7.39 % (NMOS5V0), 6.75→7.46 % (NMOS12V);
VDMOS +0.1…+2.5 points (DNMOS20V 9.35→11.85 %, the largest); resistors and capacitors +0.2…+1.2
points from the form and `RHEAD` changes; BJTs and diodes within 0.7 points. In the corners,
presets 5/6 ("LV fast, HV slow") now hold `TOX_50` at typical with a reported conflict: the 5 V
MOS and the VDMOS share that oxide and want it moved opposite ways. Preset bench results
(`docs/case-table.md`) widen accordingly, because FF/SS set `TOX_*` to ±3σ and the oxide now
moves Vth and KP with it: NMOS1V8 FF/SS +20.5/−17.2 → +25.0/−20.5 %, PMOS1V8 +23.7/−19.1 →
+30.4/−23.7 %, NMOS12V +10.8/−10.0 → +14.8/−13.2 %, DNMOS20V +16.3/−14.3 → +24.8/−20.4 %.
Reported, not tuned (brief §11).

**Caveat.** DNMOS20V is a depletion device. Its threshold carries an implant term
`−Q_impl/C_ox` that also scales with t_ox and opposes the depletion-charge term, so the
n-channel sign it was given (+) is the declared contract's, not a verified one. Its implant
charge is not in the card data; recorded here rather than guessed.

The R(V)/C(V) goldens dated from 2026-07-25 and failed on 8 of 9 devices, so the check had
stopped protecting anything: a new, unintended change would hide behind the known ones.
Regenerated after attributing every difference exactly (run against the pre-change commits in
a separate worktree, which pass 9/9 at zero error):

| device | change | cause |
|---|---|---|
| all 5 resistors | +15.000 Ω, flat over ±5 V | two 7.5 Ω contact heads (Phase 3d, `547ede0`) |
| CMIM_STD, CMIM_HI, CMOM | +2.656e-14 F at 100×100 µm | derived fringe `cjsw = ε₀·dᵢ` × 400 µm perimeter (Phase 3f, `78f6f68`) |
| CFRINGE | +1.656e-14 F | the same +2.656e-14, minus the card's old hand-set `cjsw = 2.5e-11` (1.0e-14 F) |

**Record correction.** The old CFRINGE `cjsw = 2.5e-11` was zeroed in Phase 3e (`a2a20d2`,
CFRINGE −0.55 % at the golden geometry), while that phase's handoff reported capacitor nominals
unchanged, and Phase 3f's handoff said `cjsw` was 0 on every card before it. Today's value is the
derived one either way; only the history was misstated.

## D-2026-12-21-3 — shared variables are set, never summed

**Decision.** In every preset and in full-control mode (`case = -1`), a global variable read by
several selected groups sits at **±3** when all of them pull it the same way, and at **typical
(0)** with a recorded conflict when they disagree. Implemented in `tools/build_corners.py`
(presets) and `tools/gen_models.py` (the generated `case = -1` expression counts the groups
pulling each way). `run_corners.py` now asserts it exactly: each family preset must equal
selecting that device's group alone.

**Evidence.** The generator summed agreeing pulls. FF put `DL_POLY` at −24σ (eight MOS groups ×
−3), `DW_ACT_LV` at +18σ and `TOX_*` at −6σ. A drawn 0.18 µm NMOS1V8 became a 0.100 µm device
with **2.12×** the typical current (SS: 0.260 µm, 0.58×). Set, FF is 0.170 µm and **+19 %**,
SS 0.190 µm and −16 %, consistent with a real process. One die has one poly CD; a variable
counted eight times is not a pessimistic corner.

**Replaces.** The "Phase 0 reply" rule ("the sum carries it … reported, not rescaled"). The
governing brief §3.4 already said shared variables are *set*. Conflict handling stays at
typical rather than the brief's "last-listed wins", which would make a preset's meaning depend
on list order. FF/SS Mahalanobis goes from 40.0 to 24.2 (`3·√65`).

**Also fixed.** Conflicts were detected from the groups' *selection* signs (fast vs slow), not
from the direction each pulls the variable, so two groups both selected "hi" but pulling a
shared variable opposite ways would have partly cancelled with no conflict reported. They are
now detected from the pull.

## D-2026-12-21-2 — native process MC retired; process MC runs only through the driver (Chris)

**Decision (Chris, 2026-12-21):** retire native `PROC_ON=1`. Process MC goes only through
`tools/mc_driver.py`; results made with native mode regenerate in Phase 7.

**Mechanism that replaces it.** Each process variable has a numeric input in the `.inc`,
`.param ZP_<VAR>=0`, and `Z_<VAR> = {corner z + ZP_<VAR>}`. The driver sets `ZP_*` by
`alterparam`; nothing is drawn inside ngspice. A numeric input is required, not a style choice:
`alterparam` reaches only a `.param` whose value is a plain number. On `Z_TOX_50` (a `{…}`
expression) it reports "parameter not found", and a top-level duplicate `.param` does not
override the `.inc`'s definition. Verified: `alterparam ZP_TOX_50=2` + `reset` moves `tox` on
NMOS5V0_INT and PMOS5V0_INT to the same 11.2965 nm = 11·e^(2·0.0133); `ZP_DL_POLY=-1.5` moves
both instances' L by the same −4.995 nm; `case=1` with `ZP_*=0` restores the FF corner exactly.

`PROC_ON` is removed from the `.inc` (no shim). A deck that still sets it now runs typical, so
the driver and `corner_sweep.py` refuse any deck that mentions `PROC_ON`, and preflight checks
the repository for it (Phase 5). The ~930 committed characterization decks that carry the
inert `.param PROC_ON=0` regenerate in Phase 7.

### The original finding (kept as evidence)

**Finding.** ngspice-45 re-evaluates a top-level `.param x={AGAUSS(0,1,1)}` at **every point of
use**: each subckt instance, each `.param` inside a subckt and each `.model` card gets its own
number. Verified on a five-use minimal deck (five different values) and on the PDK:

- **13 variables read inside wrappers** (`DL_POLY`, `DW_ACT_LV/HV`, `RSH_GATE`, `RHEAD_*`,
  `BV_*`) are drawn **per instance**. Two identical NMOS5V0 under `PROC_ON=1 MM_ON=0` get
  different L and W every run: a **0.52 %** pair current spread from process alone, against
  0.83 % for the real mismatch.
- **19 variables read by two or more cards or derived params** (`TOX_*`, `JS_MOS`, `CDEN_*`,
  each DMOS `RDSW`) lose their correlation: NMOS5V0 and PMOS5V0 draw different oxide thickness
  in the same run (10.91 vs 11.27 nm).

Corners (`PROC_ON=0`) and local mismatch (`MM_ON=1`, per-instance by design) are unaffected.
No netlist construct can make ngspice draw once and keep it, so the fix is the Phase 4 driver,
which supplies each `Z_*` as a number through `alterparam`. Results produced with it
(`circuits/delay_pulse_design` MC, `current_mirror_char` procmm, `examples/03_monte_carlo.cir`,
`pdk_validation/baselines/mc_baseline_v2.2.json`, the transmission-gate `proc_on` runs) are
contaminated and regenerate in Phase 7.

The process-axis regression now **fails** on this (an exact zero test) instead of warning.

## D-2026-12-21-1 — regression checks re-expressed for the v3 conventions

Four simulation regressions had gone red or stale without being reported. The handoffs counted
only the static tooling checks as "green":

- **`transients/mismatch_corner.cir`** expected a current ratio computed for the retired 3σ
  convention and `A_VT = 13.5 mV·µm`. It now checks the knob *mechanism* read off the inner
  device (non-zero, exactly antisymmetric, right direction for vth, W, L) and carries no
  coefficient. Negative controls: a dropped knob, an asymmetric knob, a wrong sign and a
  misspelled knob each fail. The magnitude contract against `stat_model.json` belongs to the
  Phase 5 liveness gate. Measured: `Z_VT = 1` moves vth by 1.884717 mV = `5.96/√10`, exactly.
- **`run_mc.py`** hard-coded `AGAUSS` N = 3 and had no β term. Intended σ is now measured per
  term from the deterministic knobs, so neither a sensitivity nor a σ convention is assumed, and
  each drawn vth, W and L is read back and checked on its own. Tolerance is 4 standard errors of
  a sample σ (20 % at N = 200). Controls: a 3× too-small vth draw, a missing β draw and shared
  draws each fail. Measured σ(log I1/I2) 0.79–0.83 % against 0.826 % expected.
- **`run_corners.py`** assumed `case 1` = everything fast. The presets are modular, so each
  probe is now checked under its own family's presets, under presets that must not reach it
  (exactly zero), and against the set-not-sum invariant. 76 checks.
- **CI** ran the MC step as informational (`continue-on-error`), which hid both MC defects. It
  now gates.

**Tooling trap found on the way:** ngspice resolves a `.lib`'s relative `.include` against the
current directory, not the `.lib`'s folder. A negative control run from the repo silently loads
the repo's `.inc`. Every `--lib` option now runs ngspice from the library's folder.
