# PCB files

## What is here

| File | What it is |
|---|---|
| `circuit.py` | The circuit as data — components, nets, footprints. The source of truth |
| `sexp.py` | S-expression reader/writer for KiCad files |
| `gen_kicad.py` | Generates both outputs, then verifies one against the other |
| `garage-controller.kicad_pro` | Project file. Holds the design rules and net classes; KiCad needs it to open the project |
| `garage-controller.kicad_sch` | Schematic, generated and verified |
| `garage-controller.net` | Netlist, generated |
| `gen_pcb.py` | Generates the board from the same circuit data, then verifies it |
| `garage-controller.kicad_pcb` | Board: placed, netted and routed. Generated |
| `gerbers/`, `garage-controller-gerbers.zip` | Fab output. Generated, and git-ignored — `gen_pcb.py` rebuilds them |
| `board-top.png`, `board-bottom.png` | 3D renders of both sides. Generated |
| `board-top.png`, `board-layout.pdf` | Renders of the current board, regenerated with it |

All of these are generated. Edit `circuit.py` and re-run, don't hand-edit them:

```
python3 hardware/gen_kicad.py
/Applications/KiCad/KiCad.app/Contents/Frameworks/Python.framework/Versions/3.9/bin/python3 hardware/gen_pcb.py
```

`gen_pcb.py` needs **KiCad's own bundled Python**, because it imports `pcbnew`.
The system `python3` that runs `gen_kicad.py` cannot see that module.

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
generated: 16 components, 9 nets
verified: all 9 nets in the schematic match the netlist
```

The board is verified the same way, by `gen_pcb.py`: it reloads the file it
just saved — not its own memory of it — and checks that every pad carries the
net `circuit.py` gives it, that no pad carries a net nothing asked for, and
that all sixteen footprints link back to their schematic symbol.

```
generated: 16 footprints, 9 nets, 47 track segments, 2 vias, 25.4 mm row spacing
verified: every pad carries the net circuit.py gives it, and all 16
          footprints link to their schematic symbol
```

That last check is not cosmetic. KiCad matches a board to its schematic by
symbol UUID, and if those are wrong then **Update PCB from Schematic** treats
all sixteen parts as new and silently duplicates them.

One trap it caught: `SW_PUSH_6mm` has pads numbered **1, 1, 2, 2**, because a
6 mm tact switch has four legs in two internally connected pairs.
`FindPadByNumber` returns one pad, so the obvious way to assign nets leaves
half the switch unconnected, with nothing visible until the button does not
work. `gen_pcb.py` assigns every numbered pad and the verify pass proves it.

ERC is a third, independent gate, and it is clean:

```
kicad-cli sch erc --exit-code-violations --severity-error --severity-warning \
  -o /tmp/erc.rpt hardware/garage-controller.kicad_sch
  -> Found 0 violations
```

It only became useful once the unused DevKit header positions were flagged
no-connect. Before that it reported 22 errors for pins that are unused by
design, which is exactly the volume of noise that hides the twenty-third.
`circuit.py` derives those flags from `NETS`, so wiring a spare GPIO clears
its flag automatically.

## What the drive stage changed, twice

The board was designed around a discrete relay drive: a 2N3904 switching a
SANYOU SRD coil, with a base resistor, a base pull-down and a flyback diode.
On 2026-11-06 a bench test settled on a **CW-025 opto-isolated relay module**
instead — same active-high guarantee, no soldering.

On **2026-11-28 the relay went away entirely.** The module does not fit an
HB6014, and measuring the opener showed its wall-switch input is a dedicated
`WALL+`/`WALL-` pair sitting at 5 V open circuit — a pull-up a transistor can
simply pull down. So `Q1` and `R1` came back, `J3` became a 2-pin connector to
that pair, and the board now touches the opener's circuit directly.

**Read that last clause twice.** The isolation the relay provided is gone.
`WALL-` bonds the opener's low-voltage common to this board's GND, which is
safe only because both sides float — and is not safe from an earthed laptop.

| Gone | Why |
|---|---|
| `D1` flyback, `K1` relay | No coil to protect and no relay to protect it |
| `+5V` net, `J1` pin 15 | The coil was the only load on VIN; Q1 runs off the opener's pull-up |
| `C2` 10 uF | Behind two socket pins its inductance defeats it, and the dev board carries its own 100 nF — see `circuit.py` |
| `C5` button debounce | Does nothing HomeSpan is not already doing — see below |

`C5` is the one component the breadboard has and this board does not, so it is
worth being precise about rather than leaving as a line in a table.

HomeSpan's control button is polled as `triggered(3000, 10000)`, and
`PushButton` only records a press once the pin has read pressed continuously
past that first threshold, with every bounce restarting the timer. A press has
to be held for **three seconds** before anything registers. Contact bounce of a
few milliseconds against a 3000 ms threshold is not a problem a capacitor needs
to solve. Verified by reading `Utils.cpp` and `Settings.h` in the installed
library, not assumed from the documentation.

`C3` and `C4` stay, and that is not an inconsistency. Those sit on wires that
run the length of the garage to switches on the rail, so they filter picked-up
noise; the button is a 10 mm track to a part on the same board.

`J3` is now a 3-pin header carrying `DC+`, `DC-` and `IN` out to the module.
`R2`, the 10 k, survives: it holds `IN` low through the boot window instead of
Q1's base. Same job, same reason — an undriven GPIO is high-impedance until
firmware takes over, and the relay must not fire on reset or brownout.

The real gain is that **the opener's 24 V circuit never reaches this board.**
There is no contact-side copper here to keep clear of anything, which is why
the clearance rule below is now a single number.

Note that the coil current still flows through this board. It arrives on `+5V`
and leaves on `J3` pin 1, so that track is not a signal track.

## Superseded: the discrete drive, and three pin mappings worth keeping

None of the parts below are in the circuit any more. The findings are kept
because every one of these traps is still waiting in the libraries, and a
future revision that puts a relay back on the board will walk into all three.

### Q1 — the transistor was wrong

`Transistor_BJT:2N3904` extends `Q_NPN_EBC`, so the pins are 1=Emitter,
2=Base, 3=Collector. Not the 1=B, 2=C, 3=E that most KiCad BJT symbols use.
The `EBC` suffix is the point: it matches the physical TO-92 order.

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
Every one of those was wrong, and NC versus NO is the safety-relevant one:
wiring the opener to pin 4 instead of pin 3 holds the wall-switch circuit
closed whenever the relay is at rest, which is a permanently pressed garage
door button.

That failure mode has not gone away with the module. The CW-025 has `NO`, `NC`
and `COM` screw terminals, and **the opener uses `NO` and `COM` only.** Meter
across the contacts and reset the board repeatedly before wiring it to
anything — that test catches a wrong terminal independently of any schematic.

### What was lost with them

`EXPECTED_PIN_NAMES` is now empty. Every part whose pin order could be checked
*by name* has left the circuit, so that mechanism no longer protects anything.
The one polarised part remaining is `C1`, and `Device:C_Polarized` reports no
pin names at all — so the check cannot cover it even in principle. **C1's
polarity has to be read off the footprint during layout**, the same way K1's
pins were: `CP_Radial_D6.3mm_P2.50mm` marks pad 1 as positive, and pad 1 goes
to `+3V3`. A reversed 100 uF electrolytic across the rail will vent eventually.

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
| GPIO 26 — relay IN | J1 | 9 |
| GND | J1 | 14 |
| VIN / 5V | J1 | 15 |
| GPIO 23 — control button | J2 | 1 |
| GND | J2 | 14 |
| 3V3 | J2 | 15 |

Checking this against the board caught four wrong pin positions in the netlist:
GND on both headers, 3V3, and GPIO 23 — which had been placed at the opposite
end of J2 from where it actually is. The GPIO numbers themselves were right, so
the firmware needed no change.

### Measured 2026-11-08: the spacing between the two rows is 1.0 in

The pin *order* above was verified early. The distance from `J1` to `J2` was
carried as an assumption for most of this project, because 30-pin boards exist
at both 0.9 in (22.86 mm) and 1.0 in (25.4 mm) and a breadboard does not tell
them apart — both fit.

It is now measured: **9 holes between the two pin lines, 11 counting the pin
holes themselves**, so 10 gaps of 2.54 mm, so 25.4 mm. `DEVKIT_ROW_SPACING_MM`
is correct.

The method is worth keeping rather than the number. Counting holes on a 2.54 mm
grid beats a caliper here, because a caliper reading of "about 25" cannot
separate 25.4 from 22.86 with any confidence, while a hole count can only come
out an integer — it either lands on the grid or it does not. Two counts taken
different ways, inclusive and exclusive, agreeing is the whole check.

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

`gen_pcb.py` builds the board: every footprint placed, every pad netted, board
outline, four M3 mounting holes, silkscreen pin names read from the verified
pinout, a ground plane on B.Cu and a keepout over the antenna.

**It routes the board too.** Not with an autorouter — `ROUTES` in `gen_pcb.py`
is a list of hand-chosen waypoints, one polyline per run, and tracks join
wherever they touch. 47 segments and one via pair carry nine nets; `GND` gets
no tracks at all, because every ground pad is through-hole and the B.Cu pour
reaches all of them.

DRC is the only claim this makes, and it is checked on the reloaded file:

```
DRC violations: 0
DRC unconnected_items: 0
DRC schematic_parity: 0
```

`unconnected_items: 0` is the one that matters. KiCad counts an unrouted net as
unconnected, so zero means nothing was left out — and `schematic_parity: 0`
means the copper still matches `circuit.py`.

### Why the parts moved

The first placement put all five resistors in one column at x=154, in order
R5 R3 R6 R4 R2. It looked tidy and it could not be routed on two layers, for a
reason worth writing down because it is invisible until you try.

R5 and R6 are the two 1 k pull-ups and both need `+3V3`. R3 and R4 are the two
100 R series resistors and both need a sense line from `J1`. Interleaving them
means the `+3V3` link from R5 down to R6 has to cross the rows that `J1`'s
signals arrive on — and once that vertical exists it walls `J1` off from
everything east of it. Every attempt collided with it.

So the two sense channels are now two horizontal rows, y=100 and y=114,
each laid out in signal order west to east:

```
+3V3 -> R5 1k -> node -> R3 100R -> J4        (closed limit)
+3V3 -> R6 1k -> node -> R4 100R -> J5        (open limit)
                  |
                  C3 / C4 to GND
```

`+3V3` now feeds both rows with one 14 mm vertical at x=152 that crosses
nothing, and each sense line comes in from `J1` above it or below it. The
layout is the routing plan; reading the board left to right reads the circuit.

### The one via pair

`SENSE_OPEN` is the exception. It has to get from `J1` pin 7 past that `+3V3`
vertical to the lower channel, and there is no way round it on one layer — so
it drops to B.Cu for 6 mm at y=104 and comes back up east of it. Those are the
only two vias on the board, and the 0.4 mm drill is the smallest hole in the
job.

It costs a 6 mm slot in the ground plane, which is the honest price. On a board
whose fastest edge is a 500 ms relay pulse, that is not worth a third layer.

### Two things the tact switch and the connectors taught

`SW_PUSH_6mm` has four legs in two internally connected pairs, numbered 1, 1,
2, 2. KiCad does not know the pairs are joined inside the switch, so it asks
for copper between them: pad 1 needed a 6.5 mm track, pad 2 did not, because
both its legs sit in the ground pour.

`J4` and `J5` carry their reference designator inside the silkscreen
label — `J4 CLOSED`, not `J4` plus a separate `CLOSED`. KiCad auto-places a
reference just above each connector, which is exactly where the label telling
you what to wire into it has to go, and they collided. Of the two,
`J4 CLOSED` on the board beats `J4` on the board and "closed limit" only in
this file. This outlived the terminal blocks that caused it: `J4` and `J5` are
2.54 mm headers now and the collision would not recur, but one piece of silk
per connector saying both things is still better than two.

### Field connectors

All three sit in one column on the right edge, on a 14 mm rhythm, so every
field wire leaves the board the short way and none of them crosses it.

**Every pin is named on the silkscreen**, in the margin to the right of the
connector column, level with the pad it names. You should not need this table
with the board in your hand — it is here to check the board against.

| | Part | Bottom pin | | Top pin |
|---|---|---|---|---|
| `J4` | 2-pin header | 1 `SIG` closed limit | | 2 `GND` |
| `J5` | 2-pin header | 1 `SIG` open limit | | 2 `GND` |
| `J3` | 3-pin header | 1 `+5V` = `DC+` | 2 `GND` = `DC-` | 3 `IN` |

Pin 1 is the bottom pin on all three, so read each connector upwards from the
board's bottom edge rather than downwards from its label.

`J4` and `J5` are a dry contact and so electrically symmetric — swapping the
two cores does nothing at all. Their labels are there for the shield drain,
which has to land on `GND` specifically, and because nothing about a connector
tells a reader whether it is symmetric or polarised. `J3` is genuinely
polarised: pin 1 is `WALL+`, carrying Q1's collector, and pin 2 is `WALL-`,
which is this board's GND. Swap them and the opener's pull-up lands on our
ground rail with Q1 across nothing.

Since 2026-11-28 all three are 5 mm screw terminals rather than pin headers,
rotated so the pads run vertically and the wire entry faces the board edge.
They no longer carry per-pin labels on every pad — an 8.9 mm block leaves no
room east of itself, and the signal pads each have a track arriving at exactly
the height their label wanted. Only the pads with nothing routed into them are
named: `DRN`, `GND`, `GND`, `W-`, `W+`. That is the information that matters,
since the drain has to land on `GND` specifically and the signal pad is then
the other one. `J4` and `J5` are
turned the same way so that the rule is one rule rather than two, which also
puts their GND pin above their signal pin.

`J4` and `J5` dropped their third pin, which was a dedicated shield drain. The
drain now shares the GND pin with the switch return. That is a real
simplification rather than a free one — shield current and return current share
a conductor — and it does not matter here: the shield is keeping opener motor
noise off a switch contact carrying 3 mA, with `C3`/`C4` already across the
inputs. Ground the drain at this end only; both ends makes a loop.

These were 3-way screw terminals before they were headers, and that trade is
worth flagging rather than burying. A 2.54 mm header with a crimped housing has
no strain relief and backs out under vibration, and the two limit-switch cables
run the length of the garage to switches on a moving rail — exactly the service
a screw terminal is better at. Strain-relieve all of it at the enclosure wall
so a connector is never what takes the pull.

If the limit-switch connections ever work loose, this is the first place to
look, and swapping those two footprints back is a one-line change in
`circuit.py`. Whatever is used, strain-relieve both cables at the enclosure
wall so the connector is never what takes the pull.

### What the silkscreen actually says

Component **values are not printed**. Every `Value` field sits on `F.Fab`,
which is an assembly-documentation layer and is not in the Gerber export, so
`ESP32 30-pin right`, `Relay module`, `100nF` and the rest exist in the design
file and never reach the board. The full printed set is 25 items:

| Source | Content |
|---|---|
| Reference designators | `C1` `C2` `C3` `C4` `J1` `J2` `R2` `R3` `R4` `R5` `R6` `SW1` |
| Pin names | `D32` `D33` `D26` `D23` `GND` x2 `3V3` `VIN` |
| Connector labels | `J3 RELAY` `J4 CLOSED` `J5 OPEN` |
| Notes | `ANTENNA - NO POUR` `GARAGE DOOR CONTROLLER` |

`J3`, `J4` and `J5` have no separate designator because it is folded into their
label. Their reference fields are hidden, and parked inside their own
footprints by `REF_POS` so they do not ghost over anything in the editor.

### The resistor mix-up this board invites

**`R3` and `R4` are 100R. `R5` and `R6` are 1k.** Four identical axial
resistors, two values, sitting in adjacent positions in two identical channels,
with no value printed next to any of them. Fitting a pair the wrong way round
is easy and silent.

It is also the one assembly error on this board with a delayed consequence
rather than an obvious one. The 1k sets the roughly 3 mA of wetting current
that breaks the sulphide film on a silver microswitch contact; the 100R limits
C3/C4's discharge into those contacts to about 33 mA. Swap them and you get
roughly 30 mA of wetting current and almost no discharge limiting. The door
would work perfectly on the bench and the limit switches would pit themselves
shut over months — exactly the failure the resistor pair exists to prevent.

Check the two pairs against this file before powering it, or print the values:
folding them into the designators the way the connectors already do it
(`R5 1k`, `R3 100R`) costs no extra silk items, only width, and
`check_silk_text_collisions()` will say immediately whether they fit. Not done
yet — see `docs/open-questions.md`.

### The antenna, honestly

The keepout is real: no pour on either layer over the module's first 20 mm.
But the module does **not** overhang the board edge in this placement — `J1`
pad 1 sits 6 mm inside it, so the antenna ends up over bare FR4 rather than
over air. Getting a true overhang means pin 1 about 2 mm from the edge, which
leaves under a millimetre of copper-to-edge clearance on the pad ring, or a
notch cut in the outline. Bare FR4 with no pour under it is a long way better
than a ground plane and is probably fine in a garage with the router in it.
Worth revisiting if the signal disappoints — move the sockets up and notch the
outline.

### Design rules

Encoded in `garage-controller.kicad_pro`, so DRC means something. The minimums
are a fab's standard-process capability rather than taste — DRC should fail
when an edit goes below what the cheapest process can actually make.

| Setting | Value | Reason |
|---|---|---|
| Signal tracks (`Default`) | 0.3 mm | Sense inputs and the relay `IN` line carry microamps to milliamps |
| Power tracks (`+5V`, `+3V3`, `GND`) | 0.5 mm | The ESP32 pulls 250-500 mA in radio bursts |
| Vias | 0.8 mm pad / 0.4 mm drill | Two of them, both on `SENSE_OPEN` |
| Minimum clearance | 0.127 mm | JLCPCB standard process |
| Minimum track | 0.127 mm | JLCPCB standard process |
| Minimum hole | 0.3 mm | JLCPCB standard process |
| Minimum annular ring | 0.13 mm | JLCPCB standard process |
| Copper | 1 oz / 35 um | Standard, and ample here |

What the board actually uses is well clear of all of those:

| | Design | Cheapest process allows |
|---|---|---|
| Narrowest track | 0.3 mm | 0.127 mm |
| Tightest clearance | 0.27 mm | 0.127 mm |
| Smallest hole | 0.4 mm | 0.3 mm |
| Smallest annular ring | 0.2 mm | 0.13 mm |

The 0.27 mm is the tight spot, and it is deliberate: `SENSE_CLOSED` and
`SENSE_OPEN` thread between `J2`'s pads, where a 2.54 mm pitch and 1.7 mm pads
leave an 0.84 mm gap. A 0.3 mm track down the middle leaves 0.27 mm either
side. That was measured by bisecting with DRC, not by arithmetic: clean at
0.27 mm, two violations at 0.30 mm.

## Board size and fab

88 x 50 mm, two layers, FR-4 1.6 mm. The outline is exactly 88.000 x
50.000 mm — fabs cut to the Edge.Cuts centreline.

**The dev board overhangs the bottom edge on purpose.** Its USB-C socket is the
only power inlet, so it has to clear the board for a cable to reach the
enclosure wall. `J1`/`J2` pin 15 sits 4.44 mm above the bottom edge, and
everything on the module below that — the last few millimetres of its PCB and
the connector itself — hangs over the edge. This is why the board is 50 mm tall
rather than 62: the strip of board that used to sit under the USB-C had to go,
and the power and relay cluster moved up into the band `C3` and `C4` vacated.

It was 100 x 72 and came down in three steps. The first took the edges in to the
content: the old ones were set by silkscreen and by a `+5V` detour down the
left margin, none of which had to be where it was. The second moved `C3` and
`C4` from below their sense channels to above them, which cleared the whole
y=118..127 band and let `C1`, `C2`, `R2` and `J3` come up 4-5 mm each — 6 mm
off the height, and five fewer track segments because several runs got shorter
at the same time.

Width is now floored by the dev board: 25.4 mm between pin rows plus the
resistor chains beside it. Height is the module's 35.6 mm of pin length plus
the power and relay cluster below it. Going materially smaller means a
different topology, not more tidying.

`gen_pcb.py` writes `gerbers/` and `garage-controller-gerbers.zip` once DRC is
clean, and never before: a stale zip next to a fixed board is a trap worth not
setting. 61 plated holes including the two vias, 4 unplated 3.2 mm mounting
holes, kept in separate drill files so the mounting holes cannot come back
plated.

Quoted at JLCPCB on 2026-11-07, 5 pieces delivered to New Zealand, and
re-quoted at the smaller size the same day:

| | USD |
|---|---|
| 5 boards, 2-day build | 4.00 |
| DHL Express, 2-4 business days, ~0.2 kg | 21.38 |
| **Total** | **25.38** |

**The shrink saved nothing.** The 5-piece special offer is flat up to
100 x 100 mm and the shipping tier did not move — only the parcel weight
changed. Checked at 100 x 72 and again at 83 x 68: identical total both times,
and 83 x 62 cannot be dearer than a size already quoted. What the smaller board
buys is enclosure choice.

Roughly NZ$42-45; treat that as soft, because the rate sources disagreed. Their
JLCONE desktop app quotes $2.00 for the same boards. 15% GST on imports under
NZ$1000 is collected by registered overseas suppliers, so expect a few dollars
more at checkout. No duty at this value.

That quote was entered by hand from these dimensions — the Gerbers have not
been uploaded to a fab, so no fab's own DFM check has seen them yet. Nothing in
the geometry table above should surprise one.

## Before ordering

```
python3 hardware/gen_kicad.py
<kicad python> hardware/gen_pcb.py
kicad-cli sch erc --exit-code-violations --severity-error --severity-warning \
  -o /tmp/erc.rpt hardware/garage-controller.kicad_sch
```

`gen_pcb.py` runs DRC itself and refuses to export fab files unless violations,
unconnected items and schematic parity are all zero. `kicad-cli pcb render`
gives a 3D view of both sides worth a look before you spend money.

One thing still blocks an order:

- **How far the module's PCB extends past pin 15**, which decides whether the
  USB-C socket really clears the board edge. Pin 15 sits 4.44 mm above the
  bottom edge, so the module has to reach more than 4.44 mm beyond it. From a
  photograph it looks like roughly 7 mm, leaving about 2.5 mm of margin — but
  that was read off a picture, which is exactly the standard this project
  refuses elsewhere. Measure pin 15 centre to the face of the USB-C shell.

  Row spacing used to be the other blocker. It was measured on 2026-11-08 and
  is confirmed at 25.4 mm — see the pinout section above.

And one thing no tool will catch:

- **`J3` pin order** against the module's own silkscreen. It is `DC+`, `DC-`,
  `IN` here; confirm that is the order on your module before you trust the
  labels, because three flying leads are easy to get wrong and the consequence
  is 5 V on an input.

`C1` polarity is no longer on this list — the 3D render shows the `+` marking
on pad 1, which is the pad on `+3V3`. Check it again if the footprint ever
changes.

## Power

**Everything is powered through the dev board's own USB-C connector.** There is
no 5 V inlet on this board, and since 2026-11-28 there is no 5 V net either:
the relay coil was the only thing that wanted `VIN`, and Q1 runs off the
opener's own 5 V pull-up. `J1` pin 15 is now a no-connect and the board draws
nothing but 3V3.

The paragraphs below are kept because they are the measured record of how the
dev board's `VIN` behaves, and a future revision that puts a 5 V load back on
this board will want them. The relay bench test of 2026-11-06 ran with the
module powered from `VIN` on a USB-powered board and the contacts closed on
command. `VIN` sits near 4.7 V rather than 5 V because of that diode,
which a 5 V relay pulls in on comfortably.

`J6`, a 2-pin screw terminal for hardwiring 5 V, was on this board and has been
removed. What it bought was mechanical: a screw terminal outlasts a USB plug on
something living on a ceiling for years, and it kept the dev board's connector
out of service. With it gone, **the dev board's USB-C connector is the single
mechanical weak point of the build** — it is a surface-mount part on a cheap
module, and it is what the supply cable hangs off.

So strain-relieve the USB cable at the enclosure wall, with a gland or a
P-clip, so that any pull is taken by the box and not by the connector. If it
ever does fail, restoring `J6` is a four-line change: add it back to
`COMPONENTS`, to `+5V` and `GND` in `NETS`, and to `PLACEMENT`.
