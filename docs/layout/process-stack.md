# AutoHV BiCMOS180 — process stack for layout (phase L1 draft)

Status: **draft for Chris's review**, 2027-01-02 (D-2027-01-02-3). This is the physical process
that the layout, DRC, LVS and extraction decks will describe. Every number here has to agree
with what the device models already assume. Where a number is new, it is marked **[proposed]**
with its basis. Where the models and a realistic stack disagree, the section "What the stack
says about the models" lists the conflict. None of those conflicts has been resolved in the
models yet.

Variant: **bulk p-substrate, deep-trench isolation (DTI) over an n+ buried layer, three AlCu
metals, and a thick Cu RDL.** Junction isolation is a later option (see "Variants" below). SOI
is a separate PDK (`docs/backlog/FUTURE_soi_pdk.md`).

---

## 1. Cross-section, bottom up

| # | Region | Value | Basis |
|---|---|---|---|
| 1 | p-substrate | 20 Ω·cm (≈ 6.6e14 cm⁻³) **[proposed]** | The buried-layer-to-substrate junction must hold the 200 V class with margin. Planar BV is 337 V at 1e15 cm⁻³, 249 V at 1.5e15 and 201 V at 2e15 (Sze–Gibbons). At 20 Ω·cm it is ≈ 460 V. The depletion reaches 16 µm at 200 V, so substrate contacts must stay that far from high-side tubs. |
| 2 | NBL (Sb) | ≈ 30 Ω/□, 2–3 µm after drive **[proposed]** | Collector buried layer for NPN_HV and PNP_HV, and the floor of every DTI tub. Usual BCD values. |
| 3 | p-epi | 7 µm **[proposed]** | Must hold the RESURF drift depletion of the 200 V class vertically. Typical of 200 V-class lateral BCD. |
| 4 | DTI | 1.0 µm wide, oxide-lined and poly-filled, ≈ 12 µm deep (through epi and NBL, into the substrate) **[proposed]** | 200 V across the two 0.5 µm liners is 2.0 MV/cm. The spacing does not depend on voltage; that is the reason to choose DTI. |
| 5 | HV wells and drifts | NDRIFT / PDRIFT at N_d = 1e17·(20/BV) cm⁻³ per class; PBODY; HV n-well and p-well | **Already in the models**: the cjo, Cgd-shape and X_RD derivations all use this doping (D-2027-01-01-1, D-2027-01-02-2). |
| 6 | LV wells | n-well and p-well, retrograde | BSIM cards: nsub = 5.5e16 (1.8 V) … 2e16 (12 V). |
| 7 | STI | 350 nm **[proposed]** | 0.18 µm convention. Also the field-plate dielectric of the LDMOS (see §4). |
| 8 | Gate oxides | 4.25 / 6.75 / 11 / 31 nm | **From the cards** (`tox`: 1.8 / 3.3 / 5 V plus all VDMOS / 12 V). Four oxides, i.e. three extra masks beyond the core. |
| 9 | Gate poly | 180 nm, silicided except over resistors | Core convention. |
| 10 | HR poly implant and silicide block | for RPOLY_HI / RPOLY_LO | Sheet values are in the resistor cards. |
| 11 | n+/p+ S/D | xj 0.14–0.5 µm by device | From the cards (`xj`). |
| 12 | Contacts | W plugs | Core convention. |

## 2. Back end: three AlCu metals and a thick Cu RDL (conventional values) **[proposed]**

| Layer | Thickness | Sheet | Notes |
|---|---|---|---|
| ILD0 (PMD) | 0.8 µm | — | |
| M1 | 0.55 µm AlCu | ≈ 53 mΩ/□ (ρ = 2.9 µΩ·cm) | |
| IMD1 | 0.9 µm | — | |
| M2 | 0.55 µm AlCu | ≈ 53 mΩ/□ | |
| MIM | SiN between a CTM plate and M2. CMIM_STD 1 fF/µm² needs 62 nm; CMIM_HI 2 fF/µm² needs 31 nm or a stacked MIM | — | The densities come **from the cards** (`CJA` 1e-3 and 2e-3 F/m²). |
| IMD2 | 0.9 µm | — | |
| M3 (top Al) | 0.9 µm AlCu | ≈ 32 mΩ/□ | Bond pads that are not on the RDL. |
| Passivation | 1.0 µm oxide/nitride | — | |
| Polyimide | 5 µm | — | Stress buffer and RDL dielectric. |
| Cu RDL | 5 µm Cu | ≈ 3.5 mΩ/□ | Power routing, bond-over-active, large-LDMOS source/drain busses. |

**HV field in the back end.** 200 V across one 0.9 µm IMD is 2.2 MV/cm. That is above a
conservative long-life limit of about 1 MV/cm at 150 °C, so the rules will need:
- HV-net-to-LV-net spacing that scales with voltage, both laterally and vertically;
- no 200 V net crossing a 0 V net across a single IMD without a spacer layer.

These are rules real HV processes have, derived in phase L2.

## 3. Device construction in the DTI process

Every device sits in a tub bounded by DTI at the sides and NBL or substrate below. That is
where the new pins come from.

| Device | Tub | Pins today → proposed (D-2027-01-02-3) |
|---|---|---|
| LV CMOS (1.8/3.3/5/12 V) | shared p-epi pocket over NBL, with n-wells inside | `d g s b` → `d g s b sub`. The pocket is the NMOS body, so `b` is the pocket. |
| NDMOS / PDMOS 20–200 V | one tub per device (or per array); NBL tied to drain (N) or source (P) | `d g s` → `d g s b sub`. The body is usually tied to the source in layout, but the pin is explicit. |
| DNMOS20V | same as NDMOS | `d g s` → `d g s b sub` |
| NPN_HV / NPN_LV | NBL is the collector buried layer | `c b e` → `c b e sub` |
| PNP_HV / PNP_LAT | n-tub base over NBL | `c b e` → `c b e sub` |
| Diodes / zeners | own tub | `a c` → `a c sub` |
| Resistors / caps | over STI or inside a well | `p n` → `p n sub`. For poly, MIM and MOM this is the capacitance to substrate. |

What the `sub` pin carries in the DTI variant:
- the tub-floor junction (NBL / p-sub) with its voltage-dependent capacitance and
  breakdown;
- the trench-sidewall oxide capacitance.

The junction-isolated variant would hang the parasitic bipolars on the same pins instead.

## 4. What the stack says about the models (the first things layout uncovers)

1. **`cgdmin` assumes a field plate on 44 nm oxide (4 × 11 nm).** If the LDMOS field plate sits
   on STI, as it usually does, the plate dielectric is about 350 nm: 0.10 fF/µm² instead of
   0.79. The P4-2 caveat already named the 4× ratio as the assumption. A realistic stack needs
   one of two things:
   - a thin step oxide under the plate (some LDMOS have one: an extra mask, 40–80 nm); or
   - `cgdmin` about 8 × lower.

   This sets the Miller charge at high Vds, so it is worth deciding deliberately. It is a
   device-construction question for Chris.
2. **Self-heating assumes open bulk silicon.** The thermal ladder spreads heat in a
   hemisphere. In a DTI tub the trench oxide (k ≈ 1.4 W/m·K) confines lateral spreading to the
   tub down to the NBL, so a small isolated device runs hotter than the ladder says. The tub
   geometry from the p-cell can fix this: a 1-D section through the tub depth, then spreading
   below it.
3. **The cell-pitch ladder fits the drift.** RESURF at about 15 V/µm needs 1.3–13.3 µm of
   drift for 20–200 V. The ladder (5 / 7 / 9 / 11 / 15 / 22 µm) leaves about 4–9 µm for
   source, body contact, channel and drain contact. That is plausible, and the LDMOS p-cell
   will check it line by line.
4. **MOM/fringe capacitance density depends on the metal count.** CMOM 0.35 fF/µm² is
   plausible for three metals. It moves with any metal option.
5. **Substrate depletion.** It reaches 16 µm at 200 V, which sets a substrate-contact keep-out
   around high-side tubs and gives the `sub` pin's capacitance its bias dependence.

## 5. Variants and reuse

| Change | What moves | Reuse |
|---|---|---|
| Metal option (e.g. 4LM, a thicker top Al, no RDL) | layer map, metal/via rules, extraction tech, via stacks in p-cells, pad/RDL and EM rules, MOM density | ≈ 90–95 % |
| Junction isolation instead of DTI | tub construction, voltage-scaled spacing rules, the `sub`/`tub` parasitics in every wrapper (substrate PNP, lateral NPN, injection, tub C(V)), latch-up and guard-ring rules, p-cells, LVS | device physics ≈ 70–80 %, tooling ≈ 90 %, rules/p-cells/LVS ≈ 40–50 % |
| SOI | a different PDK | tooling and LV physics only |

## 6. Plan

- **L1:** this stack plus a layer map, as a KLayout `.lyp` and `.lyt`.
- **L2:** design rules with their physics basis, including the HV rules, as a KLayout DRC deck.
- **L3:** p-cells (LDMOS 200 V and 5 V MOS first), plus LVS in KLayout and Netgen.
- **L4:** extraction (Magic, with FasterCap for the HV coupling); post-layout simulation of
  the 200 V level shifter.
- **L5:** layout-driven model terms: the `sub`/`tub` parasitics, the DTI-aware thermal
  network, thermal coupling, and EM current limits in `soa_check.py`.
