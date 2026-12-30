# Hardware Design

## Bill of materials

Prices are indicative.

| # | Item | Specification | Notes | ~Cost |
|---|---|---|---|---|
| 1 | ESP32 dev board | ESP32-WROOM-32, **30-pin, USB-C** | Original ESP32. Avoid ESP8266 and ESP32-S3 | $11 |
| 2 | Transistor | PN2222A NPN (2N3904 is fine too) | Switches the opener's wall-switch pair directly. **No relay** — see [circuit design](circuit.md) | $0.20 |
| 5 | Limit switches | 2 x hinged roller lever microswitch, SPDT | Actuated by the trolley knob. See [circuit design](circuit.md) | $3 |
| 6 | USB power supply | 5 V, 1 A minimum | Into the ceiling socket above the opener. Buy a reputable one | $5 |
| 7 | Resistors | 3 x 1 k, 1 x 10 k, 2 x 100 R | Base drive, base pull-down, two wetting pull-ups, two input series | $1 |
| 8 | Capacitors | 100 uF electrolytic, 2 x 100 nF | Rail bulk and input filtering. The 10 uF ceramic was dropped 2026-11-28 | $0.60 |
| 9 | Push button | Momentary tactile, normally open | HomeSpan pairing and factory reset | $0.20 |
| 10 | Enclosure | Jaycar HB6014, flanged ABS, 83 x 54 x 31 mm | The relay module no longer has to fit in it, which is why it got smaller. **The current PCB is 88 mm wide and does not fit this box** — see [open questions](open-questions.md) | $7.20 |
| 11 | Terminal blocks | 2 x 2-way + 1 x 3-way PCB screw terminal, 5 mm pitch (Jaycar HM3172 / HM3173) | Opener and both sensor runs. The spare terminal on the 3-way gives the closed channel's shield drain its own pin | $6 |
| 12 | Sensor cable | 2-core 22 AWG shielded, 20 m | Already on hand | — |
| | | | **Total** | **~$36** |

Why a surface-mount door contact rather than a bare reed switch: they have a
mounting flange, a matched magnet, and a working gap of 15-25 mm. A bare glass
reed needs a few millimetres of alignment, which a garage door will not give
you repeatably.

## Power

A 5 V USB supply into the 220 V ceiling socket directly above the opener — the
same socket that already feeds the opener itself.

```
220 V ceiling socket -> 5 V USB PSU -> ESP32 VIN / GND
```

The board's onboard LDO takes 5 V down to 3.3 V, dropping 1.7 V at roughly
0.5 W, which it dissipates without complaint. Nothing else draws from the 5 V
rail any more: the relay coil was the only load on VIN, and Q1 runs off the
opener's own pull-up. `J1` pin 15 is a no-connect.

Why this rather than the opener's `+24VDC` terminals:

- **Serviceable.** If the supply dies it is a ten-second swap with no tools,
  rather than a soldering iron on a ladder
- **Isolated from the motor.** Motor start cannot brown out the ESP32, so there
  is no bulk capacitance sizing to get right
- **No unknowns.** The 24 V rail's current capacity was never established —
  nothing currently draws from it
- **Nothing to specify.** No step-down converter, no transient protection, no
  fuse, no electrolytics ageing in a hot ceiling space

Buy a decent supply rather than the cheapest available. It is the single part
whose failure takes the whole controller offline, and it lives in a hot garage
for years — Mean Well or a reputable brand-name charger, not a no-name brick.

Fit the 100 uF electrolytic at the ESP32's `3V3` pin anyway.
The radio pulls 250-500 mA for a few milliseconds on every transmit, and a USB
cable has too much inductance to supply that. Without local decoupling you get
intermittent resets that look exactly like firmware bugs.

## Pin assignment

ESP32-WROOM-32. Pins chosen to avoid the strapping pins (0, 2, 12, 15), the
flash pins (6-11), the input-only pins (34-39, which have no internal pull-ups)
and UART0 (1, 3), which HomeSpan's serial CLI uses.

| Function | GPIO | Direction | Configuration |
|---|---|---|---|
| Opener trigger | 26 | Output | Drives Q1 base via 1 k; 10 k base pull-down holds it off at boot |
| Limit: door closed | 32 | Input | `INPUT_PULLUP`, switch to GND |
| Limit: door open | 33 | Input | `INPUT_PULLUP`, switch to GND |
| Status LED | 2 | Output | Onboard LED, driven by HomeSpan |
| Control button | 23 | Input | To GND — HomeSpan pairing and factory reset |

GPIO 26 was chosen for the trigger specifically because it has no
boot-strapping or JTAG function and is reliably low during reset. The firmware
constant is still called `PIN_RELAY`, which is now a misnomer; it is left alone
because renaming it touches three files to change nothing.

## Wiring

### Opener side

```
   DoorWorks terminal block
   (right-hand face of unit)

   WALL+        o──────────── J3.1, Q1 collector
   WALL-        o──────────── J3.2, this board's GND
   COM          o            not connected
   +24VDC       o            not connected
```

Four terminals, not three. `WALL+` and `WALL-` are a dedicated pair carrying
5 V open circuit — the opener's own pull-up on its low-voltage side. `COM` and
`+24VDC` are the accessory supply and nothing from this board touches them.

Triggering is a momentary short of `WALL+` to `WALL-`, exactly as the existing
Bluetooth module does today. That module runs on USB power with a bare
transistor, which is what settled the question of whether isolation was needed.

**There is no isolation any more, and that is a real change.** `WALL-` bonds
the opener's low-voltage common to this board's GND. It is safe because both
sides float — the opener's control side is isolated from mains and a USB wall
adapter has no earth reference — and it is **not** safe from an earthed laptop.
Bench accordingly.

The drive circuit, the 10 k base pull-down that keeps Q1 off through boot, and
the reasoning behind dropping the relay are in the
[circuit design](circuit.md).

### Sensor side

```
   3.3 V ──[R5 1 k]──┬── GPIO 32 ──[R3 100 R]──o─ switch (closed) ─o── GND
                     │
                  [C3 100 nF]
                     │
                    GND
```

Same for GPIO 33 with R6/R4/C4. R5 is a **contact-wetting pull-up** in parallel
with the ESP32's internal one — see
[Dry-circuit reliability](#dry-circuit-reliability--why-microswitches-need-help).
R3 limits current into the GPIO's protection diodes, and C3 shunts transients
at the pin. Neither is debounce — the R3/C3 time constant is 10 us against a
50 ms `DEBOUNCE_MS`, so software handles bounce entirely.

R3 is 100 R, not 1 k. With a 1 k pull-up a 1 k series resistor would leave the
pin at 1.65 V when the switch is closed, which is not a valid LOW. At 100 R it
sits at 0.31 V.

Each switch needs a signal and a ground, so with 2-core cable the two sensors
get separate runs: a metre or two to the open switch on the rail, and 6-7 m
down to the closed switch at the door. 22 AWG is far heavier than needed — the
wetting pull-up puts about 3 mA through the contacts, so the run's 3.5 ohm or
so of resistance is irrelevant.

Protect the closed-sensor run mechanically. It descends the frame to floor
level in a garage, where cables get knocked, leaned on and reversed into. Clip
it tight or use trunking. It does at least fail safe: a severed conductor means
the pull-up is never pulled down, so the door reads as not-closed rather than
falsely reporting shut.

### Shield termination

The cable is shielded. **Ground the drain wire at the controller end only**, to
the ESP32's GND. At the sensor end leave it unconnected and heatshrink it so it
cannot touch the door frame, the contact's terminals or anything else.

Grounding both ends creates a ground loop: any potential difference between the
two ground points drives current along the shield, injecting the noise the
shield exists to reject. In particular do **not** bond the shield to the opener
chassis or the door frame — both are earthed through the mains, so bonding
there as well as at the controller loops through the building earth.

The shield is a screen, not a conductor. The two cores carry signal and ground;
the drain wire carries neither.

Keep the 100 nF filter capacitors even though the shield makes them largely
redundant against motor noise. They cost a cent and they remain the inputs' ESD
protection, which a shield does not provide.

What the shield buys is a trustworthy closed-sensor reading. An unshielded 5-8 m
run beside a motor had a small chance of picking up switching transients that
look like contact bounce; debouncing would have absorbed them, but the shield
removes them at source. That is the sensor whose reading the whole system
depends on.

The microswitches are wired COM + NO, so the contact closes when the trolley
reaches the limit:

```
trolley at limit -> contact closed -> pin reads LOW -> door is at that position
```

This is a leftover from the reed-switch design and reads the same way round,
which is lucky rather than designed: a reed closes on magnet-present, a KW12-3
wired COM + NO closes on lever-pressed, and both mean "at this limit".

## Replacing the breadboard

| Option | Cost | Lead time | Trade |
|---|---|---|---|
| **Stripboard** | ~$2 | None | Tracks already there, cut a few. Ample for this part count |
| **Custom PCB** | ~$5 for five plus ~$20 shipping | 1-2 weeks | Professional, terminals properly anchored. Netlist already generated and verified |
| ESP32 screw-terminal breakout | ~$8 | Days | No main-board soldering, but nowhere tidy for the RC filters |

The permanent board is small: two pin-socket strips for the ESP32, six
resistors, three capacitors, the transistor, a button and three screw
terminals. Sixteen parts in all, which `hardware/circuit.py` is the list of.

### The board on the shelf is not stripboard, and that changes the build

The ElectroCookie board bought for this (`B081QYPHHP`, 96.5 x 88.9 mm) is sold
as a "Snappable Strip Board", which is marketing rather than description. Its
field is **3-hole groups**, each group three holes joined in a short vertical
pill, every group isolated from its neighbours. Nothing runs continuously
except the bus rails along the top and bottom edge of each quadrant. Verified
2026-11-08 against the manufacturer's own photographs at
[electrocookie.net](https://electrocookie.net); their dimensioned drawing also
shows the V-cut lines crossing at the centre, so it snaps into four
44.45 x 48.25 mm quadrants with M2 holes at the corners and centre.

**So there is nothing to cut.** Seat the dev board with its two pin rows
running *across* the groups and every pin lands in its own isolated group,
with two spare holes beside it for a wire or a component lead. It behaves like
a breadboard with 3-hole groups instead of 5, which is also why the breadboard
layout transfers across almost directly.

The orientation is the thing to get right, and it is the one mistake this
board still lets you make. Lay the dev board so its pin rows run *along* the
groups instead and three consecutive pins of the same row share a group —
three adjacent GPIOs shorted together, in three places per row. That is not
fixable by cutting either; the groups are too short to cut between.

### If you use genuine stripboard instead: cut the strips under the ESP32

Real stripboard's copper runs the length of the board. Seat the ESP32 across
it and pin 1 of the left header lands on the **same strip** as pin 1 of the
right header, and so on for all 15 pairs — every opposing GPIO shorted, 3V3
shorted to GND.

**Cut every strip passing under the board, in a line down the middle between
the two pin rows.** Fifteen cuts on the 30-pin board specified above —
one per opposing pin pair — which is exactly what a breadboard's centre channel
provides for free. A spot-face cutter does it, or a 3-4 mm drill bit
twisted by hand; you are removing copper, not drilling through.

The strips must run **perpendicular** to the headers. Running lengthwise along
a header row would short all 15 pins of that row together, which cannot be
fixed by cutting.

Choosing a board:

- **Size** — around 90-100 x 80 mm. The ESP32 alone is ~52 mm long, before
  passives and terminal blocks. 50 x 80 mm will be tight. Note that the
  generated PCB is 88 x 50 mm and the chosen enclosure is 83 mm wide, so the
  two do not currently agree
- **Power rails** — dedicated rails down the edges save sacrificing strips to
  5 V, 3V3 and GND, and the breadboard layout transfers more directly
- **Gold-plated pads** — resist oxidation and solder more easily

Plan the cuts on paper before soldering. Six resistors, five capacitors and the
sockets is enough to get wrong, and it is far cheaper to redraw than to
desolder.

### Relay module or discrete?

**Settled 2026-11-28: discrete, and with no relay at all.** The table below is
kept because the trade was real and someone rebuilding this with a bigger box
should see it.

| | For | Against |
|---|---|---|
| **Relay module** | Galvanic isolation for ~$3, no drive soldering | A second board to mount, wires between the two, and it does not fit an HB6014 |
| **Discrete transistor** | Everything on one anchored board, three parts, nothing to work loose | No isolation: the opener's `WALL-` bonds to this board's GND |

What decided it was space, not elegance — the module needs an enclosure the
project had already sized down. The isolation question came second, and was
answered by measuring the opener: `WALL+`/`WALL-` is a floating 5 V pair, and
a USB wall adapter is also floating, so bonding them is harmless.

**Recommended order of work:** stripboard first, run it for a month, then
order the PCB only if you still want it. That way the board you lay out is a
circuit you have proven rather than one you have drawn.

### Two things either way

**Socket the ESP32, do not solder it.** Pin sockets mean swapping the board
does not involve desoldering braid at head height. The spare ESP32 exists for
exactly this.

**Plastic enclosure, never metal.** A metal box around a Wi-Fi device is a
Faraday cage. Mount the board so the ESP32's antenna end sits near the edge of
the enclosure rather than buried behind its own PCB — see the antenna keepout
note in [the PCB guidance](../hardware/README.md).

## Mounting

The terminal block is on the **right-hand face** of the opener and the control
panel is on the underside. Mount the enclosure on or beside the right-hand side
of the motor housing so the run to the terminals is short.

### Sensor placement

**Both sensors mount on the rail, with the magnet on the trolley.** The trolley
runs the same path to the same stops every cycle, so it is a more repeatable
actuator than the door itself, which sags and shifts over the years.

| Sensor | Where |
|---|---|
| Closed | Rail, at the door end — where the trolley sits with the door shut |
| Open | Rail, at the motor end — where the trolley sits with the door up |

The controller lives beside the motor, so the open sensor is a short run and
the closed sensor is a few metres along the rail. Clip the shielded cable to
the rail; it is a natural cable route and keeps everything at ceiling height.

Nothing descends to floor level, which matters: a cable run down the door frame
is in reach of car doors, reversing bumpers and anything leaned against the
wall.

### Sensor type: roller microswitch or magnetic contact

The trolley has a small knob on its side, which makes a hinged **roller lever
microswitch** a natural fit — a defined actuator means both ends use the
identical bracket. A magnetic contact with the magnet on the trolley also
works. Both are a contact closure to ground on the same GPIO, so the firmware
is identical either way.

| | Roller microswitch | Magnetic contact |
|---|---|---|
| Trip point | Definite | ~20 mm window |
| In the trolley's path | Yes — must fold safely | No |
| Can work loose | Bracket only | Magnet can detach |
| Fooled by a stray magnet | No | Yes |
| Cost | ~$1.25 each in a 10-pack | ~$8 per set |

Buy both and settle it on the bench. At a few dollars for ten switches it costs
less than reasoning about it, and the breadboard stage is exactly where you
find out which triggers reliably on your rail.

### Dry-circuit reliability — why microswitches need help

With the ESP32's internal pull-up the sensor contacts carry about **73 uA at
3.3 V**. That is a dry circuit, and it is not enough energy to break through the
oxide and film that accumulate on open silver contacts. A mechanical microswitch
works perfectly on the bench and turns intermittent after a few years in a
garage.

Reed contacts are hermetically sealed in inert gas, which is exactly why reeds
are the standard part for low-level switching. So the electrical case favours
the magnetic contact even where the mechanical case favours the microswitch.

**If using a microswitch, wet the contacts.** Add an external **1 k pull-up**
to 3.3 V on each input and **drop the series resistor from 1 k to 100 ohm**.
That gives about 3 mA through the contacts instead of 73 uA.

The series resistor must come down or the logic breaks: a 1 k pull-up against a
1 k series resistor leaves the pin at 1.65 V when closed, which is not a valid
LOW. At 100 ohm it sits at 0.31 V.

Part chosen: **KW12-3 hinged roller lever**, bought as a 10-pack. Small body
(~20 x 10 x 6 mm) with a roller on a hinged lever.

Its lever is shorter than the full-size V-156, so it tolerates less over-travel.
That is manageable here because both the switch position on the rail and the
opener's electronic limits are adjustable — but it does mean positioning
deserves care, and it is why buying ten matters: you can afford to get it wrong
twice while finding the spot.

### Mounting a roller microswitch to the trolley knob

**The knob must come to rest ON the lever, not pass over it.** If the knob
rolls across the roller and continues to the stop, the switch gives a momentary
blip as it passes and is open again once the trolley settles. The firmware needs
a level — "the trolley is here now" — not a pulse. Position the switch so the
knob rides onto the lever and holds it folded for as long as the door sits at
that limit.

**Use a long hinge lever.** The trolley stops where the opener's electronic
limits put it, and that position drifts over time. A long lever gives a wide
band of travel over which it stays depressed, so the knob can arrive anywhere
within a centimetre or two and the switch stays made. A short lever or a plain
plunger would need millimetre accuracy and would be destroyed by an overshoot.

**Orientation.** The lever folds *along* the direction of travel, roller
leading, so the knob rolls onto it. Mounted backwards the knob drives into the
hinge and breaks it.

**Wiring.** Use **COM and NO**, so the contact closes when the lever is
depressed. That matches the magnetic contact's logic — closed to ground means
"at this limit" — so the firmware, `INPUT_PULLUP` and debounce are unchanged.

**Bracket.** The lever reacts its actuating force into the mounting, so fix the
switch rigidly. A small aluminium angle cable-tied to the rail is enough; the
force involved is a few newtons.

### If you use a magnetic contact instead

Magnet on the trolley, sensor body on the rail:

- Nothing in the trolley's path to collide with or jam against on an overshoot
- No mechanical wear across thousands of cycles
- A reed's 15-25 mm detection window is forgiving about alignment; a microswitch
  needs a precise trip point and enough force to actuate
- A bent microswitch lever can stop the door. A magnet cannot

### Fixing the sensors to the rail

**Find the position before you fix anything.** Tape the sensor on temporarily,
run the door through several full cycles with the ESP32 reading the pin, and
confirm it triggers reliably at both limits. A reed has a detection window a
couple of centimetres wide, so a band of positions works — settle in the middle
of that band, not at its edge.

#### Sensor body to the rail

| Method | Verdict |
|---|---|
| **Two cable ties around the rail** | **Preferred.** No modification, very strong, adjustable later, unaffected by heat or chain oil. Looks agricultural; nobody is looking at your garage ceiling |
| VHB double-sided tape | Tidier and permanent, but the rail carries chain lubricant and VHB on oily steel lets go within a year. Degrease twice with isopropyl alcohol if you use it |
| Drill and self-tap | Precise and permanent, but the rail is a structural member carrying the door's weight through the trolley. Not worth putting holes in when a cable tie does the same job |

#### Magnet to the trolley

VHB tape suits here — the magnet weighs a few grams and the trolley is clean
plastic rather than oily steel. A cable tie round the trolley body also works.

Two things to check before committing:

- It must not foul the emergency release mechanism
- It must clear the rail's internal profile along the **whole** travel, not just
  at the two ends

#### Do not use a magnetic mount

The rail is steel, so a magnetic base is a tempting way to hold things. Do not
do it anywhere near these sensors: a stray magnet holds the reed closed
permanently and the input reads "at limit" forever.

#### Alignment

Mount the sensor so the magnet arrives a few millimetres **before** the trolley
reaches its mechanical stop, giving overlap rather than coincidence. The sensor
should confirm arrival, not define it — then normal wear and small changes in
stop position cannot produce intermittent readings.

#### Cable routing

Run the cable on the **outside** of the rail, never inside where the trolley
travels. Clip it along the rail with a little slack at each end, and keep the
shield drain unterminated at the sensor end (see
[Shield termination](#shield-termination)).

### Why this is as truthful as a door-mounted contact

The emergency release decouples the trolley from the **chain carriage**, not
from the door arm. The trolley stays bolted to the arm, so it tracks the door
whether the chain is driving it or somebody is lifting the door by hand. The
sensors therefore report the door arm's position, which is the door's position,
in every normal mode of operation including manual use after a release.

The only way these can diverge is a mechanical failure of the opener itself —
a detached or broken door arm. At that point the trolley moves while the door
does not, but you have a broken opener rather than a sensing problem, and no
door-mounted contact would have helped you open it either.

There is no need for a third door-mounted sensor.
