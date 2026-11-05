# HomeKit Garage Door Controller

A native HomeKit accessory that opens, closes and reports the state of a
DoorWorks garage door opener. Built on an ESP32 running
[HomeSpan](https://github.com/HomeSpan/HomeSpan), so it appears directly in
the Apple Home app with no bridge, no server and no cloud service.

## Why this design

| Decision | Choice | Reason |
|---|---|---|
| HomeKit integration | Native HAP via HomeSpan | No Home Assistant or Homebridge server to run or maintain |
| Microcontroller | ESP32 | HAP needs real crypto and Wi-Fi; an AVR Arduino cannot do it |
| Opener interface | Dry contact relay | The opener exposes a plain `WALL SWITCH` / `COM` pair |
| Door state | Two magnetic reed switches | The opener gives no feedback; without sensors the state is a guess |
| Remote access | Existing Apple TV HD as Home hub | No port forwarding, nothing exposed to the internet |
| Power | 5 V USB from the ceiling socket | Serviceable in seconds, and isolated from motor brownout |

## Hardware context

- **Opener:** DoorWorks, ceiling-mounted, digital limit/force setting
- **Terminals:** `WALL SWITCH`, `COM`, `+24VDC` on a lever-release block
- **Trigger:** momentary short of `WALL SWITCH` to `COM`
- **Being replaced:** an existing mains-powered Bluetooth opener module
  currently wired to `WALL SWITCH` and `COM`

## Documents

- [Hardware design](docs/hardware.md) — bill of materials, power, wiring, pinout, mounting
- [Circuit design](docs/circuit.md) — schematic, netlist, component values, bench test
- [Breadboard layout](docs/breadboard.md) — what to build first, hole by hole
- [Shopping list](docs/shopping-list.md) — everything to order, grouped by stage
- [PCB files](hardware/README.md) — KiCad schematic and netlist, generated and verified against each other
- [Firmware design](docs/firmware.md) — HomeKit mapping, state machine, safety logic
- [Open questions](docs/open-questions.md) — what still needs deciding or measuring

## Status

Design stage. Nothing built, nothing ordered.
