# Open Questions

## Decided

| Question | Answer |
|---|---|
| HomeKit integration route | Native HAP on the device, via HomeSpan |
| Microcontroller | ESP32 (ESP32-WROOM-32) |
| Opener interface | Momentary short across `WALL+` / `WALL-`, switched by a PN2222A. The pair sits at 5 V open circuit on the opener's own low-voltage side; `COM` and `+24VDC` are the accessory supply and are not touched. Measured 2026-11-28 |
| Door state sensing | Two KW12-3 roller microswitches on the rail. Mechanical contacts need wetting, so each input gets a 1 k pull-up to 3V3 and a 100 ohm series resistor — see the dry-circuit note in [hardware.md](hardware.md) |
| Remote access | Existing Apple TV HD as Home hub |
| Toolchain | PlatformIO |
| Power | 5 V USB from the ceiling socket, into the dev board's own USB-C. No 5 V inlet on the PCB and, since 2026-11-28, no 5 V net at all — the relay coil was the only load on `VIN`, so `J1` pin 15 is a no-connect. Strain-relieve the cable at the enclosure — that connector is the build's weakest joint |
| Buzzer | None — opener photo-eyes are the safety mechanism |
| Opener drive | **Discrete PN2222A, no relay.** Decided 2026-11-28, reversing the CW-025 module of 2026-11-06, which in turn reversed the original discrete-plus-relay design. The module does not fit an HB6014 and the opener's input does not need one. R1 1 k to the base, R2 10 k base-to-emitter holding it off through boot. The cost is galvanic isolation — see below |
| Partially open door reports as | `OPEN`, so "left open" alerts fire |
| Wi-Fi coverage at the opener | Non-issue — the router is in the garage |

## Deferred

**Set a real HomeKit pairing code before `J3` is wired.** Bench testing runs on
HomeSpan's published default, `46637726` — acceptable only while the opener is
disconnected and the device can drive nothing. Run `S` at the serial console
with eight digits of your own before `WALL+` and `WALL-` are connected, and
store them in a password manager:
HomeSpan keeps only the SRP verifier, so the device cannot tell you the code
afterwards. Changing the code does not break an existing pairing — the
controller list is separate, and is only cleared by `U` or a factory reset.

## Needs a decision

**The PCB does not fit the enclosure.** The generated board is 88 x 50 mm and
the HB6014 is 83 mm wide internally, so as it stands the board cannot go in
the box. This is not new — the two have disagreed for a while and nobody had
put them side by side — but it is now the main thing between the design and a
fab order.

Three ways out, and the first is the obvious one: **stand `R5` and `R6` on end
too.** `R1`, `R3` and `R4` already use the 2.54 mm vertical footprint, which
is what made room for the screw terminals; doing the same to the last two
horizontal resistors reclaims about 7.6 mm each and lets the connector column
move in. Dropping `C2` and the `+5V` run has already returned slack to the
lower band. The alternatives are a bigger enclosure, or accepting that the
PCB is a future revision and the stripboard build is what goes in the box.

Recommendation: shrink the board. The parts to do it are already in the
layout's vocabulary and the fab cost is identical.

**Three numbers disagree about the board size.** `gen_pcb.py` sets 88 x 50 mm,
its own docstring says the copper spans 73 x 61, and `README.md` discusses
83 x 62. The first is what gets built; the other two are stale and should be
corrected whenever the board is next resized.


**Print component values on the silkscreen?** They are not printed now — all
`Value` fields are on `F.Fab`, which is not in the Gerber export. The case for
printing them is `R3`/`R4` at 100R against `R5`/`R6` at 1k: four identical
axial resistors, two values, adjacent positions, and swapping a pair is silent
on the bench but pits the limit switches shut over months. Folding the value
into the designator the way the connectors already do (`R5 1k`, not `R5`) adds
no silk items, only width. Recommendation: do it before ordering, since it
costs nothing at the fab and the board is the only place the information is
when you are holding a soldering iron.

**Keep the Bluetooth unit as a fallback?** Keeping it means the relay parallels
onto the same two terminals instead of replacing it, and you keep a known-good
way of opening the door while debugging firmware on a ladder. Removing it frees
the terminals and is cleaner. Recommendation: keep it until the ESP32 is proven,
then decide.

## Needs measuring

| Measurement | Why | Blocks |
|---|---|---|
| ~~`COM` to `WALL SWITCH`~~ | **Done 2026-11-28.** It is a four-terminal block: `WALL+`, `WALL-`, `COM`, `+24VDC`. The wall pair reads 5 V open circuit, not 24 V, and shorting it triggers the door | — |
| `J1` pin 15 centre to the USB-C shell face | Must exceed 4.44 mm or the connector fouls the socket strip | The PCB order |
| Door travel time, open and closed | Tune `TRAVEL_TIMEOUT_MS` | Nothing — a generous default works |

## Unresolved

**Opener model number.** DoorWorks appears to be a regional or house brand with
no documentation I could find online. The label is probably on the side or back
of the motor housing. Not blocking — the terminal block is explicitly labelled
and the measurements above tell us everything a manual would.

**Does the opener expose a status output?** The first photo showed the terminal
block continuing past the left edge of frame, and this is a digital opener with
electronic limits. If it has a door-position or status output, that would be a
more truthful state source than limit switches and could replace them entirely.
Worth a photo of the full terminal block before ordering sensors.
