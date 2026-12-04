# Shopping list

Grouped by stage, so you can order stage 1 and start work before deciding
anything else. Prices are indicative.

## Where to buy — New Zealand

### Pick the ESP32 variant first

This decides more than price. **Get a plain ESP32-WROOM-32 DevKit, not an
ESP32-S3.**

On the ESP32-S3, GPIO 26 to 32 are wired to the SPI flash and PSRAM and are not
available, and GPIO 33 to 37 go the same way on octal-PSRAM variants. This
project uses GPIO 26, 32 and 33 — every one of them unusable on an S3. HomeSpan
supports the S3 perfectly well, so it would work, but the pin assignments,
[circuit design](circuit.md), [breadboard layout](breadboard.md) and the KiCad
netlist would all need redoing.

The original ESP32 is also cheaper and better documented. There is no upside
here for the S3 unless you want the camera.

### Suppliers, cheapest first

| Supplier | Cost | Lead time | Notes |
|---|---|---|---|
| **AliExpress** | Lowest by a wide margin | 2-4 weeks | Everything in one order. Variable quality, no returns worth having |
| **Amazon AU** | Low | ~1-2 weeks | **Ships to New Zealand, free delivery over NZD 73.62** — this order lands near that. Good middle ground |
| **Surplustronics / Mindkits** | Moderate | Days | New Zealand based, real support, narrower catalogue |
| **element14 / RS / DigiKey NZ** | Moderate per part, high shipping | Days | Genuine parts with datasheets. Worth it for the DevKitC specifically |
| **Jaycar** | Highest | Same day | Physical stores nationwide. Buys you speed and returns, nothing else |

**Amazon AU is the best fit for the stated goal** — one order, one shipping
charge, delivered to New Zealand, at a fraction of Jaycar's component prices.

### Where the money actually is

Only two lines in this BOM matter for cost:

- **The ESP32 board.** Jaycar's Duinotech is several times the price of a
  generic ESP32-WROOM-32 DevKit elsewhere
- **The reed switches.** Alarm-style door contacts are cheap in multipacks and
  expensive singly

Everything else — resistors, capacitors, the transistor, the diode, the button
— is pennies wherever you buy it. Buy an assortment kit once and stop thinking
about it. Do not optimise these; the shipping costs more than the parts.

### A starter kit is not a silly way to buy this

Even setting aside whether you want one: a starter kit bundles the breadboard,
jumper leads, resistors, LEDs, transistors and buttons, which is most of stages
1 and 2, usually for less than the parts cost separately. Just check it has an
**ESP32-WROOM-32** rather than an S3, and expect to add the reed switches and a
relay regardless — kits rarely include either.

### Still needed whatever you choose

- Reed switches — alarm door contacts, normally open, with magnets
- Relay — a 5 V coil SPDT or SPST-NO, or a relay module
- 5 V USB supply, enclosure, terminal blocks for the permanent install

## What was actually ordered — Amazon AU, Oct 2026

In the basket, not ordered. Subtotal $83.97, above the NZD 73.62 free-delivery
threshold.

| ASIN | Item | Price | Covers |
|---|---|---|---|
| B0DNSNXTG2 | 2x ESP-WROOM-32, 30-pin, **Type C** | $22.89 | The microcontroller, plus a spare. USB-C matches your charger |
| B0772K3L6W | ELEGOO Upgraded Electronics Fun Kit | $28.22 | 830 breadboard, jumpers, resistors, capacitors, LEDs, diodes, transistors, buttons, power module |
| B0772GW88Q | ELEGOO 3x 400-point breadboards | $10.44 | A board for the ESP32 to sit on by itself |
| B0BTRM5GR3 | DIGISHUO 2x 5V relay module, opto-isolated | $8.97 | Relay, with selectable high/low trigger |
| B0F5424XJ6 | DIGISHUO 10x KW12-3 roller lever microswitch | $12.54 | Limit sensing, actuated by the trolley knob |
| B081QYPHHP | ElectroCookie 2x stripboard, 96 x 89 mm, power rails | $13.58 | The permanent board, once the breadboard is proven |

**Subtotal $94.02.** Four are DIGISHUO and two ELEGOO plus the ElectroCookie board, so the order
consolidates to three sellers.

### Substitutions this forces

**PN2222 instead of 2N3904.** The kit's PN2222A handles more collector current
than the 2N3904 and is otherwise identical here; `circuit.py` names it
directly. The flyback diode substitution this section used to describe is moot
— there is no coil and no diode since 2026-11-28.

**Check the TO-92 lead order before soldering.** The KiCad symbol is E-B-C and
the ON Semi part matches, but kit-marked "PN2222" parts are sometimes C-B-E.
Diode test: the base forward-conducts to both other leads with the red probe
on it, and of those two the higher reading is the emitter.

**The relay module replaces the discrete drive on the breadboard.** The module
carries its own opto-isolator, driver transistor and flyback diode, so `Q1`,
`R1`, `R2` and `D1` are not needed while prototyping. It has a **selectable
high/low level trigger** — set it to **high level** so the relay energises on a
GPIO high, which keeps the boot-safe behaviour the design depends on. Fit the
10 k pull-down on the module's `IN` pin regardless.

The discrete drive in [circuit.md](circuit.md) remains the design for the PCB.

### Still outstanding

- **Nothing.** The 10-pack covers both limits with eight spares.
- **ESP32 is 30-pin, USB-C** — confirmed on the listing. The netlist has been
  regenerated for it. 30-pin pinouts still vary between makers, so check the
  silkscreen before routing a PCB.
- **Not ordered:** enclosure,
  terminal blocks, pin sockets for the ESP32. All install-phase, none needed
  to start.
- **Check you have:** a data-capable USB-C cable (many charger cables are
  power-only) and a multimeter. The multimeter is not optional — the bench
  test depends on it.

## Already have

| Item | Note |
|---|---|
| Apple TV HD (A1625) | Home hub — gives remote access and automations |
| 2-core 22 AWG shielded cable, 20 m | Sensor runs |
| DoorWorks opener | Four terminals: `WALL+`, `WALL-`, `COM`, `+24VDC`. The wall pair reads 5 V open circuit and shorting it triggers the door |
| 220 V ceiling socket above the opener | Powers the controller |

## Stage 1 — write the firmware

Everything needed to build the complete HomeKit accessory and debug the whole
state machine on a desk. No relay, no garage door.

| # | Item | Spec | ~Cost |
|---|---|---|---|
| 1 | ESP32 dev board | ESP32-WROOM-32, **30-pin, USB-C**. Not an ESP8266, not an S3 | $11 |
| 2 | Breadboard, full size | 830-point (63 columns) — for the circuit | $5 |
| 3 | Breadboard, half size | 400-point — for the ESP32 on its own | $3 |
| 4 | Jumper wire kit | Male-male, 120 pieces, assorted lengths | $5 |
| 5 | LED | 5 mm, any colour — stands in for the opener | $0.20 |
| 6 | Resistor | 330 ohm, for the LED. **Not optional** — a bare LED clamps the line at its forward voltage and the real drive then never works | $0.10 |
| 7 | USB cable | USB-C, **data capable** — many charging cables are power-only | $3 |
| | | **Stage 1 total** | **~$23** |

Two breadboards because ESP32 dev boards are too wide to leave usable holes
beside them. The ESP32 gets the small one to itself; the circuit goes on the
full-size board, which needs 63 columns for the layout in
[breadboard.md](breadboard.md).

A spare ESP32 is worth considering at $7 if you are new to this.

## Stage 2 — the real circuit

| # | Item | Spec | ~Cost |
|---|---|---|---|
| 8 | Transistor | PN2222A NPN (2N3904 equivalent) | $0.20 |
| 9 | Resistors | 3 x 1 k, 1 x 10 k, 2 x 100 R | $1 |
| 10 | Capacitors | 100 uF electrolytic, 2 x 100 nF | $0.60 |
| 11 | Push button | 6 mm tactile, normally open | $0.20 |
| 12 | Limit switches | 2 x KW12-3 hinged roller lever microswitch, SPDT | $3 |
| | | **Stage 2 total** | **~$5** |

**No relay, no flyback diode.** Both left the design on 2026-11-28 — the
transistor switches the opener's wall-switch pair directly. If you are
following an older copy of this list, see
[circuit design](circuit.md#the-decision-that-matters-most) for why, and for
the isolation this gives up.

Buy resistors and capacitors as an assortment kit rather than singly — it
costs about the same and saves a second order when you want a different value.

## Installation

| # | Item | Spec | ~Cost |
|---|---|---|---|
| 13 | USB power supply | 5 V, 1 A minimum | **Have one** — USB-C charger | — |
| 14 | USB-C cable | Jaycar WC8000, 1 m USB 2.0 C-to-C. Captive through a half-moon notch at the lid seam | $9.90 |
| 15 | Enclosure | Jaycar HB6014, flanged ABS, 83 x 54 x 31 mm | $7.20 |
| 16 | Screw terminals | 2 x HM3172 (2-way) + 1 x HM3173 (3-way), 5 mm pitch. The 3-way goes on the closed channel so the shield drain gets its own pin | $6 |
| 17 | Stripboard | Veroboard, approx 100 x 70 mm | $2 |
| 18 | Pin sockets | 2 x 1x15 female, 2.54 mm, for the dev board — or one 1x40 strip cut down | $2 |
| | | **Install total** | **~$27** |

The terminal blocks interlock, so the 2-way and 3-way clip into one rigid
7-terminal strip if you want them to. The PCB does not rely on that — the
blocks sit on a 14 mm rhythm rather than a continuous 5 mm pitch.

Skip 18 and 19 if you order a PCB instead — see
[hardware/README.md](../hardware/README.md). A fab run is about $5 for five
boards plus roughly $20 shipping, and takes one to two weeks.

## Tools

| Item | Needed for | Status |
|---|---|---|
| Soldering station | Stripboard assembly | **Ordered** — TOPEX 60 W digital, `B08PHWD6DW`, $61.69 |
| Multimeter | **The bench test.** Not optional — it is what proves the opener cannot be triggered by a reboot | Check you have one |
| Data-capable USB-C cable | Flashing the ESP32 | Check — many charger cables are power-only |
| Wire strippers | Sensor cable | Check you have one |
| Magnifying lamp | Checking solder bridges and stripboard track cuts | **Ordered** — 2-in-1 clip-on magnifier lamp, `B0GVZK7ZLP`, $41.80 |

### USB cable

**The board is USB-C.** Confirmed on the physical board, so the micro-USB
advice this section used to carry is gone.

One thing still to check before relying on a C-to-C cable with a C-only
charger: a USB-C source supplies no power until it sees 5.1 kOhm pull-downs on
the CC pins, and not every dev board fits them. Plug the board into the
USB-C charger with a C-to-C cable and see whether it powers up. If it does
not, the board lacks the resistors and you want a USB-A-to-C cable plus an
A-type charger instead.

Buy a **data** cable either way — it is also the programming link.

### On the magnifier

Bought on verified price and stock, not on the magnification figure. **Ignore
magnification claims on these entirely** — a "12X" or "30X" lamp means a small
spot lens with a few centimetres of working distance, under which a soldering
iron physically does not fit. What matters is a large lens, a long working
distance and bright adjustable light.

The one unknown on this unit is the lens size, which the listing does not
state. If it turns out small, it is returnable.

A cautionary note on the SainSmart `B0FVS6W8ZQ` considered earlier: its buy box
reads "No featured offers available", and the only actual offer is **$122.76**,
not the $41.80 originally quoted here in error. Check the buy box, not a price
scraped from elsewhere on the page.

### On the soldering station

Conventional ceramic heater rather than cartridge tips. That is enough here —
cartridge tips matter most for heavy work like ground planes and desoldering,
and this build is about forty through-hole joints on thin board.

**Check what tip it ships with.** These usually come with a fine conical point,
which is the worst shape for through-hole: very little contact area, so heat
transfers slowly and the iron sits on the joint too long. A 1.5-2 mm **chisel**
tip is much better and costs a few dollars.

## Totals

| | Running |
|---|---|
| Stage 1 only | ~$23 |
| Stages 1 + 2 | ~$33 |
| Everything, stripboard build | ~$50 |

Stage 1 on its own gets a working garage door opener into the Home app, with
Siri and remote access through your Apple TV. It just won't be attached to a
garage door yet — which is the right place to find out whether the firmware
behaves.

## ELEGOO kit contents — verified

Confirmed against the manufacturer's parts list. Every value the design needs
is present:

| Design ref | Kit item |
|---|---|
| `R1`, `R5`, `R6` 1 k | Resistor 1 kOhm x10 |
| `R2` 10 k | Resistor 10 kOhm x10 |
| `R3`, `R4` 100 R | Resistor 100 Ohm x10 |
| LED series resistor (stage 1) | Resistor 330 Ohm x10 |
| `C1` 100 uF | Electrolytic 100 uF 50 V x5 |
| `C3`, `C4` 100 nF (and `C5` on the breadboard) | "104" ceramic x10 |
| `SW1` | Button x10 |
| Stage-1 LED | Red LED x10 |
| `Q1` | PN2222 x5 |

**The "104pF Ceramic Capacitor" label is wrong.** `104` is a marking code: 10 x
10^4 pF = **100 nF**. Those orange discs are `C3` and `C4` on the PCB, plus
`C5` if you are building the breadboard — the PCB leaves `C5` off, because
HomeSpan's three-second button hold already debounces it. The 22 pF parts
genuinely are 22 pF and are not used here.

The PN2222 transistors mean the opener drive can be built without another
order — it is three parts now (`Q1`, `R1`, `R2`) and the kit has all of them.
The diodes in the kit are no longer needed by this design; `D1` left with the
relay coil.

**The kit's "40Pin Header x2" are male pins.** Seating the ESP32 on stripboard
needs **female sockets**, which are not in the kit.

