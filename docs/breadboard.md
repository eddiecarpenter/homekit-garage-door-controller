# Breadboard layout

**This describes the breadboard as it was actually built and bench-tested on
2026-11-05, with a CW-025 relay module.** The design has moved on twice since:
the relay is gone (Q1 switches the opener's wall-switch pair directly) and C2
has been dropped. Those changes are in [circuit design](circuit.md).

It is kept as a record rather than corrected, because a bench test is only
worth anything if it describes the thing that was on the bench. If you are
building today, read `hardware/circuit.py` and
`hardware/snapboard/BUILD-CHECKS.md` instead — those are generated from the
current design and machine-verified.

Two stages. Stage 1 needs almost nothing and gets the firmware written. Stage 2
adds the real relay drive and the sensor front end.

## A note on the ESP32 and breadboard width

ESP32 dev boards are notoriously wide — most leave at most one usable row of
holes on each side of a standard breadboard, and some overhang completely. The
exact figure varies between 30-pin and 38-pin boards and between revisions, so
measure yours rather than trusting any layout that claims otherwise.

This layout sidesteps the problem: **the ESP32 goes on its own breadboard (or
its own end of a long one) and everything else goes on a second board**, joined
by jumpers to the power rails and four signals. Nothing below depends on how
wide your dev board happens to be.

## Build order

Staged so that nothing can move the garage door until the firmware is proven.

### Before any wiring

1. **Check the board's silkscreen.** Confirm GPIO 26, 32, 33 and 23 exist and
   note where. 30-pin pinouts vary between manufacturers and
   [Config.h](../src/Config.h) has those numbers in it.
2. **Set the relay module's jumper to HIGH-LEVEL TRIGGER.** With a low-level
   module the hardware pull-down holds the relay *on* through boot.

### Stage 1 — ESP32 and an LED

ESP32, a 330 ohm resistor and an LED from GPIO 26 to GND, USB cable. Nothing
else. Flash, pair in the Home app, and tapping the tile should pulse the LED
for half a second. That proves the entire HomeKit path.

### Stage 2 — sensor inputs

Add both channels: 100 ohm series, 1 k pull-up to 3V3, 100 nF to GND.
Simulate the switches with bare jumpers — touch one to GND and the Home app
should show *Closed*, lift it and *Open*. This exercises the whole state
machine, including external-operation detection and the travel timeout, with
no moving parts.

### Stage 3 — the relay

Power the module from VIN, drive IN from GPIO 26, fit the 10 k pull-down.
Run the [bench test](circuit.md#bench-test-before-it-goes-near-the-opener)
before the opener terminals are touched.

On a USB-powered board VIN comes through a diode and may sit near 4.7 V rather
than 5 V. A 5 V relay normally pulls in fine; if it clicks unreliably, feed the
module from the charger directly instead of through the ESP32.

### Stage 4 — the opener and the rail

Only after the bench test passes.

## Stage 1 — firmware development

Everything in the state machine can be written and debugged with this:

| Connection | Part |
|---|---|
| GPIO 26 → LED anode | via a 330 ohm resistor |
| LED cathode → GND | |
| GPIO 32 | bare jumper — touch to GND to simulate the closed reed |
| GPIO 33 | bare jumper — touch to GND to simulate the open reed |
| GPIO 23 | bare jumper — touch to GND for pairing and factory reset |

An ESP32, one LED, one resistor, three wires. No relay, no transistor, no reed
switches, nothing connected to the garage door. The LED shows you every pulse,
and touching the jumpers to ground reproduces every state transition including
the awkward ones — a jam, an obstruction reverse, somebody using the wall
button.

Leave the LED fitted when you move to stage 2. A relay you can see as well as
hear is worth the two components.

## Stage 2 — the full circuit

### Stages 1-2 need no 5 V rail

With an LED standing in for the relay, nothing on the board needs 5 V. Wire the
right-hand rails only and leave the left red rail empty. 5 V arrives at stage 3
with the relay module.

Parts for stages 1-2: 330 R, LED, 2x 100 R, 2x 1 k, 3x 100 nF, 100 uF, 10 uF,
push button. The 10 k pull-down belongs to the relay and is not needed yet.

### Power rails

The ESP32 straddles the centre channel, so the left and right rails are
independent. Use that:

| Rail | Carries | Fed from |
|---|---|---|
| Left red | 5 V | `VIN` — J1 pin 15 |
| Left blue | GND | `GND` — J1 pin 14 |
| Right red | 3.3 V | `3V3` — J2 pin 15 |
| Right blue | GND | `GND` — J2 pin 14 |

**Link the two blue rails** with a jumper.

Do not use the kit's power supply module — see below.

### Identify the resistors by measuring them

Needed: **100 R x2**, **1 k x2**, **10 k x1**, **330 R x1**. Measure them with
the multimeter rather than reading five-band colour codes out of a kit bag.

### Connections

Unplug USB before wiring. Pin names are as silkscreened on the board.

| # | From | Through | To |
|---|---|---|---|
| 1 | `D26` (J1-9) | 330 R | LED long leg; LED short leg to GND |
| 2 | `D32` (J1-6) | — | sense node A |
| | sense node A | 1 k | right red rail (3V3) |
| | sense node A | 100 nF (`104`) | GND |
| | sense node A | 100 R | node B — bare jumper, touch to GND to simulate |
| 3 | `D33` (J1-7) | — | sense node C, then as above with its own 1 k / 100 nF / 100 R |
| 4 | `D23` (**J2-1**, top of the right header) | button | GND |
| | `D23` | 100 nF | GND |
| 5 | right red rail | `C1` 100 uF | GND — **polarised**, stripe and short leg negative |
| | right red rail | `C2` 10 uF | GND — the kit part is an electrolytic and so **polarised**, though `circuit.py` specified a ceramic. `C2` was dropped from the design entirely on 2026-11-28 |
| 6 | left red rail (5 V) | — | relay module `VCC` |
| | GND | — | relay module `GND` |
| | `D26` node | — | relay module `IN` |
| | `D26` node | **10 k** | GND — keeps the relay off through boot |

Leave the relay module's `COM` and `NO` screw terminals disconnected until the
bench test passes. Check its jumper is set to **HIGH-level trigger**.

The LED stays fitted as a visual indicator of every pulse.

### Sensors

Either plug the real reed switches in, or simulate them with jumpers:

| Reed | From | To |
|---|---|---|
| Closed | `a24` | GND |
| Open | `a32` | GND |

Shorted to ground means "door is at this limit", matching the real contacts
with their magnets present.

### The relay

Its pads sit at (0, 0), (1.95, ±6) and (14.2, ±6) mm, which are not multiples
of 2.54, so **it will not plug into a breadboard**. Solder flying leads to the
coil pins and bring them to the bottom red rail and `a12`.

Leave the contact leads disconnected until the bench test passes.

## Before connecting anything to the opener

Run the [bench test](circuit.md#bench-test-before-it-goes-near-the-opener).
The step that matters is the first one: a meter across the relay contacts while
you reset the board repeatedly, confirming they never close. That is what
proves the door cannot open on a reboot.
