# Gated-diode (gate-edge) drain breakdown — study, not adopted

D-2026-12-26-6. The question: can this PDK lower the BSIM3 drain/source junction
breakdown at the gate edge (the gated-diode effect, Grove, Leistiko & Hooper 1967), with
values derived from the cards' own data, the way the junction BV itself is derived?

**Answer: no.** The gate-edge breakdown is set by the drain doping profile under the gate
(LDD / graded drain), and no card carries it. The two profiles tried below give BV values
70 % apart, and both fall below the device's own Vds absolute-maximum rating. The PDK
therefore models no gate-edge lowering.

## Method

`gated_diode_2d.py` is a 2D cross-section through the drain edge:
- n+ drain whose edge is a quarter circle of radius xj about the gate edge;
- gate (n+ poly) over the channel side at V_G, oxide tox, no electrode over the drain;
- nonlinear Poisson with Boltzmann carriers, reverse-bias quasi-Fermi levels;
- breakdown where the Okuto–Crowell ionisation integral along field lines reaches 1
  (the same coefficients that give the BV temperature coefficient).

`cylinder_exact.py` is the 1D radial reference with the same coefficients.

## Runs (NMOS5V0 card: nsub 2.8e16, xj 0.26 µm, tox 11 nm)

| Case | BV (V) |
|---|---|
| Exact cylinder, r = xj (`cylinder_exact.py`) | 17.57 |
| 2D, no gate (validation) | 17.47 (−0.6 %) |
| 2D, abrupt 1e20 drain, V_G = 0 | 3.70 |
| 2D, abrupt drain, V_G = 2 V | 5.70 (slope 1.00, Grove's thin-oxide limit) |
| 2D, abrupt drain, V_G = 5 V | 0.50 — the local-field model failing in a few-nm layer |
| 2D, Gaussian-diffused drain, no gate | 17.60 |
| 2D, Gaussian-diffused drain, V_G = 0 | 6.33 |

The rated Vds absolute maximum of NMOS5V0 is 7.0 V. A real 5 V NMOS survives it,
which needs a lightly doped drain extension the cards do not describe. At these fields
(1.5–2.9 MV/cm in a layer a few nm thick, next to the oxide) the drain current is
gate-induced drain leakage (band-to-band tunnelling), not avalanche, and a local-field
avalanche model overstates it.

## A side finding on the committed BV

The exact cylinder (17.57 V) and the exact plane (29.84 V) give a cylinder/plane ratio of
0.589 for this card. Sze–Gibbons' closed form, which the generator then used, gives 0.487.
On the Sze plane scale the exact cylinder is 16.3 V against the 13.49 V shipped, so the
committed junction BVs were about 17 % conservative (low). Chris ruled to switch:
since D-2026-12-27-1 `gen_wrappers.py` computes this exact ratio itself (`_oc_cyl_bv`;
0.585 there for NMOS5V0, 16.22 V; the 0.7 % gap to this script is grid and ε_Si), and
takes the tempco from the same cylindrical-edge integral.

## Reproduce

    python cylinder_exact.py
    python gated_diode_2d.py 2.8e16 0.26 11 none 0 2 5
    GRADED=1 python gated_diode_2d.py 2.8e16 0.26 11 none 0

About 40 s per bias point.
