# Circuit Design

## The decision that matters most

**There is no relay. Q1 pulls the opener's wall-switch pair together directly.**

This reverses twice. The design started discrete with a relay coil, moved to a
CW-025 opto-isolated module on 2026-11-06, and on 2026-11-28 dropped the relay
altogether. Two things forced the last change:

- **The module does not fit.** The enclosure is an HB6014, 83 x 54 x 31 mm.
  With the dev board and the controller board in there is no room for a second
  board.
- **The opener does not need one.** Its wall-switch input is a dedicated
  two-terminal pair, `WALL+` and `WALL-`, sitting at 5 V open circuit — a
  pull-up on the opener's own low-voltage side, separate from the `COM` and
  `+24VDC` accessory terminals. Measured 2026-11-28. Shorting the pair triggers
  the door, which is all a transistor has to do.

The commercial Bluetooth opener on the same door does exactly this, on USB
power, with a bare transistor.

### What it costs

**Galvanic isolation.** This is the thing the relay was for, and it is worth
stating plainly rather than burying. `WALL-` bonds the opener's low-voltage
common to this board's GND. That is tolerable only because both sides float:
the opener's control side is isolated from mains, and a USB wall adapter has
no earth reference.

It stops being tolerable the moment the board is powered from an earthed
laptop — which is exactly the configuration bench work happens in. Bench with
the relay module on a flying lead, or know that you have bonded the Mac's
ground to the opener while you do it.

### What survives the change

**R2, and the reason for it.** Nearly every cheap relay module sold for Arduino
is active-LOW, and combining that with the pull-down this design needs gives a
circuit that triggers on every power-up and reset. The discrete drive was
chosen to remove that ambiguity: an NPN is unambiguously active-HIGH, so a
pull-down holds it off by construction, through boot, reset and brownout alike.

That argument is unchanged by losing the relay. R2 is still the safety
component; it has just moved from the GPIO node to Q1's base, which is
strictly safer — see below.

## Power distribution

```
   5 V USB supply
        │
        └──────────────────► ESP32  VIN
                               │
                        [onboard AMS1117 LDO]
                               │
                             3.3 V ──┬──► ESP32 logic
                                     │
                                    C1          100 uF electrolytic
                                     │
                                    GND

   GND ─── common to ESP32 GND, Q1 emitter, sensor returns, cable shield,
           and now the opener's WALL-
```

**Nothing on this board draws 5 V any more.** The relay coil was the only load
on VIN; the transistor runs off the opener's own 5 V pull-up. `J1` pin 15 is a
no-connect and the board consumes nothing but 3V3.

C1 goes as physically close to the `3V3` pin as you can manage. The radio draws
250-500 mA in bursts of a few milliseconds and a USB cable cannot supply that;
without local storage you get intermittent resets that read exactly like
firmware bugs.

**C2 is gone** as of 2026-11-28. A 10 uF ceramic across 3V3 sounds like free
insurance, and on a soldered-down module it would be. Behind two socket pins it
is not: 20 to 50 nH of socket inductance blunts exactly the high-frequency
response a small ceramic exists for, and the dev board already carries its own
100 nF a few millimetres from the WROOM. C1's bulk works on millisecond
timescales, where socket inductance does not come into it. HomeSpan has run on
this board without C2 and without a brownout.

## Opener drive

```
                                        opener's own 5 V pull-up
                                               │
   GPIO 26 ──[R1 1k]──┬── base             ┌───┴───┐
                      │              ┌─────┤ WALL+ │  J3.1
                    [R2]             │     └───────┘
                    10 k        collector
                      │        ┌────┴────┐
                     GND       │   Q1    │  PN2222A
                               └────┬────┘
                                    │  emitter
                                    │
                     GND ───────────┴──────► J3.2  WALL-
```

| Part | Value | Why |
|---|---|---|
| Q1 | PN2222A NPN | 1 A / 40 V against a few mA at 5 V. Wildly over-rated, which is fine. Saturates around 0.3 V, which the opener reads as a closed contact |
| R1 | 1 k | Base current = (3.3 - 0.7) / 1 k = 2.6 mA. Three orders of magnitude more than the opener's pull-up can supply |
| R2 | 10 k | Holds the base at 0 V whenever GPIO 26 is high-impedance — boot, reset, brownout, and every firmware upload |

**D1 and K1 are gone.** D1 was the coil's flyback diode and there is no coil.
K1 is gone with the relay. The click you hear when the door triggers is the
opener's own motor relay, on the far side of this interface.

**R2 sits base-to-emitter, not on the GPIO node.** At the GPIO node the base
floats if either R1 or R2 goes open; at the base it floats only if R2 does. A
floating GPIO cannot drive the base either way — a high-impedance pin sources
no current, so the 10 k wins — but an open R1 joint is not hypothetical on a
hand-built board, and that is the failure that turns into a door opening by
itself.

**TO-92 lead order is not a given.** The KiCad symbol is E-B-C and the ON Semi
PN2222A matches, but kit-supplied parts marked "PN2222" or "2N2222" are
sometimes C-B-E. Identify the real part with a diode test before soldering: on
an NPN the base forward-conducts to both other leads with the red probe on it,
and of those two the **higher** forward reading is the emitter.

## Limit switch inputs

Two identical channels. These were reed switches once; they are now KW12-3
roller-lever microswitches on the rail, and the network around them changed
with them.

```
                   3.3 V
                     │
                  [R5 1 k]          wetting pull-up
                     │
   GPIO 32 ──────────┬──────[R3 100 R]───○    ○─────┐
                     │                   microswitch │
                  [C3 100 nF]              (closed)  │
                     │                               │
                    GND ◄─────────────────────────────┘

   GPIO 33 ── same, with R6 / R4 / C4, to the open switch
```

| Part | Value | Why |
|---|---|---|
| R5, R6 | 1 k | Wetting pull-up. Puts ~3 mA through the contacts, enough to break the sulphide film that forms on silver contacts switching almost no current |
| R3, R4 | 100 R | Two jobs. Holds the pin at 0.3 V when the switch closes — 1 k here would divide against R5 and sit the pin at 1.65 V, which is not a valid low. And limits C3's discharge into the closing contacts to ~33 mA, which is what stops the switch pitting itself shut |
| C3, C4 | 100 nF | Transient protection at the pin, **not** debounce |

**Why C3 survives when C5 did not.** C5 was dropped because HomeSpan's
three-second button hold made it pointless. The same reasoning does not retire
C3, and it is worth being precise about why, because the obvious argument for
C3 is the wrong one.

The obvious argument is noise immunity, and it is void: `DEBOUNCE_MS` is 50 ms
(`src/Config.h`) and a change must hold that long continuously before the
firmware accepts it. The R3/C3 time constant is 10 us. Nothing C3 filters was
ever going to fool the logic.

C3 earns its place as **ESD and transient protection**, which firmware cannot
provide. The sense pair runs the length of the garage beside an inductive
motor load, and the series resistance protecting the GPIO is only 100 R —
forced that low by the divider and wetting-current constraints above, not
chosen. 100 R alone passes most of a transient into the ESP32's clamp diodes.
C3 is roughly 1.6 ohm at 1 MHz and shunts it at the pin instead.

Raising R3 to protect the pin properly is not available: it breaks the logic
low. Lowering R5 to compensate pushes contact current up and the divider stays
wrong. The three parts are a set.

Logic, using the ESP32's internal pull-up:

```
   trolley at limit -> switch closed -> pin pulled to GND -> reads LOW  -> door at that limit
   trolley away     -> switch open   -> pull-up holds high -> reads HIGH -> door not at that limit
```

This fails safe. A severed cable, a disconnected terminal or a dead switch all
read HIGH, which means "not at this limit" — so a broken closed-sensor reports
the door as *not closed*. The system errs toward telling you the garage might be
open, never toward falsely telling you it is shut.

The cable shield's drain wire lands on GND **at this end only**. On the PCB the
two channels differ, and the reason is the parts box rather than the circuit:
the field connectors are 5 mm screw terminals and the ones to hand were two
2-way and one 3-way.

The spare terminal went to the **closed** channel, so `J4` is a 3-way — pin 1
signal, pin 2 switch return, pin 3 drain — and shield current there stops
sharing a conductor with return current. That is the 6 to 7 m run down the
length of the garage, so it is the one where it could matter. `J5` is 2-way on
a 1 m run and keeps the shared pin, where the sharing costs nothing
measurable. See the shield termination section in [hardware.md](hardware.md).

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

C3 and C4 stay on both, and the contrast with C5 is exactly the point. C5's
job was debounce, which HomeSpan already does in software. C3 and C4 do what
firmware cannot: they shunt transients at the pin, on a pair that runs the
length of the garage beside an inductive motor with only 100 R of series
protection. The noise-immunity argument for them is void for the same reason
it was void for C5 — see the limit-switch section above — and it is not why
they are fitted.

## Status LED

GPIO 2, the onboard LED on a DevKitC. No external components. HomeSpan drives it
to indicate Wi-Fi and pairing state.

## Netlist

There is no hand-maintained netlist here any more, and the table that used to
be in this spot is gone rather than corrected. It had drifted three design
changes behind — still showing `K1`, `D1` and reed switches — and a connection
record that is wrong is worse than none, because it reads authoritative.

The real record is generated and machine-verified:

- `hardware/circuit.py` is the source of truth, nets and all
- `gen_kicad.py` draws the schematic from it, exports the netlist back out of
  the finished schematic with `kicad-cli`, and **fails** if the two disagree
- `gen_pcb.py` does the same for the board, and additionally runs DRC with
  schematic parity
- `hardware/snapboard/BUILD-CHECKS.md` is the meter check list, also generated

Read those. If you want the connections as prose, `circuit.py`'s `NETS` is
twelve lines and is the thing everything else is derived from.

## Prototyping on a breadboard

Build it on a breadboard first. Fifteen components, and you want to be able to
change pin assignments and pulse timing without a soldering iron.

**You do not need the opener to write the firmware.** Put an LED and a 330 ohm
resistor on GPIO 26 in its place — and note the resistor, because a bare LED
from GPIO 26 to ground clamps the line at its forward voltage and the real
drive then never works. That cost an evening on 2026-11-21. The state machine — pulse timing,
travel timeouts, debouncing, external-operation detection, the HomeKit service
— is exercisable with an LED and two jumper wires you touch to ground to stand
in for the limit switches. Every transition, including the awkward ones (jam,
obstruction, someone pressing the wall button), can be reproduced at a desk
rather than up a ladder.

**Q1 fits a breadboard; the opener does not come to the bench.** The three
TO-92 leads are on 1.27 mm centres at the package and splay to 2.54 mm, so
they drop straight into a breadboard. What you cannot bench is the opener, so
stand it in with a 5 V pull-up and a meter on the collector: 5 V idle, under
0.5 V when GPIO 26 goes high.

Order of work:

1. Breadboard with an LED and a 330 R series resistor on GPIO 26 — write and
   debug the firmware
2. Replace it with Q1 and a stand-in pull-up, run the bench test below
3. Stripboard or PCB for the permanent install

**Do not leave a breadboard in the garage.** Spring contacts oxidise and
loosen, and the opener shakes the ceiling on every cycle. Most intermittent
connections there fail safe: a dropped switch wire reads as not-closed, a
dropped base wire leaves Q1 off. The exception is **R2 working loose**, which
leaves Q1's base floating and its state undefined. Solder that one even on a
prototype.

## Bench test before it goes near the opener

Do all of this with `WALL+` and `WALL-` **not** connected. The generated list
in `hardware/snapboard/BUILD-CHECKS.md` section 4 is the same sequence with
the exact test points; this is the reasoning behind it.

1. **Power off, meter on ohms.** `Q1_BASE` to `GND` reads 10 k and `TRIGGER`
   to `Q1_BASE` reads 1 k. That proves R2 and R1 are fitted and in the right
   places — not merely present. The most expensive fault on this board so far
   was R1 soldered in series with the signal instead of R2 to ground, which
   passes every continuity test there is.
2. **Still off.** `WALL_SW` to `GND` reads open. An NPN that is off is open
   both ways, so a reading here means Q1 is in backwards or its collector is
   bridged to ground.
3. **Power on, idle.** `WALL_SW` to `GND` stays open while you reset the
   board, press EN, and flash new firmware. Every one of those floats GPIO 26
   before firmware claims it, and R2 is the only thing holding the door shut.
   **This is the test that matters.**
4. **Drive GPIO 26 high.** `WALL_SW` to `GND` goes to continuity, and the
   collector sits around 0.3 V rather than 1 V. A volt means something is
   dropping voltage that should not be — a resistor in the wrong place, or an
   LED still clamping the line.
5. **Short each sense input to ground** in turn and confirm the firmware sees
   it. With `hwtest` flashed, that is one line per transition on the console.
6. **Only then connect `WALL+` and `WALL-`.** Not `COM`, not `+24VDC` — those
   are the opener's accessory terminals and no wire from this board goes near
   them.

## Why not a relay module

Kept because it was the design for three weeks and the reasoning is still
sound for a board that has room for it.

A 1-channel opto-isolated module gives you galvanic isolation for about $3 and
no soldering, which is a genuinely good trade when the enclosure allows it. The
CW-025 was chosen on 2026-11-06 and abandoned on 2026-11-28 purely on space.

If you fit one, the trap that made this project go discrete in the first place
is still waiting. **Determine the module's trigger polarity before fitting any
pull resistor**, by driving `IN` high and low with the opener disconnected and
watching which state closes the contacts. Then:

- **Active-HIGH module** — fit R2 as a 10 k pull-**down** from `IN` to GND
- **Active-LOW module** — fit R2 as a 10 k pull-**up** from `IN` to 3.3 V, and
  invert `RELAY_ACTIVE_HIGH` in firmware

Either way, repeat bench test step 3: reset the board repeatedly and confirm
the contacts never close. Do not trust the silkscreen or the listing
description.

Also confirm the module actually switches from 3.3 V logic. Many are built
with the opto LED's series resistor sized for 5 V and will not trigger
reliably at 3.3 V. Modules with a separate `JD-VCC` pin let you run the coil
from 5 V while driving the input from 3.3 V logic, which is the arrangement
you want.
