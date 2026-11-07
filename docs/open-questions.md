# Open Questions

## Decided

| Question | Answer |
|---|---|
| HomeKit integration route | Native HAP on the device, via HomeSpan |
| Microcontroller | ESP32 (ESP32-WROOM-32) |
| Opener interface | Dry contact relay across `WALL SWITCH` / `COM` |
| Door state sensing | Two KW12-3 roller microswitches on the rail. Mechanical contacts need wetting, so each input gets a 1 k pull-up to 3V3 and a 100 ohm series resistor — see the dry-circuit note in [hardware.md](hardware.md). The reed wiring in [circuit.md](circuit.md) is the alternative, not the current design |
| Remote access | Existing Apple TV HD as Home hub |
| Toolchain | PlatformIO |
| Power | 5 V USB from the ceiling socket, into the dev board's own USB-C. No 5 V inlet on the PCB: `VIN` feeds the relay module, proven on the bench 2026-11-06. Strain-relieve the cable at the enclosure — that connector is the build's weakest joint |
| Buzzer | None — opener photo-eyes are the safety mechanism |
| Relay drive | CW-025 opto-isolated module, jumper on high-level trigger, 10 k pull-down on `IN` — the same active-high guarantee the discrete design was chosen for, without the soldering. Bench-tested 2026-11-06 |
| Partially open door reports as | `OPEN`, so "left open" alerts fire |
| Wi-Fi coverage at the opener | Non-issue — the router is in the garage |

## Deferred

**Set a real HomeKit pairing code before the relay is wired.** Bench testing
runs on HomeSpan's published default, `46637726` — acceptable only while the
relay is disconnected and the device can drive nothing but an indicator LED.
Run `S` at the serial console with eight digits of your own before the relay
goes onto the opener's terminals, and store them in a password manager:
HomeSpan keeps only the SRP verifier, so the device cannot tell you the code
afterwards. Changing the code does not break an existing pairing — the
controller list is separate, and is only cleared by `U` or a factory reset.

## Needs a decision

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
| `COM` to `WALL SWITCH`, idle and pressed | Expect ~24 V falling toward 0 on press | Nothing — informational |
| Door travel time, open and closed | Tune `TRAVEL_TIMEOUT_MS` | Nothing — a generous default works |

## Unresolved

**Opener model number.** DoorWorks appears to be a regional or house brand with
no documentation I could find online. The label is probably on the side or back
of the motor housing. Not blocking — the terminal block is explicitly labelled
and the measurements above tell us everything a manual would.

**Does the opener expose a status output?** The first photo showed the terminal
block continuing past the left edge of frame, and this is a digital opener with
electronic limits. If it has a door-position or status output, that would be a
more truthful state source than reed switches and could replace them entirely.
Worth a photo of the full terminal block before ordering sensors.
