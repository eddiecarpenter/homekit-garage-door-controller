# PCB files

## What is here

| File | What it is |
|---|---|
| `circuit.py` | The circuit as data — components, nets, footprints. The source of truth |
| `sexp.py` | S-expression reader/writer for KiCad files |
| `gen_kicad.py` | Generates both outputs, then verifies one against the other |
| `garage-controller.kicad_sch` | Schematic, generated and verified |
| `garage-controller.net` | Netlist, generated |

Both outputs are generated. Edit `circuit.py` and re-run, don't hand-edit them:

```
python3 hardware/gen_kicad.py
```

## How these are verified

The schematic is not asserted to be correct, it is checked. `gen_kicad.py`:

1. Reads pin numbers, names and coordinates out of KiCad's installed symbol
   libraries, so nothing about pin mapping is assumed.
2. Checks the circuit for unknown components, pins that do not exist on their
   symbol, pins wired onto two nets, single-node nets, and pins left neither
   connected nor marked no-connect.
3. Writes the schematic, placing a labelled stub on every pin at coordinates
   computed from the library's own pin positions.
4. Runs `kicad-cli sch export netlist` to have **KiCad** extract the netlist
   from that schematic.
5. Diffs KiCad's extraction against the intended netlist and fails on any
   difference.

Step 5 is the one that matters. If a stub failed to land on a pin, that pin
would fall onto its own net and the diff would catch it. Current state:

```
verified: all 13 nets in the schematic match the netlist
```

## Three pin mappings, and what checking them found

Reading the libraries caught three errors in the hand-written netlist. Each
would have produced a board that looked right and did not work.

### Q1 — the transistor was wrong

`Transistor_BJT:2N3904` extends `Q_NPN_EBC`, so the pins are:

| Pin | Function |
|---|---|
| 1 | Emitter |
| 2 | Base |
| 3 | Collector |

Not the 1=B, 2=C, 3=E that most KiCad BJT symbols use. The `EBC` suffix is the
point: it matches the physical TO-92 order, so symbol pin 1 is package pin 1
and the earlier warning about checking the footprint against the datasheet no
longer applies.

### D1 — the diode was backwards

`Diode:1N4148` extends `1N4001`: **pin 1 is the cathode**, pin 2 the anode.
The original netlist had these swapped, which would have put the flyback diode
across the 5 V rail in forward bias — a dead short through the relay coil every
time the board powered up.

### K1 — the relay was wrong on every pin

`Relay:SANYOU_SRD_Form_C` carries no pin names, so this was read from the
symbol's own geometry and cross-checked against the footprint's pad positions:

| Pin | Function | How it was determined |
|---|---|---|
| 1 | COM | Blade pivot at symbol x=5.08; footprint pad 1 sits alone at x=0 |
| 2 | Coil | Coil rectangle's lower lead at x=-5.08 |
| 3 | NO | Far contact at x=7.62, not touched by the blade at rest |
| 4 | NC | Near contact at x=2.54; the blade tip rests at x=3.17, against it |
| 5 | Coil | Coil rectangle's upper lead at x=-5.08 |

The original netlist assumed 1 and 2 were the coil, 3 was COM and 5 was NO.
Every one of those was wrong.

**NC versus NO is the safety-relevant one.** Wiring the opener to pin 4 instead
of pin 3 would hold the wall-switch circuit closed whenever the relay was at
rest, which is a permanently pressed garage door button. Bench test step 1 —
meter across the contacts, reset the board repeatedly, confirm they stay open —
catches this independently of the above, so run it.

## The board pinout — verified

Read off the actual board on 2026-11-04. It is a **DOIT ESP32 DevKit V1**,
30-pin, USB-C. Both headers are numbered from the end **away from** the USB-C
connector.

```
J1 (left)   EN VP VN D34 D35 D32 D33 D25 D26 D27 D14 D12 D13 GND VIN
J2 (right)  D23 D22 TX0 RX0 D21 D19 D18 D5 TX2 RX2 D4 D2 D15 GND 3V3
```

| Signal | Header | Pin |
|---|---|---|
| GPIO 32 — closed switch | J1 | 6 |
| GPIO 33 — open switch | J1 | 7 |
| GPIO 26 — relay | J1 | 9 |
| GND | J1 | 14 |
| VIN / 5V | J1 | 15 |
| GPIO 23 — control button | J2 | 1 |
| GND | J2 | 14 |
| 3V3 | J2 | 15 |

Checking this against the board caught four wrong pin positions in the netlist:
GND on both headers, 3V3, and GPIO 23 — which had been placed at the opposite
end of J2 from where it actually is.

The GPIO numbers themselves were right, so the firmware needed no change.

## Workflow

1. Open `garage-controller.kicad_sch` in KiCad.
2. The layout is machine-generated: every pin carries a net label, there are no
   drawn wires between components. Connectivity is correct but it reads as a
   grid rather than a schematic. Rearrange it however you like — moving symbols
   cannot break a label-connected net.
3. Create a board from it, or import `garage-controller.net` into pcbnew
   directly via **File → Import → Netlist**.
4. Place, route, run DRC, export Gerbers.

If you rearrange the schematic by hand, stop re-running `gen_kicad.py` — it
overwrites the file. At that point the schematic becomes the source of truth
and `circuit.py` becomes documentation.

## Board layout

The schematic has no tracks — it records connectivity only. Tracks live in the
PCB file. In eeschema, **Tools → Update PCB from Schematic** creates it with
every footprint and a ratsnest, and routing turns those ratsnest lines into
copper. There is no CLI command for that step and no built-in autorouter; for
a board this small, routing by hand is under an hour and gives a better result.

### Design rules

| Setting | Value | Reason |
|---|---|---|
| Signal tracks | 0.25 mm | Reed inputs and base drive carry microamps to milliamps |
| Power tracks (`+5V`, `+3V3`, `GND`) | 0.5 mm | The ESP32 pulls 250-500 mA in radio bursts |
| Relay contact tracks (`DOOR_COM`, `DOOR_SW`) | 0.5 mm | Low current, but mechanically robust and easy to rework |
| Clearance | 0.25 mm general, 1 mm around the contact side of K1 | Separates the opener's circuit from everything else |
| Copper | 1 oz / 35 um | Standard, and ample here |

Nothing on this board is current-limited. 0.25 mm on 1 oz copper carries about
0.7 A; the largest load is the relay coil at 71 mA.

### Placement

**Keep copper away from the ESP32's antenna.** The WROOM module has a PCB
antenna at the end furthest from the USB connector, and ground pour underneath
it will detune the radio. Position the header sockets so the module's antenna
end overhangs the board edge, and add a copper keepout zone there on both
layers. This matters more than anything else on the board — a garage is already
a marginal Wi-Fi location.

Beyond that:

- `C1` and `C2` as close to `J1` pin 1 (3V3) as the footprints allow. These
  supply the radio's current bursts and the whole point is short loops
- `K1` adjacent to `J3`, so the opener tracks are short
- `D1` right across the `K1` coil pins, not routed the long way round. The
  flyback loop wants to be small
- `R2` close to `Q1`'s base. It is the pull-down that keeps the door shut
  during boot; a long base track is an antenna into a high-impedance node
- Terminal blocks `J3`, `J4`, `J5`, `J6` along one board edge, so every cable
  enters from the same side and the enclosure gland lines up
- `SW1` reachable without dismantling, ideally near an edge

### Ground

Pour a ground plane on the bottom layer across the whole board, minus the
antenna keepout. It gives the decoupling caps a low-impedance return and saves
routing every `GND` connection individually.

### Board size

The 30-pin board is roughly 52 mm long with headers on a 38 mm span, so
60 x 80 mm is comfortable. There is no reason to make it tight — PCB cost is
dominated by the order, not the area, and the extra room makes the terminal
blocks and the enclosure easier.

### Before ordering

```
kicad-cli pcb drc --exit-code-violations garage-controller.kicad_pcb
```

DRC reports unrouted nets as unconnected items, so a clean run also proves
nothing was left unrouted. `kicad-cli pcb render` gives a 3D view worth a look
before you spend money.

## Power

`+5V` originates at `J1` pin 19, so the USB supply plugs into the dev board's
own connector and the PCB takes 5 V back off the header.

`J6` is an optional 2-pin terminal block on the same net for hardwiring 5 V
instead. A screw terminal is mechanically sounder than a micro-USB plug for
something living on a ceiling for years. Populate one or the other, never both.

`K1` pin 4 (NC) is deliberately unconnected and carries a no-connect flag.
