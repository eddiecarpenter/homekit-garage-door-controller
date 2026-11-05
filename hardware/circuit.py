"""The garage door controller circuit, as data.

Pin numbers below were read out of KiCad's own symbol libraries, not assumed.
The three that bite:

    Transistor_BJT:2N3904   extends Q_NPN_EBC  ->  1=E  2=B  3=C   (not BCE)
    Diode:1N4148            extends 1N4001     ->  1=K  2=A        (cathode first)
    Relay:SANYOU_SRD_Form_C                    ->  1=COM 2,5=coil 3=NO 4=NC

`verify_pins()` re-reads the libraries and fails if any of that drifts.
"""

# ref: (lib:symbol, value, footprint, description)
COMPONENTS = {
    "J1":  ("Connector:Conn_01x15_Socket", "ESP32 30-pin left",
            "Connector_PinSocket_2.54mm:PinSocket_1x15_P2.54mm_Vertical", "Dev board socket, left row"),
    "J2":  ("Connector:Conn_01x15_Socket", "ESP32 30-pin right",
            "Connector_PinSocket_2.54mm:PinSocket_1x15_P2.54mm_Vertical", "Dev board socket, right row"),
    "Q1":  ("Transistor_BJT:2N3904", "2N3904",
            "Package_TO_SOT_THT:TO-92_Inline", "Relay driver"),
    "D1":  ("Diode:1N4148", "1N4148",
            "Diode_THT:D_DO-35_SOD27_P7.62mm_Horizontal", "Coil flyback"),
    "K1":  ("Relay:SANYOU_SRD_Form_C", "SRD-05VDC-SL-C",
            "Relay_THT:Relay_SPDT_SANYOU_SRD_Series_Form_C", "Opener trigger relay"),
    "R1":  ("Device:R", "1k", "Resistor_THT:R_Axial_DIN0207_L6.3mm_D2.5mm_P10.16mm_Horizontal", "Q1 base drive"),
    "R2":  ("Device:R", "10k", "Resistor_THT:R_Axial_DIN0207_L6.3mm_D2.5mm_P10.16mm_Horizontal", "Q1 base pull-down - SAFETY"),
    "R3":  ("Device:R", "100R", "Resistor_THT:R_Axial_DIN0207_L6.3mm_D2.5mm_P10.16mm_Horizontal", "Closed switch series"),
    "R4":  ("Device:R", "100R", "Resistor_THT:R_Axial_DIN0207_L6.3mm_D2.5mm_P10.16mm_Horizontal", "Open switch series"),
    "R5":  ("Device:R", "1k", "Resistor_THT:R_Axial_DIN0207_L6.3mm_D2.5mm_P10.16mm_Horizontal", "Closed switch wetting pull-up"),
    "R6":  ("Device:R", "1k", "Resistor_THT:R_Axial_DIN0207_L6.3mm_D2.5mm_P10.16mm_Horizontal", "Open switch wetting pull-up"),
    "C1":  ("Device:C_Polarized", "100uF", "Capacitor_THT:CP_Radial_D6.3mm_P2.50mm", "3V3 bulk"),
    "C2":  ("Device:C", "10uF", "Capacitor_THT:C_Disc_D7.0mm_W2.5mm_P5.00mm", "3V3 ceramic"),
    "C3":  ("Device:C", "100nF", "Capacitor_THT:C_Disc_D5.0mm_W2.5mm_P5.00mm", "Closed reed filter"),
    "C4":  ("Device:C", "100nF", "Capacitor_THT:C_Disc_D5.0mm_W2.5mm_P5.00mm", "Open reed filter"),
    "C5":  ("Device:C", "100nF", "Capacitor_THT:C_Disc_D5.0mm_W2.5mm_P5.00mm", "Button debounce"),
    "SW1": ("Switch:SW_Push", "Control", "Button_Switch_THT:SW_PUSH_6mm", "HomeSpan pairing / reset"),
    "J3":  ("Connector_Generic:Conn_01x02", "Opener",
            "TerminalBlock_Phoenix:TerminalBlock_Phoenix_MKDS-1,5-2_1x02_P5.00mm_Horizontal", "DoorWorks COM / WALL SWITCH"),
    "J4":  ("Connector_Generic:Conn_01x03", "Switch closed",
            "TerminalBlock_Phoenix:TerminalBlock_Phoenix_MKDS-1,5-3_1x03_P5.00mm_Horizontal", "COM, NO, shield"),
    "J5":  ("Connector_Generic:Conn_01x03", "Switch open",
            "TerminalBlock_Phoenix:TerminalBlock_Phoenix_MKDS-1,5-3_1x03_P5.00mm_Horizontal", "COM, NO, shield"),
    "J6":  ("Connector_Generic:Conn_01x02", "5V in",
            "TerminalBlock_Phoenix:TerminalBlock_Phoenix_MKDS-1,5-2_1x02_P5.00mm_Horizontal", "Optional hardwired 5 V"),
}

NETS = {
    "+5V":          [("J1", "15"), ("J6", "1"), ("K1", "5"), ("D1", "1")],
    "+3V3":         [("J2", "15"), ("C1", "1"), ("C2", "1"), ("R5", "1"), ("R6", "1")],
    "GND":          [("J1", "14"), ("J2", "14"), ("J6", "2"), ("Q1", "1"), ("R2", "2"),
                     ("C1", "2"), ("C2", "2"), ("C3", "2"), ("C4", "2"), ("C5", "2"),
                     ("SW1", "2"), ("J4", "2"), ("J4", "3"), ("J5", "2"), ("J5", "3")],
    "RELAY_DRV":    [("J1", "9"),  ("R1", "1")],
    "Q1_BASE":      [("R1", "2"),  ("R2", "1"), ("Q1", "2")],
    "COIL_LOW":     [("Q1", "3"),  ("K1", "2"), ("D1", "2")],
    "DOOR_COM":     [("K1", "1"),  ("J3", "1")],
    "DOOR_SW":      [("K1", "3"),  ("J3", "2")],
    "SENSE_CLOSED": [("J1", "6"),  ("R3", "1"), ("C3", "1"), ("R5", "2")],
    "SW_CLOSED":    [("R3", "2"),  ("J4", "1")],
    "SENSE_OPEN":   [("J1", "7"),  ("R4", "1"), ("C4", "1"), ("R6", "2")],
    "SW_OPEN":      [("R4", "2"),  ("J5", "1")],
    "BTN":          [("J2", "1"),  ("SW1", "1"), ("C5", "1")],
}

# Pins deliberately left unconnected.
NO_CONNECT = {("K1", "4")}  # relay NC contact, unused

# 30-pin DOIT ESP32 DevKit V1 - read off the actual board, not assumed.
# Verified against the board on 2026-11-04. Both headers numbered from the end
# AWAY from the USB-C connector.
#   J1 (left):  EN VP VN D34 D35 D32 D33 D25 D26 D27 D14 D12 D13 GND VIN
#   J2 (right): D23 D22 TX0 RX0 D21 D19 D18 D5 TX2 RX2 D4 D2 D15 GND 3V3
DEVKIT_PINOUT = {
    ("J1", "6"): "GPIO32", ("J1", "7"): "GPIO33", ("J1", "9"): "GPIO26",
    ("J1", "14"): "GND", ("J1", "15"): "VIN/5V",
    ("J2", "1"): "GPIO23", ("J2", "14"): "GND", ("J2", "15"): "3V3",
}

# What each symbol's pins must be, re-checked against the installed libraries.
EXPECTED_PIN_NAMES = {
    "Transistor_BJT:2N3904": {"1": "E", "2": "B", "3": "C"},
    "Diode:1N4148": {"1": "K", "2": "A"},
}
