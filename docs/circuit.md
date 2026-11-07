# Circuit Design

## The decision that matters most

**Drive the relay with a discrete transistor, not a prebuilt relay module.**

Nearly every cheap relay module sold for Arduino is **active-LOW**: the relay
energises when its `IN` pin is pulled *low*. Combine that with the 10 k
pull-down this design needs on the drive line and you get a circuit that
energises the relay on every power-up and every reset — which means the garage
door opens by itself whenever the ESP32 reboots. A 300 ms boot window is more
than enough to trigger the opener.

The failure is repeatable and obvious on a bench, so it is not a hidden trap.
But it depends entirely on which module you happen to buy, and the polarity is
often undocumented or silkscreened wrong. Five discrete components cost about
$1.50 and remove the ambiguity completely: the transistor is unambiguously
active-HIGH, so the pull-down holds the relay off by construction, through boot,
reset and brownout alike.

If you would rather use a module, see [Module alternative](#module-alternative)
below — it is acceptable, but it carries a mandatory bench test.

## Power distribution

```
   5 V USB supply
        │
        ├──────────────────► ESP32  VIN
        │                      │
        │               [onboard AMS1117 LDO]
        │                      │
        │                    3.3 V ──┬──► ESP32 logic
        │                            │
        │                          C1 ∥ C2        100 uF electrolytic
        │                            │            10 uF ceramic
        │                           GND
        │
        └──────────────────► K1 relay coil (+)

   GND ─── common to ESP32 GND, relay emitter, sensor returns, cable shield
```

The relay coil runs from **5 V, not 3.3 V**, deliberately. A 5 V coil draws
about 71 mA, and taking that through the board's onboard LDO alongside the
ESP32's own consumption would push roughly 240 mA through a regulator already
dropping 1.7 V. It would survive, but it would run hot for no reason. Off the
5 V rail it costs the regulator nothing.

C1 and C2 go as physically close to the `3V3` pin as you can manage. The radio
draws 250-500 mA in bursts of a few milliseconds and a USB cable cannot supply
that; without local storage you get intermittent resets that read exactly like
firmware bugs.

## Relay drive

```
                    +5 V
                      │
                      ├──────────────┐
                      │              │
                 ┌────┴────┐        ─┼─  D1  1N4148
                 │ K1 coil │         │    banded end (cathode) to +5 V
                 │ 5 V     │         │    anode to collector
                 │ ~71 mA  │         │
                 └────┬────┘         │
                      │              │
                      ├──────────────┘
                      │
                      │  collector
                 ┌────┴────┐
   GPIO 26 ──[R1]┤   Q1    │  2N3904
      1 k    │   └────┬────┘
             │        │  emitter
           [R2]       │
           10 k       │
             │        │
            GND ──────┴── GND


   K1 contacts (dry, isolated from everything above):

      COM ──────────────────► DoorWorks  COM
      NO  ──────────────────► DoorWorks  WALL SWITCH
```

| Part | Value | Why |
|---|---|---|
| Q1 | 2N3904 NPN | 200 mA collector rating against a 71 mA coil. BC337 if you want more margin |
| R1 | 1 k | Base current = (3.3 - 0.7) / 1 k = 2.6 mA. With hFE ~100 that drives 260 mA worth of capability |
| R2 | 10 k | Holds the base at 0 V whenever GPIO 26 is high-impedance — boot, reset, brownout |
| D1 | 1N4148 | Flyback. The coil is an inductor; without this the collapsing field puts a destructive spike across Q1 |
| K1 | SRD-05VDC-SL-C | 5 V coil, SPDT, 10 A contacts. Wildly over-rated for a signal-level contact closure, which is fine |

**R2 is the safety component.** An ESP32 GPIO is high-impedance until firmware
configures it, which is several hundred milliseconds after power-on. Without R2
the base floats and Q1's state is undefined. With R2 the relay is guaranteed
de-energised from the instant power arrives.

**D1 orientation is easy to get wrong.** The banded end goes to +5 V. Backwards,
it shorts the 5 V rail through the coil when the relay is off.

The relay contacts are galvanically isolated from the coil, so no fault
anywhere in this circuit can put a voltage into the opener. That isolation is
the reason for using a relay at all rather than pulling `WALL SWITCH` down with
a transistor directly.

## Reed switch inputs

Two identical channels.

```
                   3.3 V
                     │
              [~45 k internal pull-up]
                     │
   GPIO 32 ──────────┬──────[R3 1 k]───○    ○─────┐
                     │                  reed       │
                  [C3 100 nF]          (closed)    │
                     │                             │
                    GND ◄───────────────────────────┘

   GPIO 33 ── same, with R4 / C4, to the open reed
```

| Part | Value | Why |
|---|---|---|
| R3, R4 | 1 k | Limits current into the GPIO's protection diodes if the cable picks up a transient or takes an ESD hit |
| C3, C4 | 100 nF | 100 us RC with R3 against fast transients. Software debounce handles contact bounce |

Logic, using the ESP32's internal pull-up:

```
   magnet present -> reed closed -> pin pulled to GND -> reads LOW -> door at that limit
   magnet absent  -> reed open   -> pull-up holds high -> reads HIGH -> door not at that limit
```

This fails safe. A severed cable, a disconnected terminal or a dead reed all
read HIGH, which means "not at this limit" — so a broken closed-sensor reports
the door as *not closed*. The system errs toward telling you the garage might be
open, never toward falsely telling you it is shut.

The cable shield's drain wire lands on GND **at this end only** — on the PCB it
shares `J4`/`J5` pin 2 with the switch return rather than getting a pin of its
own. See the shield
termination section in [hardware.md](hardware.md).

## Control button

```
   GPIO 23 ──────┬──────○    ○──── GND
                 │      momentary
              [C5 100 nF]          breadboard only - not on the PCB
                 │
                GND
```

Internal pull-up, active low. HomeSpan uses this for pairing and factory reset
and does its own debouncing: the control button is polled as
`triggered(3000, 10000)`, and `PushButton` only records a press once the pin
has read pressed continuously past that first threshold, with every bounce
restarting the timer. A press has to be held for three seconds before anything
registers, so bounce of a few milliseconds is not a problem a capacitor needs
to solve.

**C5 is on the breadboard and not on the PCB**, and that is deliberate rather
than an oversight. It was wired on the breadboard before the HomeSpan timings
were read, it does no harm there, and the bench test of 2026-11-05 ran with it
fitted. The PCB leaves it off. If you are comparing the two and wondering what
happened to it, this is the whole answer.

C3 and C4 stay on both, and that is not an inconsistency: they sit on wires
running the length of the garage to switches on the rail, so they filter
picked-up noise rather than contact bounce.

## Status LED

GPIO 2, the onboard LED on a DevKitC. No external components. HomeSpan drives it
to indicate Wi-Fi and pairing state.

## Netlist

**Superseded. This is the original discrete design and it is kept as a record
of it, not as a description of what gets built.** It still shows `Q1`, `R1`,
`D1` and `K1`, which moved onto the CW-025 module; reed switches, which became
KW12-3 microswitches; and `C5`, which the PCB leaves off. Three design changes
behind.

The authoritative connection record is now generated and machine-verified:
`hardware/circuit.py` is the source, `hardware/garage-controller.net` is the
netlist extracted back out of the schematic, and `gen_kicad.py` fails if they
disagree. Read those.

| From | To | Notes |
|---|---|---|
| USB 5 V | ESP32 `VIN` | |
| USB 5 V | K1 coil (+) | |
| USB 5 V | D1 cathode | banded end |
| USB GND | ESP32 `GND` | common ground |
| ESP32 `3V3` | C1 +, C2 | mount close to the pin |
| ESP32 `GPIO26` | R1 | |
| R1 | Q1 base | |
| Q1 base | R2 | |
| R2 | GND | |
| Q1 collector | K1 coil (-), D1 anode | |
| Q1 emitter | GND | |
| K1 `COM` | DoorWorks `COM` | |
| K1 `NO` | DoorWorks `WALL SWITCH` | |
| ESP32 `GPIO32` | R3, C3 | |
| R3 | closed reed, core 1 | |
| closed reed, core 2 | GND | |
| ESP32 `GPIO33` | R4, C4 | |
| R4 | open reed, core 1 | |
| open reed, core 2 | GND | |
| C3, C4, C5 | GND | |
| ESP32 `GPIO23` | button, C5 | |
| button | GND | |
| Cable shield drain | GND | controller end only |
| DoorWorks `+24VDC` | not connected | |

## Prototyping on a breadboard

Build it on a breadboard first. Fifteen components, and you want to be able to
change pin assignments and pulse timing without a soldering iron.

**You do not need the relay to write the firmware.** Put an LED and a 330 ohm
resistor on GPIO 26 in its place. The whole state machine — pulse timing,
travel timeouts, debouncing, external-operation detection, the HomeKit service
— is exercisable with an LED and two jumper wires you touch to ground to stand
in for the reed switches. Every transition, including the awkward ones (jam,
obstruction, someone pressing the wall button), can be reproduced at a desk
rather than up a ladder.

**The relay does not fit a breadboard.** Its pads sit at (0, 0), (1.95, +/-6)
and (14.2, +/-6) mm, which are not multiples of 2.54, so the pins do not line
up with the holes. Solder flying leads to it, or use a relay module for the
bench.

Order of work:

1. Breadboard with an LED on GPIO 26 — write and debug the firmware
2. Add the real relay on flying leads, run the bench test below
3. Stripboard or PCB for the permanent install

**Do not leave a breadboard in the garage.** Spring contacts oxidise and
loosen, and the opener shakes the ceiling on every cycle. Most intermittent
connections there fail safe: a dropped reed wire reads as not-closed, a dropped
base wire leaves Q1 off. The exception is **R2 working loose**, which leaves
Q1's base floating and its state undefined. Solder that one even on a
prototype.

## Bench test before it goes near the opener

Do all of this on the bench with the opener terminals **not** connected.

1. Power up with firmware that does nothing. Confirm with a multimeter across
   K1's `COM` and `NO` that the contacts are **open**. Then reset the board
   several times and confirm they stay open throughout. This is the test that
   matters — it proves the door cannot open on a reboot.
2. Drive GPIO 26 high manually. The relay should click and `COM`-`NO` should go
   to continuity.
3. Short each reed input to ground in turn and confirm the firmware sees it.
4. Only then connect `COM` and `WALL SWITCH`.

## Module alternative

If you would rather not solder discrete parts, a 1-channel opto-isolated module
is acceptable with one mandatory addition to the bench test above.

**Determine the module's trigger polarity first**, before fitting any pull
resistor, by driving `IN` high and low with the opener disconnected and watching
which state closes the contacts. Then:

- **Active-HIGH module** — fit R2 as a 10 k pull-**down** from `IN` to GND
- **Active-LOW module** — fit R2 as a 10 k pull-**up** from `IN` to 3.3 V, and
  invert the sense in firmware

Either way, repeat bench test step 1: reset the board repeatedly and confirm the
contacts never close. Do not trust the silkscreen or the listing description.

Also confirm the module actually switches from 3.3 V logic. Many are built with
the opto LED's series resistor sized for 5 V and will not trigger reliably at
3.3 V. Modules with a separate `JD-VCC` pin let you run the coil from 5 V while
driving the input from 3.3 V logic, which is the arrangement you want.
