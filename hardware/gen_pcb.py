"""Generate the PCB from the same circuit data as the schematic, then verify it.

    /Applications/KiCad/KiCad.app/Contents/Frameworks/Python.framework/\
Versions/3.9/bin/python3 hardware/gen_pcb.py

This needs KiCad's own bundled Python, because it imports `pcbnew`. The system
python3 that runs gen_kicad.py cannot see that module.

What this does and does not do:

  Does      every footprint placed, every pad assigned its net, board outline,
            mounting holes, silkscreen labels, a ground plane on B.Cu, a
            keepout over the antenna, and every net routed.
  Does not  autoroute. The tracks below are hand-chosen waypoints. DRC is the
            oracle: zero violations and zero unconnected items, checked on the
            reloaded file, is the whole claim this script makes.

The placement changed when routing was attempted, and the reason is worth
keeping because it is not obvious from looking at either version. The first
arrangement put all five resistors in one column at x=154, ordered R5 R3 R6 R4
R2 - tidy to look at, and unroutable on two layers. R5 and R6 are the two 1k
pull-ups and both need +3V3; R3 and R4 are the series resistors and both need a
sense net from J1. Interleaving them means the +3V3 link between R5 and R6 has
to cross the sense rows, and a vertical +3V3 spine then walls J1 off from
everything east of it. Every J1 signal collided with it.

So the two sense channels are now two horizontal rows, y=100 and y=114, each
laid out in signal order west to east: +3V3, the 1k, the node, the 100R, the
terminal block. +3V3 feeds both rows with one short vertical at x=152 that
crosses nothing, and each sense line comes in from J1 above or below it. One
crossing survives - SENSE_OPEN has to get past that vertical - and it is the
only via pair on the board.

Two things are load-bearing and easy to get wrong, so both are checked:

1. Footprint paths. KiCad links a board to its schematic by symbol UUID. Set
   them wrong and `Update PCB from Schematic` treats all seventeen parts as new
   and duplicates them. The UUIDs are derived the same way gen_kicad.py derives
   them, from the same namespace.

2. Duplicate pad numbers. `SW_PUSH_6mm` has pads numbered 1, 1, 2, 2 - a 6 mm
   tact switch has four legs in two internally connected pairs. FindPadByNumber
   returns one pad, so using it would leave half the switch unconnected, with
   nothing to show for it until the button did not work. Every pad carrying a
   number is assigned, and the verify pass reloads the saved file and confirms
   it.
"""

import json
import collections
import math
import re
import shutil
import subprocess
import sys
import uuid
from pathlib import Path

import pcbnew

sys.path.insert(0, str(Path(__file__).parent))
from circuit import COMPONENTS, NETS, DEVKIT_PINOUT, DEVKIT_ROW_SPACING_MM

HERE = Path(__file__).parent
PROJECT = "garage-controller"
FP_ROOT = Path("/Applications/KiCad/KiCad.app/Contents/SharedSupport/footprints")
KICAD_CLI = Path("/Applications/KiCad/KiCad.app/Contents/MacOS/kicad-cli")

# Must match gen_kicad.py exactly, or the board will not link to the schematic.
NS = uuid.UUID("6f1b3c22-7a4e-4f1d-9c3a-2b8d5e0a7f10")
SHEET_UUID = str(uuid.uuid5(NS, "sheet"))

# Board rectangle. Sized to the content rather than chosen: the copper spans
# 73 x 61 mm and the silk a little more, so this is that plus margins and the
# mounting holes. It does not save money - JLCPCB's price is flat to 100 x 100
# - it buys enclosure choice.
#
# Both dimensions are floored by the same thing, which is worth knowing before
# trying to go smaller: the dev board is 25.4 mm between pin rows and 35.6 mm
# of pin length, and the two limit-switch headers have to sit outboard of the
# resistor chains that feed them. Width is the module plus those chains; height
# is the module plus the relay and power cluster below it.
X0, Y0, W, H = 106.0, 80.0, 88.0, 50.0

# J1 pad 1 is the antenna end of the module, so the module runs down the board
# from here and its antenna overhangs the top edge.
MOD_X, MOD_Y = 118.0, 90.0
J2_X = MOD_X + DEVKIT_ROW_SPACING_MM

# ref: (x, y, rotation). Co-ordinates are the footprint origin, which for all
# of these is pad 1. Laid out so that each net is a short run: see the note at
# the top of this file for what the previous arrangement got wrong.
PLACEMENT = {
    # The module. J1 pad 1 is the antenna end, so the module runs down the
    # board from here and the antenna overhangs the top edge.
    "J1":  (MOD_X, MOD_Y, 0),
    "J2":  (J2_X,  MOD_Y, 0),

    # Control button, clear of the antenna keepout on the right.
    "SW1": (154.0,  84.0, 0),

    # Closed-limit channel, west to east in signal order:
    #   +3V3 -> R5 1k -> node -> R3 100R -> J4.
    # C3 hangs off the node, and sits ABOVE the channel rather than below it:
    # the sense line from J1 already runs along y=94.5 to get there, so the cap
    # lands on the run it is filtering instead of needing a stub of its own.
    "C3":  (164.0,  94.5, 0),
    "R5":  (152.0, 100.0, 0),
    "R3":  (166.0, 100.0, 0),

    # Open-limit channel, identical 14 mm lower, C4 above it the same way.
    # Keeping both caps above their channels clears the whole y=118..127 band,
    # which is what lets the power and relay cluster move up and the board get
    # 6 mm shorter.
    "C4":  (164.0, 108.5, 0),
    "R6":  (152.0, 114.0, 0),
    "R4":  (166.0, 114.0, 0),

    # Every field connector in one column on the right edge, on a 14 mm
    # rhythm, so all wiring leaves the board the short way and nothing has to
    # cross it. Three identical 3-pin headers, each 5.08 mm of height.
    # Rotated so GND sits above the signal pin, which makes pin 1 the bottom
    # pin on all three connectors - J3 is upside down for routing reasons, and
    # these two now match it rather than contradicting it. Pin 1 does not move,
    # so neither route changes.
    "J4":  (182.0, 100.0, 90),
    "J5":  (182.0, 114.0, 90),

    # Rotated, not rewired. J3's pin order is the CW-025's own flying lead
    # (1 DC+, 2 DC-, 3 IN) and is not ours to choose - swapping the nets would
    # make a straight-through cable put a GPIO onto the module's supply rail.
    # Turning the header 180 deg puts pad 1 at the bottom, nearest the +5V run
    # along the board edge, and pad 3 at the top where RELAY_IN already
    # arrives. Same connector, same cable, both routes now straight in.
    "J3":  (182.0, 126.0, 90),

    # The base pull-down. The 10k is the boot-time safety, so it stays on the
    # Q1_BASE run rather than being pushed somewhere convenient.
    #
    # Rotated 180, which is the whole reason this entry has a comment: pad 1 is
    # the base end and it has to be the EASTERN pad, beside R1 and Q1. With
    # pad 1 on the west, Q1_BASE runs along y=125 and goes straight through
    # pad 2 - which is GND. That is a short that routes cleanly, fills the
    # zone without complaint, and looks exactly like a working board.
    "R2":  (167.0, 125.0, 180),

    # Trigger drive, in the space J3's third pin and the +5V run gave back.
    # R1 is the P2.54mm VERTICAL footprint, not the 10.16 mm horizontal the
    # other five resistors use. Standing it on end is what makes it fit here
    # at all, and a hand-populated board does not care.
    "R1":  (169.5, 121.3, 0),

    # Q1 below R1. TO-92_Inline puts the three leads on 1.27 mm centres, so
    # the transistor drops in unbent. Pad 1 E, 2 B, 3 C - guarded by
    # EXPECTED_PIN_NAMES in circuit.py, because the symbol could be reordered
    # by a library update and the netlist would put the collector on GND.
    "Q1":  (170.0, 127.0, 0),

    # 3V3 decoupling, as close to J2 pin 15 as the terminal row allows.
    "C1":  (153.0, 119.0, 0),
}

HIDE_REF = {"J3", "J4", "J5"}   # see the LABELS note

# Where to park a hidden reference field. Hiding one stops it being plotted but
# NOT drawn: KiCad shows hidden text in grey in the PCB editor, so a hidden
# reference left on its auto-placed spot still sits on top of whatever took
# that spot. These go inside their own connector, where they are out of the
# way and still say which part they belong to.
# C1 is round and its auto-placed reference lands on R6. Parked west of it.
# J3's own slot moved: with two pins instead of three, 123.46 is now pad 2
# rather than the middle of the connector.
REF_POS = {"J3": (182.0, 124.73), "J4": (182.0, 98.73), "J5": (182.0, 112.73),
           "C1": (148.0, 119.0), "R1": (174.0, 118.0), "Q1": (166.0, 128.5)}

# 4 mm in from each corner. The top-left one lands on the edge of the antenna
# rule area, so put nylon hardware through that one - see README.
MOUNTING_HOLES = [(110.0, 84.0), (190.0, 84.0), (110.0, 126.0), (190.0, 126.0)]

# Ground pour and tracks stay out of this rectangle: the WROOM's printed
# antenna sits here and copper under it detunes the radio. A garage is a
# marginal Wi-Fi location already.
KEEPOUT = (MOD_X - 6.0, Y0 + 0.5, J2_X + 6.0, MOD_Y + 14.0)

SILK = {"GPIO32": "D32", "GPIO33": "D33", "GPIO26": "D26", "GPIO23": "D23",
        "VIN/5V": "VIN", "GND": "GND", "3V3": "3V3"}

# The three screw terminals carry their designator inside the functional label
# instead of as a separate reference field. KiCad auto-places a reference just
# above each block, which is exactly where the label that tells you what to
# wire into it has to go - and of the two, "J4 CLOSED" on the board beats "J4"
# on the board and "closed limit" only in the README.
# Per-pin names in the 6 mm margin right of the connector column, each one
# level with the pad it names. The connector label above each says what the
# cable is; these say which wire goes where, which is the thing you cannot
# work out from the board while holding one.
#
# J4 and J5 are a dry contact and so electrically symmetric - swapping the two
# cores does nothing. The labels are there for the shield drain, which has to
# land on GND specifically, and because a reader cannot tell a symmetric
# connector from a polarised one by looking.
#
# J3 is not symmetric and matters more than the other two. WALL+ carries Q1's
# collector; WALL- is this board's GND. Swap them and the opener's pull-up
# lands on our ground rail with Q1 across nothing. Neither of these is COM or
# +24VDC - those are the opener's accessory terminals and no wire from this
# board goes near them.
# Only the pads with nothing routed into them. A 5 mm screw terminal is
# 8.9 mm deep, so these labels had to come inside the block column, and the
# signal pads have a track arriving at exactly the height their label wanted.
# Naming the GND pads is the part that carries information anyway - the drain
# has to land on GND specifically, and the signal pad is then the other one.
PIN_LABELS = [
    (90.0, "DRN"), (95.0, "GND"),          # J4, closed limit - 3-way
    (109.0, "GND"),                        # J5, open limit
    (121.0, "W-"), (126.0, "W+"),          # J3, opener trigger
]

# Each block's name goes in the gap above it. J3 gets none: J5's courtyard
# ends 0.42 mm above J3's, and west of it is the trigger cluster, so there is
# nowhere a 9-character label fits without landing on another part's silk.
#
# It loses less than it looks. "J3 OPENER" would say which cable; W+ and W- in
# PIN_LABELS say which wire goes in which screw, which is the thing you cannot
# work out from the board. The other two blocks are a symmetric dry contact
# and genuinely need the cable named instead.
LABELS = [(182.0,  85.0, "J4 CLOSED", 1.0), (182.0, 104.6, "J5 OPEN", 1.0),
          # 0.8 mm is the board's minimum silk text height, not a free choice.
          (131.0,  84.0, "ANTENNA - NO POUR", 0.8),
          (130.0, 127.6, "GARAGE DOOR", 0.8)]

SIGNAL_W, POWER_W = 0.3, 0.5
VIA_DIA, VIA_DRILL = 0.8, 0.4

# (net, width, layer, waypoints). Tracks join where they touch, so a net can be
# several polylines and a branch is just a polyline starting on an existing one.
# "B" is the ground-plane layer; the zone filler opens up around anything there.
ROUTES = [
    # +3V3. J2 pin 15 cannot leave eastward at its own level - its "3V3" and
    # "GND" pin labels sit in that corridor - so it drops below them first,
    # runs east under the labels and climbs to the decoupling pair.
    ("+3V3", POWER_W, "F", [(143.4, 125.56), (143.4, 127.3), (153.0, 127.3),
                            (153.0, 119.0)]),
    ("+3V3", POWER_W, "F", [(153.0, 119.0), (152.0, 118.0), (152.0, 100.0)]),

    # SENSE_CLOSED. Threads J2 between pins 5 and 6, climbs above the channel
    # and runs into C3, which sits on the line it filters.
    ("SENSE_CLOSED", SIGNAL_W, "F", [(118.0, 102.7), (139.0, 102.7),
                                     (141.0, 101.43), (146.0, 101.43),
                                     (148.0, 94.5), (164.0, 94.5)]),
    ("SENSE_CLOSED", SIGNAL_W, "F", [(164.0, 94.5), (164.0, 100.0)]),
    ("SENSE_CLOSED", SIGNAL_W, "F", [(162.16, 100.0), (166.0, 100.0)]),

    # SENSE_OPEN. Threads J2 between pins 7 and 8, then ducks under the +3V3
    # spine on B.Cu to reach C4 and the node.
    ("SENSE_OPEN", SIGNAL_W, "F", [(118.0, 105.24), (139.0, 105.24),
                                   (141.0, 106.51), (149.0, 106.51),
                                   (149.0, 107.0)]),
    ("SENSE_OPEN", SIGNAL_W, "B", [(149.0, 107.0), (157.0, 107.0)]),
    ("SENSE_OPEN", SIGNAL_W, "F", [(157.0, 107.0), (157.0, 108.5),
                                   (164.0, 108.5)]),
    ("SENSE_OPEN", SIGNAL_W, "F", [(164.0, 108.5), (164.0, 114.0)]),
    ("SENSE_OPEN", SIGNAL_W, "F", [(162.16, 114.0), (166.0, 114.0)]),

    # R3/R4 stand on end now, so their far pad is 9.5 mm further west and
    # these two runs are that much longer. They pass under the terminal
    # blocks, which carry no copper there.
    ("SW_CLOSED", SIGNAL_W, "F", [(168.54, 100.0), (182.0, 100.0)]),
    ("SW_OPEN",   SIGNAL_W, "F", [(168.54, 114.0), (182.0, 114.0)]),

    # TRIGGER. Threads J2 between pins 9 and 10, down the channel, then east
    # to R1. It has to cross the +3V3 feed into C1, so it takes the second via
    # pair on the board and passes underneath it. Shorter than the RELAY_IN
    # run it replaces: it now stops at a resistor instead of carrying on to a
    # connector, because the part that drives the opener is on the board.
    ("TRIGGER", SIGNAL_W, "F", [(118.0, 110.32), (139.0, 110.32),
                                (141.0, 111.59), (145.3, 111.59),
                                (145.3, 121.3), (150.0, 121.3)]),
    ("TRIGGER", SIGNAL_W, "B", [(150.0, 121.3), (157.0, 121.3)]),
    ("TRIGGER", SIGNAL_W, "F", [(157.0, 121.3), (169.5, 121.3)]),

    # Q1_BASE. R1's east pad down to the base, with R2 branching west off it.
    # The branch sits at y=125 so it lands on R2 pad 1 and stops there - see
    # the R2 placement note for what pad 1 being on the wrong side would do.
    ("Q1_BASE", SIGNAL_W, "F", [(172.04, 121.3), (172.04, 125.0),
                                (171.27, 126.0), (171.27, 127.0)]),
    ("Q1_BASE", SIGNAL_W, "F", [(172.04, 125.0), (167.0, 125.0)]),

    # WALL_SW. Collector to the connector, the only net on this board that
    # leaves it and touches the opener's circuit. Q1's emitter needs no track:
    # a THT pad sits on every copper layer, so the B.Cu ground pour takes it.
    ("WALL_SW", SIGNAL_W, "F", [(172.54, 127.0), (178.0, 127.0),
                                (178.0, 126.0), (182.0, 126.0)]),

    # Button. J2 pin 1 is the top pin, so BTN steps up past it and across.
    ("BTN", SIGNAL_W, "F", [(143.4, 90.0), (143.4, 86.0), (145.0, 84.0),
                            (154.0, 84.0), (160.5, 84.0)]),
]

VIAS = [("SENSE_OPEN", 149.0, 107.0), ("SENSE_OPEN", 157.0, 107.0),
        ("TRIGGER", 150.0, 121.3), ("TRIGGER", 157.0, 121.3)]



def mm(v):
    return pcbnew.FromMM(v)


def at(x, y):
    return pcbnew.VECTOR2I(mm(x), mm(y))


def load_footprint(fp_id):
    lib, name = fp_id.split(":")
    fp = pcbnew.FootprintLoad(str(FP_ROOT / f"{lib}.pretty"), name)
    if fp is None:
        raise SystemExit(f"footprint not found: {fp_id}")
    return fp


def add_text(board, x, y, text, size=1.0):
    t = pcbnew.PCB_TEXT(board)
    t.SetText(text)
    t.SetLayer(pcbnew.F_SilkS)
    t.SetPosition(at(x, y))
    t.SetTextSize(pcbnew.VECTOR2I(mm(size), mm(size)))
    t.SetTextThickness(mm(0.15))
    board.Add(t)


def add_outline(board):
    x1, y1 = X0 + W, Y0 + H
    for a, b in [((X0, Y0), (x1, Y0)), ((x1, Y0), (x1, y1)),
                 ((x1, y1), (X0, y1)), ((X0, y1), (X0, Y0))]:
        s = pcbnew.PCB_SHAPE(board)
        s.SetShape(pcbnew.SHAPE_T_SEGMENT)
        s.SetStart(at(*a))
        s.SetEnd(at(*b))
        s.SetLayer(pcbnew.Edge_Cuts)
        s.SetWidth(mm(0.1))
        board.Add(s)


def add_zone(board, layer, points, net=None, rule_area=False):
    z = pcbnew.ZONE(board)
    z.SetLayer(layer)          # GetLayerName() lies for zones; the saved file is right
    if net is not None:
        z.SetNet(net)
    poly = z.Outline()
    poly.NewOutline()
    for x, y in points:
        poly.Append(mm(x), mm(y))
    if rule_area:
        z.SetIsRuleArea(True)
        z.SetDoNotAllowZoneFills(True)
        # Everything else must be allowed. J1 and J2 pads 1-6 sit inside this
        # rectangle by necessity, and BTN has to route out of J2 pin 1 - the
        # harm is a ground pour under the antenna, not a pad or a thin track.
        z.SetDoNotAllowPads(False)
        z.SetDoNotAllowTracks(False)
        z.SetDoNotAllowVias(False)
        if hasattr(z, "SetDoNotAllowFootprints"):
            z.SetDoNotAllowFootprints(False)
    z.SetIsFilled(False)       # pour it after routing, not before
    board.Add(z)
    return z


LAYERS = {"F": pcbnew.F_Cu, "B": pcbnew.B_Cu}


def add_track(board, net, width, layer, a, b):
    t = pcbnew.PCB_TRACK(board)
    t.SetStart(at(*a))
    t.SetEnd(at(*b))
    t.SetWidth(mm(width))
    t.SetLayer(LAYERS[layer])
    t.SetNet(net)
    board.Add(t)


def add_via(board, net, x, y):
    v = pcbnew.PCB_VIA(board)
    v.SetPosition(at(x, y))
    v.SetWidth(mm(VIA_DIA))
    v.SetDrill(mm(VIA_DRILL))
    v.SetViaType(pcbnew.VIATYPE_THROUGH)
    v.SetLayerPair(pcbnew.F_Cu, pcbnew.B_Cu)
    v.SetNet(net)
    board.Add(v)


def route(board, nets):
    """Lay every polyline in ROUTES down as segments, then the vias."""
    segments = 0
    for name, width, layer, pts in ROUTES:
        for a, b in zip(pts, pts[1:]):
            add_track(board, nets[name], width, layer, a, b)
            segments += 1
    for name, x, y in VIAS:
        add_via(board, nets[name], x, y)
    return segments


def build():
    board = pcbnew.CreateEmptyBoard()
    nets = {}
    for name in NETS:
        n = pcbnew.NETINFO_ITEM(board, name)
        board.Add(n)
        nets[name] = n

    want = {}
    for net, nodes in NETS.items():
        for ref, pin in nodes:
            want[(ref, pin)] = net

    for ref, (_lib_id, value, fp_id, _desc) in COMPONENTS.items():
        if ref not in PLACEMENT:
            raise SystemExit(f"{ref} has no placement")
        x, y, rot = PLACEMENT[ref]
        fp = load_footprint(fp_id)
        fp.SetReference(ref)
        fp.SetValue(value)
        fp.SetPosition(at(x, y))
        if rot:
            fp.SetOrientationDegrees(rot)
        if ref in HIDE_REF:
            fp.Reference().SetVisible(False)
        if ref in REF_POS:
            fp.Reference().SetPosition(at(*REF_POS[ref]))
        # Links this footprint to its schematic symbol. Without it, Update PCB
        # from Schematic duplicates every part.
        fp.SetPath(pcbnew.KIID_PATH(
            f"/{SHEET_UUID}/{uuid.uuid5(NS, f'sym/{ref}')}"))
        board.Add(fp)

        for pad in fp.Pads():                   # every pad, not FindPadByNumber
            num = pad.GetNumber()
            if num and (ref, num) in want:
                pad.SetNet(nets[want[(ref, num)]])

    for i, (x, y) in enumerate(MOUNTING_HOLES, 1):
        fp = load_footprint("MountingHole:MountingHole_3.2mm_M3")
        fp.SetReference(f"H{i}")
        fp.SetPosition(at(x, y))
        fp.Reference().SetVisible(False)
        fp.Value().SetVisible(False)
        # Park the hidden fields on the hole itself. Left auto-placed they sit
        # above it, where they collide with the pin labels - invisible on the
        # board, but drawn in grey in the editor.
        fp.Reference().SetPosition(at(x, y + 2.5))
        fp.Value().SetPosition(at(x, y + 2.5))
        board.Add(fp)

    add_outline(board)

    # Pin names on silkscreen, read from the verified pinout so they cannot
    # drift. Readable with the module unplugged, which is when you need them.
    for (ref, pin), signal in DEVKIT_PINOUT.items():
        if signal not in SILK:
            continue
        py = MOD_Y + (int(pin) - 1) * 2.54
        px = MOD_X - 4.5 if ref == "J1" else J2_X + 4.5
        # 1.0 mm, not the 0.8 mm board minimum. These are the labels you read
        # with the module unplugged and a meter in your other hand, which is
        # the worst possible time for text at the edge of legibility.
        add_text(board, px, py, SILK[signal], 1.0)

    for x, y, text, size in LABELS:
        add_text(board, x, y, text, size)

    for y, text in PIN_LABELS:
        add_text(board, 176.0, y, text, 0.8)

    kx0, ky0, kx1, ky1 = KEEPOUT
    inset = 0.5
    bx0, by0 = X0 + inset, Y0 + inset
    bx1, by1 = X0 + W - inset, Y0 + H - inset
    # Board, minus a notch at the top where the antenna sits.
    add_zone(board, pcbnew.B_Cu,
             [(bx0, by0), (kx0, by0), (kx0, ky1), (kx1, ky1), (kx1, by0),
              (bx1, by0), (bx1, by1), (bx0, by1)],
             net=nets["GND"])
    for layer in (pcbnew.F_Cu, pcbnew.B_Cu):
        add_zone(board, layer,
                 [(kx0, ky0), (kx1, ky0), (kx1, ky1), (kx0, ky1)],
                 rule_area=True)

    segments = route(board, nets)

    # Fill last, so the pour flows around the tracks and vias that are now
    # there. An unfilled zone leaves every GND pad unconnected, which is how
    # this looked before routing: the zone existed but carried no copper.
    pcbnew.ZONE_FILLER(board).Fill(board.Zones())

    out = HERE / f"{PROJECT}.kicad_pcb"
    pcbnew.SaveBoard(str(out), board)
    canonicalise(out)
    return out, want, segments


UUID_RE = re.compile(r'\(uuid "([0-9a-fA-F-]{36})"\)')


def canonicalise(path):
    """Make the saved board byte-reproducible.

    pcbnew gives every item it creates a random KIID and writes items sorted
    by it, so two runs of this script produced the same board with ~2900 lines
    of diff: identical content, shuffled order, fresh uuids. The board is
    generated, so that churn buries every real change in the history.

    m_Uuid is read-only from Python in KiCad 10, so the fix is applied to the
    saved text rather than to the board: give every uuid a value derived from
    the item that carries it, then put the items in a fixed order. pcbnew
    writes footprints sorted by uuid but tracks in container order, so
    deterministic uuids alone are not enough - the sort has to be ours.

    The file format is declarative, so item order carries no meaning. Only
    the item blocks are sorted; the preamble keeps its order.
    """
    text = path.read_text()
    text = stable_uuids(text)
    text = sort_items(text)
    path.write_text(text)


ITEM_TAGS = ("footprint", "segment", "via", "arc", "zone",
             "gr_line", "gr_rect", "gr_circle", "gr_arc", "gr_poly",
             "gr_text", "gr_curve")


def sort_items(text):
    """Sort each kind of top-level item by its text, in place.

    Sorting within a tag rather than across all of them keeps footprints
    where footprints were, so the file still reads the way KiCad wrote it.
    """
    parent, span, _ = _blocks(text)
    root = 0
    slots = collections.defaultdict(list)
    for idx, par in parent.items():
        if par != root:
            continue
        start, end = span[idx]
        tag = text[start + 1:].split(None, 1)[0].rstrip(")")
        if tag in ITEM_TAGS:
            slots[tag].append((start, end))

    moves = {}
    for tag, spans in slots.items():
        spans.sort()
        bodies = sorted(text[a:b] for a, b in spans)
        for (a, b), body in zip(spans, bodies):
            moves[a] = (b, body)

    pieces, pos = [], 0
    for a in sorted(moves):
        b, body = moves[a]
        pieces.append(text[pos:a])
        pieces.append(body)
        pos = b
    pieces.append(text[pos:])
    return "".join(pieces)


def stable_uuids(text):
    """Replace every uuid with one derived from the block that carries it.

    The key is the whole top-level item - footprint, track, zone - with its
    uuids blanked, plus the offset of this uuid inside it. Keying off the
    parent block alone is not enough: H2 and H3 are the same mounting-hole
    footprint, so their inner blocks are byte-identical and collide. A
    top-level item is unique by its reference or its coordinates, and the
    layout within one is stable, so the pair is stable too.

    Two top-level items that are still identical after blanking are
    interchangeable by definition, so the counter that separates them can
    assign either way without changing the bytes that come out.
    """
    parent, span, by_start = _blocks(text)
    seen = collections.Counter()
    pieces, pos = [], 0
    for m in UUID_RE.finditer(text):
        top = _top_level(parent, by_start[m.start()])
        if top is None:                         # a uuid on the board itself
            key = "root"
        else:
            start, end = span[top]
            blanked = UUID_RE.sub('(uuid "")', text[start:end])
            key = f"{blanked}@{m.start() - start}"
        seen[key] += 1
        pieces.append(text[pos:m.start(1)])
        pieces.append(str(uuid.uuid5(NS, f"{key}#{seen[key]}")))
        pos = m.end(1)
    pieces.append(text[pos:])
    return "".join(pieces)


def _top_level(parent, idx):
    """The ancestor of idx that sits directly inside the root block."""
    while parent[idx] is not None and parent[parent[idx]] is not None:
        idx = parent[idx]
    return idx if parent[idx] is not None else None


def _blocks(text):
    """One pass over the text: every block's parent, extent and start offset.

    Brackets inside quoted strings are not structure - footprint descriptions
    contain them - so the scanner tracks string state.
    """
    parent, span, by_start, opens, n = {}, {}, {}, [], 0
    in_str = esc = False
    for i, ch in enumerate(text):
        if in_str:
            if esc:
                esc = False
            elif ch == "\\":
                esc = True
            elif ch == '"':
                in_str = False
        elif ch == '"':
            in_str = True
        elif ch == "(":
            parent[n] = opens[-1] if opens else None
            span[n] = [i, None]
            by_start[i] = n
            opens.append(n)
            n += 1
        elif ch == ")" and opens:
            span[opens.pop()][1] = i + 1
    return parent, span, by_start


def _seg_rect_gap(p, q, rect):
    """Distance from segment p-q to an axis-aligned rect, 0 if it touches."""
    x0, y0, x1, y1 = rect
    def pt_seg(px, py, ax, ay, bx, by):
        dx, dy = bx - ax, by - ay
        if dx == dy == 0:
            return math.hypot(px - ax, py - ay)
        t = max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / (dx * dx + dy * dy)))
        return math.hypot(px - (ax + t * dx), py - (ay + t * dy))
    for px, py in (p, q):
        if x0 <= px <= x1 and y0 <= py <= y1:
            return 0.0
    corners = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
    best = min(pt_seg(cx, cy, *p, *q) for cx, cy in corners)
    for i in range(4):
        a, bb = corners[i], corners[(i + 1) % 4]
        best = min(best, pt_seg(*p, *a, *bb), pt_seg(*q, *a, *bb))
    return best


def check_silk_over_copper(board):
    """No silkscreen text printed on top of a track.

    KiCad does not test this, because it is not a manufacturing defect - silk
    ink sits on soldermask and the board works either way. It is a legibility
    defect, and on this board the silk that matters most is the pin names you
    read while wiring it. The first routed version printed "D23" straight
    through the button track, which is how this check came to exist.

    Measured segment-to-rectangle, not bounding box to bounding box: every
    diagonal track reads as a false positive otherwise.
    """
    def mmf(v):
        return pcbnew.ToMM(v)

    texts = []
    for d in board.GetDrawings():
        if isinstance(d, pcbnew.PCB_TEXT) and d.GetLayer() == pcbnew.F_SilkS:
            texts.append((d.GetText(), d.GetBoundingBox()))
    for fp in board.GetFootprints():
        for f in (fp.Reference(), fp.Value()):
            if f.IsVisible() and f.GetLayer() == pcbnew.F_SilkS:
                texts.append((f"{fp.GetReference()} {f.GetText()}", f.GetBoundingBox()))

    problems, closest = [], []
    for t in board.GetTracks():
        if t.Type() != pcbnew.PCB_TRACE_T or t.GetLayer() != pcbnew.F_Cu:
            continue
        p = (mmf(t.GetStart().x), mmf(t.GetStart().y))
        q = (mmf(t.GetEnd().x), mmf(t.GetEnd().y))
        half = mmf(t.GetWidth()) / 2
        for name, bb in texts:
            rect = (mmf(bb.GetLeft()), mmf(bb.GetTop()),
                    mmf(bb.GetRight()), mmf(bb.GetBottom()))
            gap = _seg_rect_gap(p, q, rect) - half
            closest.append(gap)
            if gap <= 0:
                problems.append(f"silk {name!r} sits on the {t.GetNetname()} track "
                                f"{p} -> {q}")
    return problems, (min(closest) if closest else None)


def check_silk_text_collisions(board):
    """No two pieces of silkscreen text sit on top of each other.

    KiCad's own silkscreen-overlap rule does not cover this case, because a
    hidden reference is not plotted and so cannot be a manufacturing defect.
    It is still drawn - the PCB editor shows hidden text in grey - so a hidden
    reference left on its auto-placed spot appears on top of whatever label
    took that spot, and the board looks wrong to the person reading it. That is
    how "J4" ended up printed across "J4 CLOSED".

    Text bounding boxes are rectangles and tight, so comparing them is exact.
    Footprint outlines are deliberately not compared: a round part like C1 has
    a bounding box far larger than its silk, and every near-miss against it
    reads as a collision when KiCad's geometry check says otherwise.
    """
    def tmm(v):
        return pcbnew.ToMM(v)

    texts = []
    for d in board.GetDrawings():
        if isinstance(d, pcbnew.PCB_TEXT) and d.GetLayer() == pcbnew.F_SilkS:
            texts.append((f"{d.GetText()!r}", d.GetBoundingBox(), None))
    for fp in board.GetFootprints():
        ref = fp.GetReference()
        for f in (fp.Reference(), fp.Value()):
            if f.GetLayer() != pcbnew.F_SilkS or not f.GetText():
                continue
            tag = f"{ref} {f.GetText()!r}" + ("" if f.IsVisible() else " (hidden)")
            texts.append((tag, f.GetBoundingBox(), ref))

    problems = []
    for i, (n1, b1, o1) in enumerate(texts):
        for n2, b2, o2 in texts[i + 1:]:
            if o1 is not None and o1 == o2:
                continue
            if b1.Intersects(b2):
                problems.append(f"silk text {n1} overlaps {n2}")
    return problems


def verify(path, want):
    """Reload the saved file and check it against the circuit, not memory."""
    board = pcbnew.LoadBoard(str(path))
    problems = []

    actual, paths = {}, {}
    for fp in board.GetFootprints():
        ref = fp.GetReference()
        paths[ref] = fp.GetPath().AsString()
        for pad in fp.Pads():
            num = pad.GetNumber()
            if num:
                actual.setdefault((ref, num), set()).add(pad.GetNetname())

    for key, net in want.items():
        got = actual.get(key)
        if got is None:
            problems.append(f"{key[0]}.{key[1]} is not on the board")
        elif got != {net}:
            problems.append(f"{key[0]}.{key[1]} should be {net}, board says {sorted(got)}")

    for key, got in actual.items():
        if key not in want and got != {""}:
            problems.append(f"{key[0]}.{key[1]} is on {sorted(got)} but no net wants it")

    for ref in COMPONENTS:
        want_path = f"/{SHEET_UUID}/{uuid.uuid5(NS, f'sym/{ref}')}"
        if paths.get(ref) != want_path:
            problems.append(f"{ref} path is {paths.get(ref)!r}, schematic needs {want_path!r}")

    missing = set(COMPONENTS) - {fp.GetReference() for fp in board.GetFootprints()}
    if missing:
        problems.append(f"missing footprints: {sorted(missing)}")

    silk, gap = check_silk_over_copper(board)
    problems += silk
    problems += check_silk_text_collisions(board)
    if gap is not None:
        print(f"silk legibility: no text on copper, closest {gap:.3f} mm")

    return problems


def main():
    out, want, segments = build()
    print(f"generated: {len(COMPONENTS)} footprints, {len(NETS)} nets, "
          f"{segments} track segments, {len(VIAS)} vias, "
          f"{DEVKIT_ROW_SPACING_MM} mm row spacing")

    problems = verify(out, want)
    if problems:
        print("VERIFICATION FAILED:\n  " + "\n  ".join(problems))
        raise SystemExit(1)
    print(f"verified: every pad on {out.name} carries the net circuit.py gives it, "
          f"and all {len(COMPONENTS)} footprints link to their schematic symbol")

    rpt = HERE / "drc.json"
    subprocess.run([str(KICAD_CLI), "pcb", "drc", "--format", "json",
                    "--severity-error", "--severity-warning",
                    "-o", str(rpt), str(out)],
                   capture_output=True, text=True)
    report = json.loads(rpt.read_text())
    rpt.unlink()

    buckets = {k: report.get(k, []) for k in
               ("violations", "unconnected_items", "schematic_parity")}
    for kind, items in buckets.items():
        print(f"DRC {kind}: {len(items)}")
        for v in items[:12]:
            where = v.get("items", [{}])[0].get("description", "")
            print(f"  {v.get('type')}: {v.get('description')}  {where}")
    if any(buckets.values()):
        raise SystemExit("DRC is not clean - the board is not orderable")
    print("DRC clean: no violations, nothing unconnected, parity with the schematic")

    export_fab(out)


def export_fab(pcb):
    """Gerbers and drill files, zipped the way a fab wants them.

    Only run once DRC is clean - these are the files that get manufactured,
    and a stale zip next to a fixed board is a trap worth not setting.
    """
    gerbers = HERE / "gerbers"
    if gerbers.exists():
        shutil.rmtree(gerbers)
    gerbers.mkdir()

    layers = ("F.Cu,B.Cu,F.Paste,B.Paste,F.Silkscreen,B.Silkscreen,"
              "F.Mask,B.Mask,Edge.Cuts")
    subprocess.run([str(KICAD_CLI), "pcb", "export", "gerbers",
                    "--no-protel-ext", "--layers", layers,
                    "-o", f"{gerbers}/", str(pcb)], capture_output=True, check=True)
    # Separate plated and non-plated: the four mounting holes must not come
    # back plated, and one merged file leaves that to the fab to guess.
    subprocess.run([str(KICAD_CLI), "pcb", "export", "drill",
                    "--format", "excellon", "--excellon-separate-th",
                    "--generate-map", "--map-format", "gerberx2",
                    "-o", f"{gerbers}/", str(pcb)], capture_output=True, check=True)

    zip_path = HERE / f"{PROJECT}-gerbers"
    shutil.make_archive(str(zip_path), "zip", gerbers)
    print(f"fab files: {len(list(gerbers.iterdir()))} in {zip_path.name}.zip")


if __name__ == "__main__":
    main()
