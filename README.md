# HomeKit Garage Door Controller

A native HomeKit accessory that opens, closes and reports the state of a
DoorWorks garage door opener. Built on an ESP32 running
[HomeSpan](https://github.com/HomeSpan/HomeSpan), so it appears directly in
the Apple Home app with no bridge, no server and no cloud service.

**Status:** built, installed and running since December 2026. The board in the
ceiling is hand-soldered protoboard; the PCB is designed and DRC-clean but has
not been ordered — it is 5 mm too wide for its enclosure, which is the main
thing still open.

## Why this design

| Decision | Choice | Reason |
|---|---|---|
| HomeKit integration | Native HAP via HomeSpan | No Home Assistant or Homebridge server to run or maintain |
| Microcontroller | ESP32 | HAP needs real crypto and Wi-Fi; an AVR Arduino cannot do it |
| Opener interface | Discrete PN2222A, no relay | The opener's wall-switch pair is 5 V at a few mA — a relay is a coil, a diode and 20 mm of board for a job a transistor does |
| Door state | Two KW12-3 roller microswitches | The opener gives no feedback; without sensors the state is a guess |
| Remote access | Existing Apple TV as Home hub | No port forwarding, nothing exposed to the internet |
| Power | 5 V USB into the dev board's own socket | Serviceable in seconds, and no 5 V net on the board at all |

## How it works

**Driving the door.** The opener's terminal block is `WALL+`, `WALL-`, `COM`
and `+24VDC`. The wall pair sits at 5 V open circuit on the opener's own
low-voltage side, and shorting it triggers the door — exactly what the wall
button does. GPIO 26 drives a PN2222A through a 1 k base resistor; the
transistor shorts `WALL+` to `WALL-` for 500 ms. A 10 k base-to-emitter
pull-down holds it off while GPIO 26 floats, which it does during every reset,
every `EN` press and every firmware upload.

This trades away galvanic isolation, and that is only acceptable because both
sides float: the opener's control side is isolated from mains and the supply
is an unearthed USB adapter. It would not be safe from an earthed laptop.

**Sensing the door.** Two microswitches on the rail, one at each end of
travel. Mechanical contacts switching almost no current grow a sulphide film
and stop conducting, so each input gets a 1 k wetting pull-up — about 3 mA
through the contacts, where the ESP32's internal 45 k would give 73 µA. A
100 R series resistor sets the logic low and limits capacitor discharge into
the closing contact; a 100 nF cap shunts transients at the pin, on a pair that
runs the length of the garage beside an inductive motor.

Partially open reports as `OPEN`, so "left open" alerts fire. Both limits
active at once is impossible on a real door and is treated as a sensor fault.

## Everything is generated

`hardware/circuit.py` is the single source of truth — components and nets, and
nothing else is hand-maintained:

| Generator | Produces | Verifies |
|---|---|---|
| `gen_kicad.py` | Schematic | Exports the netlist back out with `kicad-cli` and fails if it disagrees with `circuit.py` |
| `gen_pcb.py` | Board, gerbers | Every pad carries the net `circuit.py` gives it; runs DRC with schematic parity |
| `gen_checks.py` | `BUILD-CHECKS.md` | — |
| `gen_snapboard.py` | Stripboard layout | Incomplete: places the sockets only |

This matters more than it sounds. A connection record that is wrong is worse
than none, because it reads authoritative — so the documentation has no
hand-written netlist anywhere, and the meter check list is emitted from the
same source the board is.

## Documents

- [Hardware design](docs/hardware.md) — bill of materials, power, wiring, pinout, mounting
- [Circuit design](docs/circuit.md) — schematic, component values, bench test, design history
- [Meter check list](hardware/snapboard/BUILD-CHECKS.md) — 27 continuity, 45 isolation and 9 resistance checks, generated from the netlist
- [Firmware design](docs/firmware.md) — HomeKit mapping, state machine, safety logic
- [PCB notes](hardware/README.md) — layout reasoning, what moved and why
- [Shopping list](docs/shopping-list.md) — everything to order, grouped by stage
- [Breadboard layout](docs/breadboard.md) — a record of the relay-module prototype, superseded
- [Open questions](docs/open-questions.md) — what still needs deciding or measuring

## If you build one

Nine faults were found on the hand-soldered board. **Every single one was a
connection — not once a wrong or broken component.** Four were dry joints,
three of those on ground nets. The others were a part on the wrong net, a
solder bridge, reversed breadboard supply rails, and a dev-board pin that
stopped gripping its socket.

Two lessons are worth more than the schematic:

- **A continuity check passes on a dry joint.** Two of them measured under
  0.1 Ω and were still open under load — probe pressure made the connection.
  What finds them is pushing current through the joint and measuring the drop
  across it. `BUILD-CHECKS.md` does not yet do this.
- **A bad ground takes out every input at once** and looks like several
  unrelated faults. If the button and both limit switches stop together while
  the firmware is plainly still running, measure the ground, not the inputs.

## Not a product

This uses Apple's non-commercial HomeKit Accessory Protocol specification,
which is what HomeSpan implements. It is not MFi certified, cannot be, and
iOS will say so when pairing. Certification requires a company, MFi
enrollment and hardware this does not have.

It is also a garage door. Read the safety reasoning in
[docs/circuit.md](docs/circuit.md) before adapting it, particularly the part
about what holds the transistor off during a firmware upload.
