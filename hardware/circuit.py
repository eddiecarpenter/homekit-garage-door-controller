"""The garage door controller circuit, as data.

The relay is a CW-025 opto-isolated module on its own small board, not a relay
on this one. Decided 2026-11-06 after a bench test: it gives the same
active-high guarantee the discrete drive was chosen for, without the soldering.
So Q1, its base resistor R1, the flyback diode D1 and the relay K1 are gone,
and J3 is now a 3-pin header carrying DC+, DC- and IN out to the module. The
opener cable lands on the module's own screw terminals, which means this board
no longer touches the opener's circuit anywhere.

R2 survives the change and still earns its description. The 10k now holds the
module's IN low through the boot window instead of Q1's base. Same job: an
undriven GPIO is high-impedance until firmware takes it over, and the relay
must not fire on reset or brownout.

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

The superseded discrete drive, and the three KiCad pin-mapping traps it ran
into, are kept in README.md. Read that before putting a relay back on this
board - every one of those traps is still there waiting.

EXPECTED_PIN_NAMES is empty now, and that is a loss worth naming rather than
hiding: every part whose pin order could be checked by name has left the
circuit. The one polarised part remaining, C1, has unnamed pins in
Device:C_Polarized, so this mechanism cannot check it at all. Its polarity has
to be read off the footprint during layout instead.
"""

# ref: (lib:symbol, value, footprint, description)
COMPONENTS = {
    "J1":  ("Connector:Conn_01x15_Socket", "ESP32 30-pin left",
            "Connector_PinSocket_2.54mm:PinSocket_1x15_P2.54mm_Vertical", "Dev board socket, left row"),
    "J2":  ("Connector:Conn_01x15_Socket", "ESP32 30-pin right",
            "Connector_PinSocket_2.54mm:PinSocket_1x15_P2.54mm_Vertical", "Dev board socket, right row"),
    "J3":  ("Connector_Generic:Conn_01x03", "Relay module",
            "Connector_PinHeader_2.54mm:PinHeader_1x03_P2.54mm_Vertical",
            "CW-025 flying lead: 1 DC+, 2 DC-, 3 IN"),
    "J4":  ("Connector_Generic:Conn_01x02", "Switch closed",
            "Connector_PinHeader_2.54mm:PinHeader_1x02_P2.54mm_Vertical",
            "Closed limit: 1 signal, 2 GND - switch return and shield drain share it"),
    "J5":  ("Connector_Generic:Conn_01x02", "Switch open",
            "Connector_PinHeader_2.54mm:PinHeader_1x02_P2.54mm_Vertical",
            "Open limit: 1 signal, 2 GND - switch return and shield drain share it"),
    "SW1": ("Switch:SW_Push", "Control", "Button_Switch_THT:SW_PUSH_6mm", "HomeSpan pairing / reset"),
    "R2":  ("Device:R", "10k", "Resistor_THT:R_Axial_DIN0207_L6.3mm_D2.5mm_P10.16mm_Horizontal", "Relay IN pull-down - SAFETY"),
    "R3":  ("Device:R", "100R", "Resistor_THT:R_Axial_DIN0207_L6.3mm_D2.5mm_P10.16mm_Horizontal", "Closed switch series, and C3 discharge limit"),
    "R4":  ("Device:R", "100R", "Resistor_THT:R_Axial_DIN0207_L6.3mm_D2.5mm_P10.16mm_Horizontal", "Open switch series, and C4 discharge limit"),
    "R5":  ("Device:R", "1k", "Resistor_THT:R_Axial_DIN0207_L6.3mm_D2.5mm_P10.16mm_Horizontal", "Closed switch wetting pull-up"),
    "R6":  ("Device:R", "1k", "Resistor_THT:R_Axial_DIN0207_L6.3mm_D2.5mm_P10.16mm_Horizontal", "Open switch wetting pull-up"),
    "C1":  ("Device:C_Polarized", "100uF", "Capacitor_THT:CP_Radial_D6.3mm_P2.50mm", "3V3 bulk - CHECK POLARITY IN LAYOUT"),
    "C2":  ("Device:C", "10uF", "Capacitor_THT:C_Disc_D7.0mm_W2.5mm_P5.00mm", "3V3 ceramic"),
    "C3":  ("Device:C", "100nF", "Capacitor_THT:C_Disc_D5.0mm_W2.5mm_P5.00mm", "Closed switch filter"),
    "C4":  ("Device:C", "100nF", "Capacitor_THT:C_Disc_D5.0mm_W2.5mm_P5.00mm", "Open switch filter"),
}

# The sensor cable is 2-core shielded. The drain lands on the same GND pin as
# the switch return rather than getting a pin of its own, which is a real
# simplification rather than a free one: shield current and return current now
# share a conductor. It does not matter here. The shield is keeping opener
# motor noise off a switch contact carrying 3 mA, not off a low-level analogue
# signal, and C3/C4 are already across the inputs. Ground the drain at this end
# only, as before - both ends makes a loop.
#
# Each sense channel is 3V3 -> R5 1k -> pin -> R3 100R -> switch -> GND, with
# C3 across the pin to ground. The 1k puts about 3 mA through the contacts,
# enough to break the sulphide film on a silver microswitch; the 100R both
# protects the pin and limits C3's discharge into the closing contacts to
# roughly 33 mA, which is what stops the switch pitting itself shut.
NETS = {
    "+5V":          [("J1", "15"), ("J3", "1")],
    "+3V3":         [("J2", "15"), ("C1", "1"), ("C2", "1"), ("R5", "1"), ("R6", "1")],
    "GND":          [("J1", "14"), ("J2", "14"), ("J3", "2"), ("R2", "2"),
                     ("C1", "2"), ("C2", "2"), ("C3", "2"), ("C4", "2"),
                     ("SW1", "2"), ("J4", "2"), ("J5", "2")],
    "RELAY_IN":     [("J1", "9"),  ("R2", "1"), ("J3", "3")],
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
_used = {(ref, pin) for nodes in NETS.values() for ref, pin in nodes}
NO_CONNECT = {(j, str(p)) for j in ("J1", "J2") for p in range(1, 16)
              if (j, str(p)) not in _used}

# 30-pin DOIT ESP32 DevKit V1 - read off the actual board, not assumed.
# Verified against the board on 2026-11-04. Both headers numbered from the end
# AWAY from the USB-C connector.
#   J1 (left):  EN VP VN D34 D35 D32 D33 D25 D26 D27 D14 D12 D13 GND VIN
#   J2 (right): D23 D22 TX0 RX0 D21 D19 D18 D5 TX2 RX2 D4 D2 D15 GND 3V3
#
# Still unmeasured: the spacing BETWEEN the two rows. Nothing here depends on
# it, but the footprint does, and 0.9 in and 1.0 in both exist on 30-pin
# boards. Measure before laying out.
# Centre-to-centre distance between the two pin rows. THIS IS AN ASSUMPTION:
# 1.0 in is the common figure for a 30-pin DOIT V1, but 0.9 in boards exist and
# a breadboard does not tell them apart because both fit. Measure the module
# and correct this one number before ordering - gen_pcb.py places J1 and J2
# from it, and nothing else in the board depends on it.
DEVKIT_ROW_SPACING_MM = 25.4

DEVKIT_PINOUT = {
    ("J1", "6"): "GPIO32", ("J1", "7"): "GPIO33", ("J1", "9"): "GPIO26",
    ("J1", "14"): "GND", ("J1", "15"): "VIN/5V",
    ("J2", "1"): "GPIO23", ("J2", "14"): "GND", ("J2", "15"): "3V3",
}

# What each symbol's pins must be, re-checked against the installed libraries.
# Empty by attrition - see the module note at the top of this file.
EXPECTED_PIN_NAMES = {}
