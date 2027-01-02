# Future: an SOI high-voltage PDK (not AutoHV)

Recorded 2027-01-02 (D-2027-01-02-3). AutoHV stays **bulk + deep-trench isolation**; Chris
worked with an SOI process in a later role and would like a PDK that reproduces what designing
on SOI is like. This is a separate PDK, not an option of AutoHV, because the buried oxide
changes the physics of almost every device:

- **Self-heating.** The buried oxide (k ≈ 1.4 W/m·K against 148 for Si) makes Rth several
  times larger. AutoHV's footprint Rth assumes heat spreads into bulk silicon.
- **Back-gate effect.** The handle wafer acts as a second gate under the device: Vth and the
  drift depletion depend on the substrate bias, which makes RESURF a 2-D design problem.
- **No junction to substrate.** No substrate PNPs, no latch-up, no substrate injection.
  Instead there are capacitive coupling through the BOX and floating-body effects (kink,
  history effects) in partially depleted devices.
- **HV rating.** Vertical breakdown is set by the BOX thickness and the silicon film rather
  than by a junction.
- **Layout.** Trench-to-BOX tubs give dense, voltage-independent spacing; substrate contacts
  and handle biasing become rules of their own.

What AutoHV would carry over: the tooling (generators, characterization harness, regen, SOA
and result scans, statistics framework) and the oxide/channel physics of the LV devices. The
device wrappers, the HV cards and the thermal network would be new.
