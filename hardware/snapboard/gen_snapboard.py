"""Model the ElectroCookie snapboard as real copper, so KiCad computes the nets.

    /Applications/KiCad/KiCad.app/Contents/Frameworks/Python.framework/\
Versions/3.9/bin/python3 hardware/snapboard/gen_snapboard.py

This is a build reference, not a board to be manufactured. The point of
modelling the protoboard's own copper rather than just drawing parts on a grid
is that connectivity then comes out of KiCad's engine instead of out of my
head: a group accidentally carrying two nets shows up as a DRC short, which is
exactly how a hand-built protoboard goes wrong.

GRID, below, is measured rather than assumed - see the comment on it.
"""

import json
import sys
import uuid
from pathlib import Path

import pcbnew

sys.path.insert(0, str(Path(__file__).parent.parent))
from circuit import COMPONENTS, NETS, DEVKIT_ROW_SPACING_MM

HERE = Path(__file__).parent
PROJECT = "snapboard-controller"
KICAD_CLI = Path("/Applications/KiCad/KiCad.app/Contents/MacOS/kicad-cli")
FP_ROOT = Path("/Applications/KiCad/KiCad.app/Contents/SharedSupport/footprints")
NS = uuid.UUID("6f1b3c22-7a4e-4f1d-9c3a-2b8d5e0a7f10")

PITCH = 2.54

# Counted off the physical board by Eddie, 2026-11-08.
#
# NOT the ElectroCookie B081QYPHHP in docs/shopping-list.md. That one is
# 96.5 x 88.9 mm snapping into 48.25 x 44.45 quarters. This board is 90 x 100
# snapping into four 45 x 50 quarters, so it is a different board and the
# shopping list records a purchase that is not what got used. Worth correcting
# there before anyone orders a replacement.
#
# A quarter is 17 x 19 holes: ONE power-rail row at the top, seventeen field
# rows, one rail row at the bottom. 1 + 17 + 1 = 19. Not a breadboard-style
# pair at each edge - corrected 2026-11-08 from the built board, where the
# upper rail is GND and the lower is 3V3, one bus each.
#
# The field is then 17 rows, which is the 2 + 3 + 3 + 3 + 3 + 3 that was
# counted: five 3-hole groups and one 2-hole group where it does not divide.
#
# The 19 was counted; the 17 is DERIVED and worth confirming. 19 rows is
# 45.72 mm of pitch, which only fits the 50 mm axis, so the 45 mm axis is the
# columns. 17 there gives a 2.18 mm margin against the rows' 2.14 mm, and
# boards are laid out with equal edge margins. 16 would leave 3.45 mm and 18
# would leave 0.91 mm, so neither matches.
#
# Groups run DOWN the field, five 3-hole pills per column, 5 x 3 = 15 exactly.
# Holes in one group are vertically adjacent; neighbouring columns are
# isolated from each other.
#
# 19 holes is 18 gaps, so 45.72 mm inside the 50 mm axis - a 2.14 mm margin.
# That is a sane edge distance, which is itself corroboration of the count;
# 20 holes would leave 0.8 mm and no board is laid out that way.
#
# ONE quarter, 45 x 50 mm. The PCB project is 88 x 50 - this is under half
# the area, and it fits because the dev board is socketed on the REVERSE
# face. Its pins occupy 30 holes, but the front surface above them stays
# free, which is where the sense channels actually sit on the built board.
QUAD_COLS = 17                      # across a quarter (derived, see above)
ROW_GROUPS = ("rail", 2, 3, 3, 3, 3, 3, "rail")      # sums to 19
QUAD_W, QUAD_H = 45.0, 50.0

PAD_DIA, PAD_DRILL = 1.9, 1.2       # 1.2 mm bore is from the maker's spec
WEB_W = 1.0                         # "Web Width: 0.04in (1mm)", likewise

X0, Y0 = 100.0, 100.0               # top-left of the half board
QUADS = 1                           # ONE quarter. The dev board is socketed on
                                    # the REVERSE face, so its 30 pins cost holes
                                    # but no surface - which is what makes the
                                    # whole circuit fit in 45 x 50 mm.
BOARD_W, BOARD_H = QUAD_W * QUADS, QUAD_H

COL_MARGIN = (QUAD_W - (QUAD_COLS - 1) * PITCH) / 2
ROW_COUNT = sum(1 if g == "rail" else g for g in ROW_GROUPS)
ROW_MARGIN = (QUAD_H - (ROW_COUNT - 1) * PITCH) / 2


# The dev board lies with its long axis along the columns and the USB-C end
# hanging off the west edge, the same decision the PCB made. Pin 1 is the
# antenna end on both headers, so pin n sits at column 15 - n.
#
# Rows 4 and 14 are a pick out of the pairs that are 25.4 mm apart, chosen so
# each pin's spare holes fall outside the module's own outline rather than
# under it, where no iron reaches once the sockets are seated. The group
# boundaries moved when the rail count was corrected, so this is re-derived
# at run time by pick_module_rows() rather than asserted here.
#
# That is what makes "solder everything underneath first" unnecessary for the
# links. It still applies to any component placed under the module.
# Auto-placed designators land on pads, because almost every square
# millimetre of this board IS a pad. Parked in the top and bottom margins
# instead - the only copper-free strips there are. Legibility is the real
# reason, not the DRC rule: this is a sheet you print and lay beside the
# board, and a label printed over a hole is a label you cannot read.
REF_SIZE = 0.8
REF_POS = {"J1": (119.96, 100.95), "J2": (119.96, 149.05)}

MODULE_PIN1_COL = 14
MODULE_QUAD = 0

# Set this to the rows the board was ACTUALLY built on, once known. Left None,
# the generator picks the best pair itself and says so.
MODULE_ROW_BUILT = None


def group_bounds():
    """(first_row, last_row) for each field group, rails excluded."""
    bounds, r = [], 0
    for g in ROW_GROUPS:
        if g == "rail":
            r += 1
        else:
            bounds.append((r, r + g - 1))
            r += g
    return bounds


def pick_module_rows():
    """Choose the rows for J1 and J2, rather than hard-coding them.

    The two rows must be DEVKIT_ROW_SPACING_MM apart and land in different
    groups - same group would short a pin pair. Among those, prefer a pair
    whose leftover holes all fall outside the span the module covers, so every
    spare hole stays reachable with the module seated.

    Derived rather than written down because the group boundaries move
    whenever the grid is corrected, and this grid has been corrected twice.
    A hard-coded pair goes on looking deliberate long after it stopped being
    right - which is exactly what happened to rows 4 and 14.
    """
    bounds = group_bounds()

    def grp(r):
        return next((i for i, (lo, hi) in enumerate(bounds) if lo <= r <= hi), None)

    span = round(DEVKIT_ROW_SPACING_MM / PITCH)
    clear, usable = [], []
    for a in range(ROW_COUNT):
        b, ga, gb = a + span, grp(a), grp(a + span)
        if ga is None or gb is None or ga == gb:
            continue
        usable.append((a, b))
        spares = [x for x in range(*bounds[ga]) if x != a] + \
                 [bounds[ga][1]] * (bounds[ga][1] != a) + \
                 [x for x in range(*bounds[gb]) if x != b] + \
                 [bounds[gb][1]] * (bounds[gb][1] != b)
        if all(x < a or x > b for x in set(spares)):
            clear.append((a, b))
    if not usable:
        raise SystemExit("no row pair puts J1 and J2 in different groups")
    return (clear or usable)[0], clear, usable


def mm(v):
    return pcbnew.FromMM(v)


def at(x, y):
    return pcbnew.VECTOR2I(mm(x), mm(y))


def col_x(quad, col):
    return X0 + quad * QUAD_W + COL_MARGIN + col * PITCH


def row_y(row):
    return Y0 + ROW_MARGIN + row * PITCH


def add_pad(fp, n, x, y, ox, oy):
    p = pcbnew.PAD(fp)
    p.SetNumber(str(n))
    p.SetShape(pcbnew.PAD_SHAPE_CIRCLE)
    p.SetAttribute(pcbnew.PAD_ATTRIB_PTH)
    p.SetSize(pcbnew.VECTOR2I(mm(PAD_DIA), mm(PAD_DIA)))
    p.SetDrillSize(pcbnew.VECTOR2I(mm(PAD_DRILL), mm(PAD_DRILL)))
    p.SetLayerSet(p.PTHMask())
    fp.Add(p)
    p.SetPosition(at(x, y))
    try:
        p.SetPos0(pcbnew.VECTOR2I(mm(x - ox), mm(y - oy)))
    except AttributeError:
        pass
    return p


def add_web(board, net, a, b):
    """The copper joining holes inside one group, on both faces.

    A track, not a footprint graphic. Graphics on a copper layer carry no net,
    so KiCad reads every web as anonymous copper touching three pads it should
    be clear of - 1158 clearance violations on this board, all of them the
    model's fault rather than the layout's. A track carries the group's net,
    which is also the truthful description: the web IS copper joining pads.
    """
    for layer in (pcbnew.F_Cu, pcbnew.B_Cu):
        t = pcbnew.PCB_TRACK(board)
        t.SetStart(at(*a))
        t.SetEnd(at(*b))
        t.SetWidth(mm(WEB_W))
        t.SetLayer(layer)
        t.SetNet(net)
        board.Add(t)


def add_group(board, ref, holes):
    """One isolated pad group: N holes joined by copper, nothing else."""
    ox, oy = holes[0]
    fp = pcbnew.FOOTPRINT(board)
    fp.SetPosition(at(ox, oy))
    fp.SetReference(ref)
    fp.SetValue("")
    fp.Reference().SetVisible(False)
    fp.Value().SetVisible(False)
    for i, (x, y) in enumerate(holes, 1):
        add_pad(fp, i, x, y, ox, oy)
    board.Add(fp)
    return fp


def add_outline(board):
    pts = [(X0, Y0), (X0 + BOARD_W, Y0),
           (X0 + BOARD_W, Y0 + BOARD_H), (X0, Y0 + BOARD_H)]
    for a, b in zip(pts, pts[1:] + pts[:1]):
        s = pcbnew.PCB_SHAPE(board)
        s.SetShape(pcbnew.SHAPE_T_SEGMENT)
        s.SetStart(at(*a))
        s.SetEnd(at(*b))
        s.SetLayer(pcbnew.Edge_Cuts)
        s.SetWidth(mm(0.1))
        board.Add(s)


def add_vcut(board):
    """The V-cut between the two quadrants, drawn so it cannot be forgotten."""
    x = X0 + QUAD_W
    s = pcbnew.PCB_SHAPE(board)
    s.SetShape(pcbnew.SHAPE_T_SEGMENT)
    s.SetStart(at(x, Y0))
    s.SetEnd(at(x, Y0 + BOARD_H))
    s.SetLayer(pcbnew.Cmts_User)
    s.SetWidth(mm(0.2))
    board.Add(s)


def key(x, y):
    """Grid holes are compared at 0.01 mm, which is finer than any real error."""
    return (round(x, 2), round(y, 2))


def load_footprint(fp_id):
    lib, name = fp_id.split(":")
    fp = pcbnew.FootprintLoad(str(FP_ROOT / f"{lib}.pretty"), name)
    if fp is None:
        raise SystemExit(f"footprint not found: {fp_id}")
    return fp


def place_module(board, ref, holes, module_row):
    """Seat a 1x15 socket strip so pin n lands on column 15 - n.

    The rotation is searched rather than asserted. KiCad's rotation sense for
    a given footprint is easy to get backwards and the failure is silent - the
    strip still looks right, it is just mirrored end for end, which swaps VIN
    for 3V3. Trying all four and keeping the one whose pin 1 and pin 15 land
    where they are meant to removes the chance of being wrong about it.
    """
    row = module_row[ref]
    want1 = key(col_x(MODULE_QUAD, MODULE_PIN1_COL), row_y(row))
    want15 = key(col_x(MODULE_QUAD, MODULE_PIN1_COL - 14), row_y(row))

    for rot in (0, 90, 180, 270):
        fp = load_footprint(COMPONENTS[ref][2])
        fp.SetReference(ref)
        fp.SetValue(COMPONENTS[ref][1])
        fp.SetPosition(at(*col_row_xy(MODULE_QUAD, MODULE_PIN1_COL, row)))
        if rot:
            fp.SetOrientationDegrees(rot)
        got = {p.GetNumber(): key(pcbnew.ToMM(p.GetPosition().x),
                                  pcbnew.ToMM(p.GetPosition().y))
               for p in fp.Pads()}
        if got.get("1") == want1 and got.get("15") == want15:
            fp.Reference().SetPosition(at(*REF_POS[ref]))
            fp.Reference().SetTextSize(
                pcbnew.VECTOR2I(mm(REF_SIZE), mm(REF_SIZE)))
            fp.Reference().SetTextThickness(mm(0.15))
            fp.Value().SetVisible(False)
            board.Add(fp)
            return fp, rot
    raise SystemExit(f"{ref}: no rotation puts pin 1 and pin 15 on their columns")


def col_row_xy(quad, col, row):
    return col_x(quad, col), row_y(row)


def build():
    board = pcbnew.CreateEmptyBoard()
    add_outline(board)
    add_vcut(board)

    holes, groups = {}, {}
    n = 0
    for quad in range(QUADS):
        row = 0
        for g in ROW_GROUPS:
            n += 1
            if g == "rail":
                hs = [(col_x(quad, c), row_y(row)) for c in range(QUAD_COLS)]
                ref = f"RAIL{n}"
                groups[ref] = (add_group(board, ref, hs), hs)
                for h in hs:
                    holes[key(*h)] = ref
                row += 1
            else:
                for c in range(QUAD_COLS):
                    n += 1
                    hs = [(col_x(quad, c), row_y(row + k)) for k in range(g)]
                    ref = f"G{n}"
                    groups[ref] = (add_group(board, ref, hs), hs)
                    for h in hs:
                        holes[key(*h)] = ref
                row += g

    (ra, rb), clear, usable = pick_module_rows()
    module_row = MODULE_ROW_BUILT or {"J1": ra, "J2": rb}

    placed = {}
    for ref in ("J1", "J2"):
        fp, rot = place_module(board, ref, holes, module_row)
        placed[ref] = (fp, rot)
    board.module_row = module_row
    board.row_options = (clear, usable)

    wire_up(board, holes, groups, placed)
    return board, holes, placed


def wire_up(board, holes, groups, placed):
    """Give every group a net, then draw its web as copper carrying that net.

    A pad group IS a circuit node - that is the whole character of a
    protoboard - so modelling it as a net is not a convenience, it is the
    accurate description. Groups no component touches still get a net of their
    own (ISO_*) rather than being left netless: two netless pads overlapping
    read to KiCad as a short, and a board full of spurious shorts hides the
    real one when it appears.
    """
    want = {(r, p): net for net, nodes in NETS.items() for r, p in nodes}

    def pad_group(ref, pad):
        return holes[key(pcbnew.ToMM(pad.GetPosition().x),
                         pcbnew.ToMM(pad.GetPosition().y))]

    group_net = {}
    for ref, (fp, _rot) in placed.items():
        for pad in fp.Pads():
            net = want.get((ref, pad.GetNumber()))
            if net is not None:
                group_net[pad_group(ref, pad)] = net

    made = {}

    def net_of(name):
        if name not in made:
            ni = pcbnew.NETINFO_ITEM(board, name)
            board.Add(ni)
            made[name] = ni
        return made[name]

    for ref, (fp, hs) in groups.items():
        net = net_of(group_net.get(ref, f"ISO_{ref}"))
        for pad in fp.Pads():
            pad.SetNet(net)
        for a, b in zip(hs, hs[1:]):
            add_web(board, net, a, b)

    # Every component pad takes the net of the group it sits in - including
    # the module's unused pins, which carry no circuit net but still occupy a
    # hole and must not read as netless copper inside a netted group.
    for ref, (fp, _rot) in placed.items():
        for pad in fp.Pads():
            pad.SetNet(net_of(group_net.get(pad_group(ref, pad),
                                            f"ISO_{pad_group(ref, pad)}")))


def verify_pads_on_holes(placed, holes):
    """Every component pad must sit exactly on a hole of the real board.

    A protoboard has no copper where there is no hole, so a pad that misses
    the grid is a lead with nowhere to go. On a PCB this class of mistake is
    invisible until you try to build it.
    """
    bad = []
    for ref, (fp, _rot) in placed.items():
        for pad in fp.Pads():
            k = key(pcbnew.ToMM(pad.GetPosition().x),
                    pcbnew.ToMM(pad.GetPosition().y))
            if k not in holes:
                bad.append(f"{ref} pad {pad.GetNumber()} at {k} is not on a hole")
    return bad


def verify_one_net_per_group(placed, holes):
    """No pad group may carry two different nets - that is a solder-bridge short."""
    want = {(r, p): net for net, nodes in NETS.items() for r, p in nodes}
    by_group = {}
    for ref, (fp, _rot) in placed.items():
        for pad in fp.Pads():
            net = want.get((ref, pad.GetNumber()))
            if net is None:
                continue
            k = key(pcbnew.ToMM(pad.GetPosition().x),
                    pcbnew.ToMM(pad.GetPosition().y))
            by_group.setdefault(holes[k], {}).setdefault(net, []).append(
                f"{ref}.{pad.GetNumber()}")
    return [f"group {g} carries {sorted(nets)}: {sorted(sum(nets.values(), []))}"
            for g, nets in by_group.items() if len(nets) > 1]


# DRC rules this board must not be judged by, and why.
#
# Both of these fire on exactly one thing: a component lead sitting in a board
# hole. That is not a defect here, it is what the entire board is made of -
# thirty socket pins in thirty holes, counted once as co-located drills and
# once as a pad inside a courtyard. Sixty findings that are all the model
# working correctly.
#
# The usual reason to keep holes_co_located is that two drill hits in one spot
# wreck a drill bit. That argument does not apply: this board is never
# manufactured. It is a reference for a protoboard that already exists, and
# the holes were drilled by someone else years ago.
#
# Everything else stays on. The point of suppressing these two is that sixty
# known-benign findings hide the first real one.
IGNORED_RULES = {
    "holes_co_located": "a lead in a hole - every component on the board",
    "pth_inside_courtyard": "the same lead, seen from the footprint's side",
    "silk_over_copper": "there is no silkscreen; F.Silk here is annotation",
}

# On silk_over_copper specifically, because suppressing a third rule starts to
# look like suppressing until the report goes green:
#
# This board has no silkscreen. It is a protoboard that already exists, bought
# with its holes already drilled. Nothing on F.Silkscreen will ever be printed
# on fibreglass - it is annotation on a sheet of paper you lay beside the
# board while soldering. A rule about ink being clipped by solder mask is not
# lenient or strict here, it is about a different object.
#
# The margins are 2.14 mm and the first row of pads starts 1.19 mm in, so no
# label of legible size fits anywhere that is not over copper. The real check
# that rule stands in for - can you read it - cannot be automated here and is
# made by looking at the rendered sheet.
#
# silk_edge_clearance stays ON. Text clipped by the board edge is text running
# off the printed page, which is a genuine fault in this artifact.


def set_drc_severities():
    """Write the ignore list into the project file, every run.

    Done here rather than by hand in the KiCad dialog so it travels with the
    generator and cannot quietly drift back on.
    """
    pro = HERE / f"{PROJECT}.kicad_pro"
    doc = json.loads(pro.read_text())
    sev = doc.setdefault("board", {}).setdefault("design_settings", {}) \
             .setdefault("rule_severities", {})
    changed = [r for r in IGNORED_RULES if sev.get(r) != "ignore"]
    for rule in IGNORED_RULES:
        sev[rule] = "ignore"
    pro.write_text(json.dumps(doc, indent=2) + "\n")
    return changed


def main():
    board, holes, placed = build()
    print(f"half board {BOARD_W:.2f} x {BOARD_H:.2f} mm, "
          f"{QUADS} quarters, {QUAD_COLS} cols x {ROW_COUNT} rows each")
    print(f"{len(holes)} holes, margins {COL_MARGIN:.2f} / {ROW_MARGIN:.2f} mm")
    clear, usable = board.row_options
    for ref, (_fp, rot) in sorted(placed.items()):
        print(f"  {ref} seated at row {board.module_row[ref]}, rotation {rot}")
    print(f"  pairs in different groups: {usable}")
    print(f"  of those, spare holes all reachable: {clear or 'none'}")
    if MODULE_ROW_BUILT:
        print("  (using MODULE_ROW_BUILT - the as-built rows, not the best pair)")
    print(f"  row spacing {DEVKIT_ROW_SPACING_MM} mm = "
          f"{board.module_row['J2'] - board.module_row['J1']} hole rows")

    fails = verify_pads_on_holes(placed, holes) + verify_one_net_per_group(placed, holes)
    if fails:
        print("VERIFICATION FAILED:\n  " + "\n  ".join(fails))
        raise SystemExit(1)
    print(f"verified: all pads on holes, no group carrying two nets")

    pcb = HERE / f"{PROJECT}.kicad_pcb"
    board.Save(str(pcb))

    changed = set_drc_severities()
    for rule in changed:
        print(f"  DRC rule ignored: {rule} - {IGNORED_RULES[rule]}")


if __name__ == "__main__":
    main()
