# Meter checks before this board gets power

Generated from `hardware/circuit.py` by `gen_checks.py`. Do not edit by
hand - correct the circuit and regenerate.

**Dev board OUT of its sockets for all of it.** Its internal connections
will mask a board fault otherwise - see the note at the top of the
generator.

## 1. Continuity: these must beep

Probe the first point, then each of the others in turn.

**+3V3** — anchor on `J2.15`, then:

- [ ] `C1.1`
- [ ] `R5.1`
- [ ] `R6.1`

**GND** — anchor on `J1.14`, then:

- [ ] `J2.14`
- [ ] `J3.2`
- [ ] `R2.2`
- [ ] `Q1.1`
- [ ] `C1.2`
- [ ] `C3.2`
- [ ] `C4.2`
- [ ] `SW1.2`
- [ ] `J4.2`
- [ ] `J4.3`
- [ ] `J5.2`

**TRIGGER** — anchor on `J1.9`, then:

- [ ] `R1.1`

**Q1_BASE** — anchor on `R1.2`, then:

- [ ] `R2.1`
- [ ] `Q1.2`

**WALL_SW** — anchor on `Q1.3`, then:

- [ ] `J3.1`

**SENSE_CLOSED** — anchor on `J1.6`, then:

- [ ] `R3.1`
- [ ] `C3.1`
- [ ] `R5.2`

**SW_CLOSED** — anchor on `R3.2`, then:

- [ ] `J4.1`

**SENSE_OPEN** — anchor on `J1.7`, then:

- [ ] `R4.1`
- [ ] `C4.1`
- [ ] `R6.2`

**SW_OPEN** — anchor on `R4.2`, then:

- [ ] `J5.1`

**BTN** — anchor on `J2.1`, then:

- [ ] `SW1.1`

## 2. Isolation: these must NOT beep

Any pair that beeps here is a solder bridge or a group carrying two
nets. Check every pair - a short between two signals is as bad as a
short across the rails, and less obvious.

- [ ] `+3V3` to `GND` — reads **100uF** through `C1`, not open and not a short
- [ ] `+3V3` to `TRIGGER`
- [ ] `+3V3` to `Q1_BASE`
- [ ] `+3V3` to `WALL_SW`
- [ ] `+3V3` to `SENSE_CLOSED` — reads **1k** through `R5`, not open and not a short
- [ ] `+3V3` to `SW_CLOSED`
- [ ] `+3V3` to `SENSE_OPEN` — reads **1k** through `R6`, not open and not a short
- [ ] `+3V3` to `SW_OPEN`
- [ ] `+3V3` to `BTN`
- [ ] `GND` to `TRIGGER`
- [ ] `GND` to `Q1_BASE` — reads **10k** through `R2`, not open and not a short
- [ ] `GND` to `WALL_SW`
- [ ] `GND` to `SENSE_CLOSED` — reads **100nF** through `C3`, not open and not a short
- [ ] `GND` to `SW_CLOSED`
- [ ] `GND` to `SENSE_OPEN` — reads **100nF** through `C4`, not open and not a short
- [ ] `GND` to `SW_OPEN`
- [ ] `GND` to `BTN`
- [ ] `TRIGGER` to `Q1_BASE` — reads **1k** through `R1`, not open and not a short
- [ ] `TRIGGER` to `WALL_SW`
- [ ] `TRIGGER` to `SENSE_CLOSED`
- [ ] `TRIGGER` to `SW_CLOSED`
- [ ] `TRIGGER` to `SENSE_OPEN`
- [ ] `TRIGGER` to `SW_OPEN`
- [ ] `TRIGGER` to `BTN`
- [ ] `Q1_BASE` to `WALL_SW`
- [ ] `Q1_BASE` to `SENSE_CLOSED`
- [ ] `Q1_BASE` to `SW_CLOSED`
- [ ] `Q1_BASE` to `SENSE_OPEN`
- [ ] `Q1_BASE` to `SW_OPEN`
- [ ] `Q1_BASE` to `BTN`
- [ ] `WALL_SW` to `SENSE_CLOSED`
- [ ] `WALL_SW` to `SW_CLOSED`
- [ ] `WALL_SW` to `SENSE_OPEN`
- [ ] `WALL_SW` to `SW_OPEN`
- [ ] `WALL_SW` to `BTN`
- [ ] `SENSE_CLOSED` to `SW_CLOSED` — reads **100R** through `R3`, not open and not a short
- [ ] `SENSE_CLOSED` to `SENSE_OPEN`
- [ ] `SENSE_CLOSED` to `SW_OPEN`
- [ ] `SENSE_CLOSED` to `BTN`
- [ ] `SW_CLOSED` to `SENSE_OPEN`
- [ ] `SW_CLOSED` to `SW_OPEN`
- [ ] `SW_CLOSED` to `BTN`
- [ ] `SENSE_OPEN` to `SW_OPEN` — reads **100R** through `R4`, not open and not a short
- [ ] `SENSE_OPEN` to `BTN`
- [ ] `SW_OPEN` to `BTN`

## 3. Resistance: these prove the right part is in the right place

Four of these resistors look identical and two values are in play.
Swapping a 1k and a 100R leaves a board that powers up, passes every
continuity test above, and senses the door wrongly.

- [ ] `TRIGGER` to `Q1_BASE` reads **1k** (R1 — Q1 base series)
- [ ] `Q1_BASE` to `GND` reads **10k** (R2 — Q1 base pull-down - SAFETY)
- [ ] `SENSE_CLOSED` to `SW_CLOSED` reads **100R** (R3 — Closed switch series, and C3 discharge limit)
- [ ] `SENSE_OPEN` to `SW_OPEN` reads **100R** (R4 — Open switch series, and C4 discharge limit)
- [ ] `+3V3` to `SENSE_CLOSED` reads **1k** (R5 — Closed switch wetting pull-up)
- [ ] `+3V3` to `SENSE_OPEN` reads **1k** (R6 — Open switch wetting pull-up)
- [ ] `+3V3` to `GND` reads **100uF** (C1 — 3V3 bulk - CHECK POLARITY IN LAYOUT)
- [ ] `SENSE_CLOSED` to `GND` reads **100nF** (C3 — Closed sense transient clamp)
- [ ] `SENSE_OPEN` to `GND` reads **100nF** (C4 — Open sense transient clamp)

## 4. Before J3 goes near the opener

The drive is a bare NPN now, so there is no opto and no coil
between this board and the opener. Nothing here is optional.

- [ ] `Q1_BASE` to `GND` reads **10k** - R2 fitted, base held off
- [ ] `TRIGGER` to `Q1_BASE` reads **1k** - R1 fitted
- [ ] Q1's lead order confirmed by diode test, not by assuming
      E-B-C. Red probe on the base forward-conducts to both other
      leads; of those two the HIGHER reading is the emitter
- [ ] `WALL_SW` to `GND` reads open with the board unpowered. An
      NPN off is open both ways, so a reading here means Q1 is in
      backwards or its collector is bridged to ground
- [ ] Powered and idle, `WALL_SW` to `GND` is open. Watch it while
      you reset the board, press EN, and flash new firmware -
      every one of those floats GPIO26 before firmware claims it,
      and R2 is the only thing holding the door shut
- [ ] Only then connect `WALL+` and `WALL-`. Not `COM`, not
      `+24VDC` - they are the accessory supply and are not part of
      this interface
