"""The garage door controller circuit, as data.

The opener is driven by a discrete NPN switch on this board, not by a relay.
Decided 2026-11-28, and it reverses the 2026-11-06 decision to use a CW-025
opto-isolated module. Two things forced it:

  - The module does not fit. The enclosure is an HB6014, 83 x 54 x 31 mm, and
    once the dev board and this protoboard are in there is no room for a
    second board.
  - The opener does not need a relay. Its wall-switch input turned out to be a
    dedicated two-terminal pair, `WALL+` and `WALL-`, sitting at 5 V open
    circuit - a pull-up on the opener's own low-voltage side, separate from the
    `COM` / `+24VDC` accessory terminals. Measured 2026-11-28. A transistor
    pulling `WALL+` down to `WALL-` triggers it, which is what the commercial
    Bluetooth opener on the same door does.

So Q1 and its base resistor R1 come back. D1 does not: it was the relay coil's
flyback diode and there is no coil. K1 does not either - the click you hear
when the door triggers is the opener's own motor relay, which is on the far
side of this interface and none of our business.

WHAT THIS COSTS, stated plainly because the previous design existed to avoid
it: galvanic isolation is gone. `WALL-` bonds the opener's low-voltage common
to this board's GND. That is tolerable only because both sides are floating -
the opener's control side is isolated from mains, and a USB wall adapter has
no earth reference. It stops being tolerable the moment the board is powered
from an earthed laptop, which is exactly the configuration the bench work
happens in. Bench with the relay module on a flying lead, or accept that the
Mac's ground is bonded to the opener while you do it.

R2 survives again, and moves. It was a pull-down on the GPIO node; it is now a
pull-down on Q1's base, which is strictly safer. At the GPIO node the base
floats if either R1 or R2 goes open; at the base it floats only if R2 does. A
floating GPIO cannot drive the base either way - a high-impedance pin sources
no current, so the 10k wins - but an open R1 joint on this board is not a
hypothetical, and that is the failure that turns into a door opening by
itself.

The +5V net is gone. The module's DC+ was the only thing on this board that
wanted VIN, and the transistor runs off the opener's own 5 V pull-up, so
J1 pin 15 is now a no-connect and the board draws nothing but 3V3.

C2, the 10 uF ceramic across 3V3, is gone as of 2026-11-28. It was never
fitted on the hand-built board and it should not have been on the PCB either,
for a reason that is specific to a socketed module rather than general: the
dev board carries its own 100 nF a few millimetres from the WROOM, while C2
sits behind two socket pins worth 20 to 50 nH. That inductance blunts exactly
the high-frequency response a small ceramic exists for, so the part that
mattered was always C1 - bulk storage works on millisecond timescales, where
socket inductance does not come into it. HomeSpan has run on this board
without C2 and without a brownout. Removing it also returns a 7 mm disc and
its pads to a layout that is 5 mm too wide for its enclosure.

C5, the button debounce capacitor, is gone, and this is the one difference
between this board and the breadboard that was bench-tested on 2026-11-05. The
breadboard has it; docs/wiring-diagram.html draws the breadboard, not this
board, so the two legitimately differ there.

It is gone because it does nothing. HomeSpan's control button is polled as
triggered(3000, 10000) and PushButton only records a press once the pin has
read pressed continuously past that first threshold, with every bounce
restarting the timer. A press has to be held for three seconds before anything
happens. Contact bounce of a few milliseconds against a 3000 ms threshold is
not a problem a capacitor needs to solve.

C3 and C4 stay, and the difference is not inconsistency: those sit on wires
that run the length of the garage to switches on the rail, so they are
filtering picked-up noise, not contact bounce. The button is a 10 mm track to
a part on the same board.

The superseded relay-module drive, and the three KiCad pin-mapping traps the
original discrete drive ran into, are kept in README.md. Read that before
changing this interface again - every one of those traps is still there
waiting.

EXPECTED_PIN_NAMES is populated again. Q1 brings back a part whose pin order
can be checked by name, which is the mechanism that caught two of those three
traps. The one polarised part it still cannot check is C1: Device:C_Polarized
has unnamed pins, so its polarity has to be read off the footprint during
layout.
"""

# ref: (lib:symbol, value, footprint, description)
COMPONENTS = {
    "J1":  ("Connector:Conn_01x15_Socket", "ESP32 30-pin left",
            "Connector_PinSocket_2.54mm:PinSocket_1x15_P2.54mm_Vertical", "Dev board socket, left row"),
    "J2":  ("Connector:Conn_01x15_Socket", "ESP32 30-pin right",
            "Connector_PinSocket_2.54mm:PinSocket_1x15_P2.54mm_Vertical", "Dev board socket, right row"),
    "J3":  ("Connector_Generic:Conn_01x02", "Opener trigger",
            "TerminalBlock:TerminalBlock_MaiXu_MX126-5.0-02P_1x02_P5.00mm",
            "To opener: 1 WALL+, 2 WALL- - NOT COM, NOT +24VDC"),
    "J4":  ("Connector_Generic:Conn_01x03", "Switch closed",
            "TerminalBlock:TerminalBlock_MaiXu_MX126-5.0-03P_1x03_P5.00mm",
            "Closed limit: 1 signal, 2 GND return, 3 GND shield drain"),
    "J5":  ("Connector_Generic:Conn_01x02", "Switch open",
            "TerminalBlock:TerminalBlock_MaiXu_MX126-5.0-02P_1x02_P5.00mm",
            "Open limit: 1 signal, 2 GND - 1 m run, drain shares the return"),
    "SW1": ("Switch:SW_Push", "Control", "Button_Switch_THT:SW_PUSH_6mm", "HomeSpan pairing / reset"),
    # TO-92 lead order is NOT a given. The KiCad symbol is E-B-C (pin 1 E,
    # 2 B, 3 C) and the ON Semi PN2222A matches, but kit-supplied parts marked
    # "PN2222" or "2N2222" are sometimes C-B-E. Identify the real part with a
    # diode test before soldering: on an NPN the base forward-conducts to both
    # other leads with the red probe on it, and of those two the HIGHER
    # forward reading is the emitter.
    "Q1":  ("Transistor_BJT:PN2222A", "PN2222A", "Package_TO_SOT_THT:TO-92_Inline",
            "Opener trigger switch - collector to WALL+, emitter to WALL-"),
    # R1, R3 and R4 stand on end: 2.54 mm pad pitch instead of 10.16 mm.
    # R1 needs it to share the strip J3's third pin and the +5V run gave back;
    # R3 and R4 need it because a 5 mm screw terminal is 8.9 mm deep and a
    # horizontal 0207 reaching for it lands its far pad inside the block's
    # courtyard. R5 and R6 stay horizontal - nothing is crowding them.
    "R1":  ("Device:R", "1k", "Resistor_THT:R_Axial_DIN0207_L6.3mm_D2.5mm_P2.54mm_Vertical", "Q1 base series"),
    "R2":  ("Device:R", "10k", "Resistor_THT:R_Axial_DIN0207_L6.3mm_D2.5mm_P10.16mm_Horizontal", "Q1 base pull-down - SAFETY"),
    "R3":  ("Device:R", "100R", "Resistor_THT:R_Axial_DIN0207_L6.3mm_D2.5mm_P2.54mm_Vertical", "Closed switch series, and C3 discharge limit"),
    "R4":  ("Device:R", "100R", "Resistor_THT:R_Axial_DIN0207_L6.3mm_D2.5mm_P2.54mm_Vertical", "Open switch series, and C4 discharge limit"),
    "R5":  ("Device:R", "1k", "Resistor_THT:R_Axial_DIN0207_L6.3mm_D2.5mm_P10.16mm_Horizontal", "Closed switch wetting pull-up"),
    "R6":  ("Device:R", "1k", "Resistor_THT:R_Axial_DIN0207_L6.3mm_D2.5mm_P10.16mm_Horizontal", "Open switch wetting pull-up"),
    "C1":  ("Device:C_Polarized", "100uF", "Capacitor_THT:CP_Radial_D6.3mm_P2.50mm", "3V3 bulk - CHECK POLARITY IN LAYOUT"),
    "C3":  ("Device:C", "100nF", "Capacitor_THT:C_Disc_D5.0mm_W2.5mm_P5.00mm", "Closed sense transient clamp"),
    "C4":  ("Device:C", "100nF", "Capacitor_THT:C_Disc_D5.0mm_W2.5mm_P5.00mm", "Open sense transient clamp"),
}

# The sensor cable is 2-core shielded. J4 is a 3-way block and J5 a 2-way,
# which is not an inconsistency but a consequence of what is in the parts box:
# two 2-way and one 3-way, and the spare terminal is worth more on the closed
# channel than the open one.
#
# So the closed run - 6 to 7 m down the length of the garage - gets its own
# drain terminal, and shield current stops sharing a conductor with switch
# return current. The open run is about 1 m and keeps the shared pin, where
# that sharing costs nothing measurable. Neither case was ever going to matter
# much: the shield is keeping opener motor noise off a switch contact carrying
# 3 mA, not off a low-level analogue signal, and C3/C4 are already across the
# inputs. Ground the drain at this end only - both ends makes a loop.
#
# Each sense channel is 3V3 -> R5 1k -> pin -> R3 100R -> switch -> GND, with
# C3 across the pin to ground. The 1k puts about 3 mA through the contacts,
# enough to break the sulphide film on a silver microswitch; the 100R both
# protects the pin and limits C3's discharge into the closing contacts to
# roughly 33 mA, which is what stops the switch pitting itself shut.
#
# The trigger path is GPIO26 -> R1 1k -> Q1 base, with R2 10k base to emitter
# and the emitter on GND. R1 gives about 2.6 mA of base drive from 3.3 V less
# the 0.7 V Vbe, which saturates a PN2222A into anything the opener's 5 V
# pull-up can supply with three orders of magnitude to spare. Q1's collector
# saturates around 0.3 V at these currents, which the opener reads as a closed
# contact.
#
# WALL- is on GND. That is the isolation this design gives up - see the note at
# the top of this file before powering the board from anything earthed.
NETS = {
    "+3V3":         [("J2", "15"), ("C1", "1"), ("R5", "1"), ("R6", "1")],
    "GND":          [("J1", "14"), ("J2", "14"), ("J3", "2"), ("R2", "2"),
                     ("Q1", "1"),  ("C1", "2"), ("C3", "2"), ("C4", "2"),
                     ("SW1", "2"), ("J4", "2"), ("J4", "3"), ("J5", "2")],
    "TRIGGER":      [("J1", "9"),  ("R1", "1")],
    "Q1_BASE":      [("R1", "2"),  ("R2", "1"), ("Q1", "2")],
    "WALL_SW":      [("Q1", "3"),  ("J3", "1")],
    "SENSE_CLOSED": [("J1", "6"),  ("R3", "1"), ("C3", "1"), ("R5", "2")],
    "SW_CLOSED":    [("R3", "2"),  ("J4", "1")],
    "SENSE_OPEN":   [("J1", "7"),  ("R4", "1"), ("C4", "1"), ("R6", "2")],
    "SW_OPEN":      [("R4", "2"),  ("J5", "1")],
    "BTN":          [("J2", "1"),  ("SW1", "1")],
}

# Every DevKit header position not used above, flagged no-connect so that ERC
# reports only real problems instead of 22 standing errors that hide the next
# one. Derived from NETS rather than listed, so it cannot drift out of step
# with it: wire a spare GPIO and its flag disappears on the next generate.
# J1 pin 15 (VIN) joined this set on 2026-11-28 when the +5V net went away.
_used = {(ref, pin) for nodes in NETS.values() for ref, pin in nodes}
NO_CONNECT = {(j, str(p)) for j in ("J1", "J2") for p in range(1, 16)
              if (j, str(p)) not in _used}

# 30-pin DOIT ESP32 DevKit V1 - read off the actual board, not assumed.
# Verified against the board on 2026-11-04. Both headers numbered from the end
# AWAY from the USB-C connector.
#   J1 (left):  EN VP VN D34 D35 D32 D33 D25 D26 D27 D14 D12 D13 GND VIN
#   J2 (right): D23 D22 TX0 RX0 D21 D19 D18 D5 TX2 RX2 D4 D2 D15 GND 3V3
#
# Centre-to-centre distance between the two pin rows. MEASURED 2026-11-08,
# after carrying it as an assumption for most of this project's life.
#
# Counted on the 2.54 mm protoboard rather than with calipers, which is the
# more reliable way round: offering the module up to the grid gives 11 hole
# positions from pin row to pin row inclusive, so 10 gaps, so 10 x 2.54 =
# 25.4 mm exactly. A caliper reading of "about 25" could not have told 1.0 in
# from 0.9 in with confidence; a hole count can only be an integer, so it
# either lands or it does not.
#
# This was the number blocking the PCB order - gen_pcb.py places J1 and J2
# from it, and getting it wrong is five scrap boards.
DEVKIT_ROW_SPACING_MM = 25.4

DEVKIT_PINOUT = {
    ("J1", "6"): "GPIO32", ("J1", "7"): "GPIO33", ("J1", "9"): "GPIO26",
    ("J1", "14"): "GND",
    ("J2", "1"): "GPIO23", ("J2", "14"): "GND", ("J2", "15"): "3V3",
}

# What each symbol's pins must be, re-checked against the installed libraries.
# Transistor_BJT:PN2222A extends Q_NPN_EBC, verified 2026-11-28 by reading
# Transistor_BJT.kicad_sym. If a KiCad update ever reorders it, the netlist
# would silently put the collector on GND - hence the check.
EXPECTED_PIN_NAMES = {
    "Transistor_BJT:PN2222A": {"1": "E", "2": "B", "3": "C"},
}
