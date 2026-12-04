"""Generate the KiCad schematic and netlist, then verify one against the other.

    python3 hardware/gen_kicad.py

Writes garage-controller.kicad_sch and garage-controller.net, then has
kicad-cli export a netlist from the schematic and diffs it against the
generated one. Any mismatch is a failure.
"""

import argparse
import math
import subprocess
import sys
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import sexp as S
from circuit import COMPONENTS, NETS, NO_CONNECT, EXPECTED_PIN_NAMES

HERE = Path(__file__).parent
PROJECT = "garage-controller"
KICAD_CLI = Path("/Applications/KiCad/KiCad.app/Contents/MacOS/kicad-cli")
NS = uuid.UUID("6f1b3c22-7a4e-4f1d-9c3a-2b8d5e0a7f10")
SHEET_UUID = str(uuid.uuid5(NS, "sheet"))
STUB = 2.54


def configure(argv):
    """Let a second board reuse this generator instead of copying it.

    The snapboard build is the same circuit on different copper, so it wants
    the same schematic generated from the same source of truth, written
    somewhere else. With no arguments the PCB project is untouched.
    """
    global HERE, PROJECT
    ap = argparse.ArgumentParser(description="Generate a KiCad schematic from circuit.py")
    ap.add_argument("--project", default=PROJECT, help="base filename, without extension")
    ap.add_argument("--out", type=Path, default=HERE, help="directory to write into")
    args = ap.parse_args(argv)
    PROJECT, HERE = args.project, args.out
    HERE.mkdir(parents=True, exist_ok=True)


def uid(*parts):
    return S.Str(str(uuid.uuid5(NS, "/".join(parts))))


def verify_pins(pinmap):
    """Re-read the libraries and fail if a pin mapping has drifted."""
    problems = []
    for lib_id, expected in EXPECTED_PIN_NAMES.items():
        actual = {p["number"]: p["name"] for p in pinmap[lib_id]}
        for num, name in expected.items():
            if actual.get(num) != name:
                problems.append(f"{lib_id} pin {num}: library says {actual.get(num)!r}, expected {name!r}")
    return problems


def check(pinmap):
    problems = []
    wired = {}
    for net, nodes in NETS.items():
        for ref, pin in nodes:
            if ref not in COMPONENTS:
                problems.append(f"net {net}: unknown component {ref}")
                continue
            if pin not in {p["number"] for p in pinmap[COMPONENTS[ref][0]]}:
                problems.append(f"net {net}: {ref} has no pin {pin}")
            if (ref, pin) in wired:
                problems.append(f"{ref}.{pin} is on both {wired[(ref, pin)]} and {net}")
            wired[(ref, pin)] = net
        if len(nodes) < 2:
            problems.append(f"net {net} has fewer than two nodes")

    for ref, (lib_id, *_rest) in COMPONENTS.items():
        if ref.startswith("J") and "_Socket" in lib_id:
            continue  # dev board socket, most pins unused by design
        for p in pinmap[lib_id]:
            key = (ref, p["number"])
            if key not in wired and key not in NO_CONNECT:
                problems.append(f"{ref}.{p['number']} is unconnected and not marked no-connect")

    problems += verify_pins(pinmap)
    return problems


def emit_netlist():
    out = ['(export (version "E")', "  (design",
           f'    (source "{PROJECT}.kicad_sch")', '    (tool "gen_kicad.py")', "  )",
           "  (components"]
    for ref, (lib_id, value, fp, desc) in COMPONENTS.items():
        lib, part = lib_id.split(":")
        out += [f'    (comp (ref "{ref}")', f'      (value "{value}")',
                f'      (footprint "{fp}")', f'      (description "{desc}")',
                f'      (libsource (lib "{lib}") (part "{part}"))',
                '      (sheetpath (names "/") (tstamps "/"))',
                f'      (tstamps "{uid("sym", ref)}"))']
    out += ["  )", "  (nets"]
    for code, (name, nodes) in enumerate(NETS.items(), 1):
        out.append(f'    (net (code "{code}") (name "{name}")')
        for ref, pin in nodes:
            out.append(f'      (node (ref "{ref}") (pin "{pin}"))')
        out.append("    )")
    return "\n".join(out + ["  )", ")"]) + "\n"


# (X, Y, mirror). Hand-placed, like gen_pcb.py's PLACEMENT and for the same
# reason: a grid that no one chose puts every part in a box of its own and the
# reader has to hold the netlist in their head. Laid out left to right - the
# dev board, then each chain, then the connector it drives.
#
# Y is sheet-down, and a symbol's pins sit at Y minus the library's pin y. For
# R and C that is Y-3.81 (pin 1, top) and Y+3.81 (pin 2, bottom), so a part
# whose pin has to land on a horizontal run at y=N is placed at N+3.81 or
# N-3.81 depending on which pin the net wants. Get that backwards and the net
# still connects - to the wrong pin - which is why the export is diffed
# against circuit.py rather than eyeballed.
PLACEMENT = {
    "J1":  (60.0, 100.0, True),
    "J2":  (60.0, 200.0, True),

    # Closed-limit chain, left to right along y=60.
    "R5":  (95.0,  56.19, False),
    "C3":  (110.0, 63.81, False),
    "R3":  (125.0, 63.81, False),
    "J4":  (180.0, 74.54, False),

    # Open-limit chain, the same shape 50 mm lower.
    "R6":  (95.0, 106.19, False),
    "C4":  (110.0, 113.81, False),
    "R4":  (125.0, 113.81, False),
    "J5":  (180.0, 122.0,  False),

    # Trigger chain. R1 is placed so its pin 1 - the TRIGGER end - is the one
    # the run from D26 reaches.
    "R1":  (95.0, 163.81, False),
    "R2":  (120.0, 175.81, False),
    "Q1":  (140.0, 160.0, False),
    "J3":  (180.0, 145.0, False),

    # Button, and the decoupling pair, which have no signal net to be part of.
    "SW1": (100.0, 182.22, False),
    "C1":  (150.0, 200.0, False),
}

# Drawn as wires. Everything else - GND and +3V3 - stays a label on a stub,
# which is ordinary schematic practice: a drawn ground net on a board with
# thirteen ground pins is a thicket, and says nothing a label does not.
POWER_NETS = {"GND", "+3V3"}

# (net, waypoints). Same convention as gen_pcb.py's ROUTES: polylines that
# join where they touch, so a branch is a polyline starting on an existing
# run. The three runs off J1 leave at different x so none of them crosses
# another - D26 is the lowest pin and takes the nearest lane.
WIRES = [
    ("SENSE_CLOSED", [(65.08, 94.92), (75.0, 94.92), (75.0, 60.0), (125.0, 60.0)]),
    ("SW_CLOSED",    [(125.0, 67.62), (125.0, 72.0), (174.92, 72.0)]),

    ("SENSE_OPEN",   [(65.08, 97.46), (80.0, 97.46), (80.0, 110.0), (125.0, 110.0)]),
    ("SW_OPEN",      [(125.0, 117.62), (125.0, 122.0), (174.92, 122.0)]),

    ("TRIGGER",      [(65.08, 102.54), (70.0, 102.54), (70.0, 160.0), (95.0, 160.0)]),
    ("Q1_BASE",      [(95.0, 167.62), (95.0, 172.0), (120.0, 172.0),
                      (120.0, 160.0), (134.92, 160.0)]),
    ("WALL_SW",      [(142.54, 154.92), (142.54, 145.0), (174.92, 145.0)]),

    ("BTN",          [(65.08, 182.22), (94.92, 182.22)]),
]

TOL = 0.01


def _segments():
    for net, pts in WIRES:
        for a, b in zip(pts, pts[1:]):
            yield net, a, b


def _on_segment(p, a, b):
    """True if p lies strictly inside axis-aligned segment a-b."""
    (px, py), (ax, ay), (bx, by) = p, a, b
    if abs(ax - bx) < TOL and abs(px - ax) < TOL:
        lo, hi = sorted((ay, by))
        return lo + TOL < py < hi - TOL
    if abs(ay - by) < TOL and abs(py - ay) < TOL:
        lo, hi = sorted((ax, bx))
        return lo + TOL < px < hi - TOL
    return False


def junction_points(pin_pts):
    """Where three or more things meet, KiCad needs an explicit dot.

    Counted rather than listed: a wire ending on another wire's interior
    splits it, so that point carries three connections even though only two
    polylines were written. Miss one and the schematic quietly loses a branch
    - which the netlist diff would catch, but only after telling you the net
    is wrong rather than where.
    """
    segs = list(_segments())
    cand = {a for _n, a, _b in segs} | {b for _n, _a, b in segs} | set(pin_pts)
    out = []
    for p in sorted(cand):
        n = sum(1 for _net, a, b in segs
                if (abs(p[0] - a[0]) < TOL and abs(p[1] - a[1]) < TOL)
                or (abs(p[0] - b[0]) < TOL and abs(p[1] - b[1]) < TOL))
        n += sum(2 for _net, a, b in segs if _on_segment(p, a, b))
        if any(abs(p[0] - q[0]) < TOL and abs(p[1] - q[1]) < TOL for q in pin_pts):
            n += 1
        if n >= 3:
            out.append(p)
    return out


def stub_vector(angle):
    """Sheet-space unit vector pointing away from the symbol body."""
    return (-math.cos(math.radians(angle)), math.sin(math.radians(angle)))


def emit_schematic(pinmap, symtrees):
    net_of = {(r, p): n for n, nodes in NETS.items() for r, p in nodes}
    pin_pts = []

    body = ["kicad_sch", ["version", 20251024], ["generator", S.Str("gen_kicad")],
            ["generator_version", S.Str("10.0")], ["uuid", S.Str(SHEET_UUID)],
            ["paper", S.Str("A3")]]

    libs = ["lib_symbols"]
    for lib_id in dict.fromkeys(v[0] for v in COMPONENTS.values()):
        tree = [x for x in symtrees[lib_id]]
        tree[1] = S.Str(lib_id)
        libs.append(tree)
    body.append(libs)

    for ref, (lib_id, value, fp, _desc) in COMPONENTS.items():
        if ref not in PLACEMENT:
            raise SystemExit(f"{ref} has no placement")
        X, Y, mirror = PLACEMENT[ref]
        inst = ["symbol", ["lib_id", S.Str(lib_id)], ["at", X, Y, 0], ["unit", 1]]
        if mirror:
            inst.append(["mirror", "y"])
        inst += [
                 ["exclude_from_sim", "no"], ["in_bom", "yes"], ["on_board", "yes"],
                 ["dnp", "no"], ["uuid", uid("sym", ref)]]
        # Resistors and capacitors are 2.5 mm wide and sit 15 mm apart, so a
        # field parked 12.7 mm to the right lands on the NEXT part. They get
        # the conventional treatment instead - reference above, value beside -
        # while the connectors, which are wide and far apart, keep the offset.
        # Beside the body, not above it: a part whose top pin carries a power
        # label (R5, R6, C1) already has text directly above the pin, and
        # a reference parked there lands on it.
        dx = 2.54 if lib_id.startswith("Device:") else 12.7
        fields = [("Reference", ref, X + dx, Y - 2.54, False),
                  ("Value", value, X + dx, Y + 2.54, False)]
        fields += [("Footprint", fp, X + 12.7, Y + 5.08, True),
                   ("Datasheet", "", X + 12.7, Y + 7.62, True),
                   ("Description", "", X + 12.7, Y + 10.16, True)]
        for name, val, fx, fy, hidden in fields:
            eff = ["effects", ["font", ["size", 1.27, 1.27]]]
            if hidden:
                eff.append(["hide", "yes"])
            inst.append(["property", S.Str(name), S.Str(val), ["at", fx, fy, 0], eff])
        inst.append(["instances", ["project", S.Str(PROJECT),
                     ["path", S.Str("/" + SHEET_UUID), ["reference", S.Str(ref)], ["unit", 1]]]])
        body.append(inst)

        for p in pinmap[lib_id]:
            key = (ref, p["number"])
            px = X - p["x"] if mirror else X + p["x"]
            py = Y - p["y"]
            if key in NO_CONNECT:
                body.append(["no_connect", ["at", px, py], ["uuid", uid("nc", ref, p["number"])]])
                continue
            net = net_of.get(key)
            if net is None:
                continue
            if net not in POWER_NETS:
                # A drawn run in WIRES already lands on this pin. Adding a
                # stub here too would leave a 2.54 mm spur hanging off it.
                pin_pts.append((px, py))
                continue
            dx, dy = stub_vector(p["angle"])
            if mirror:
                dx = -dx
            ex, ey = px + dx * STUB, py + dy * STUB
            body.append(["wire", ["pts", ["xy", px, py], ["xy", ex, ey]],
                         ["stroke", ["width", 0], ["type", "default"]],
                         ["uuid", uid("wire", ref, p["number"])]])
            lang = {(1, 0): 0, (-1, 0): 180, (0, -1): 90, (0, 1): 270}[(round(dx), round(dy))]
            body.append(["label", S.Str(net), ["at", ex, ey, lang],
                         ["effects", ["font", ["size", 1.27, 1.27]],
                          ["justify", "left", "bottom"]],
                         ["uuid", uid("lbl", ref, p["number"])]])

    for i, (net, pts) in enumerate(WIRES):
        for j, (a, b) in enumerate(zip(pts, pts[1:])):
            body.append(["wire", ["pts", ["xy", a[0], a[1]], ["xy", b[0], b[1]]],
                         ["stroke", ["width", 0], ["type", "default"]],
                         ["uuid", uid("run", net, str(i), str(j))]])
        # Name the run. Without a label KiCad invents one from the first pin
        # it finds, and the netlist diff fails on a name rather than on a
        # connection - which reads like a wiring bug and is not one.
        # On the LONGEST segment, not the first. The first is usually the
        # short hop off a dev-board pin, and three runs leaving J1 within
        # 2.54 mm of each other put three labels in the same square centimetre.
        a, b = max(zip(pts, pts[1:]),
                   key=lambda s: abs(s[0][0] - s[1][0]) + abs(s[0][1] - s[1][1]))
        lx, ly = (a[0] + b[0]) / 2, (a[1] + b[1]) / 2
        vertical = abs(a[0] - b[0]) < TOL
        body.append(["label", S.Str(net), ["at", lx, ly, 90 if vertical else 0],
                     ["effects", ["font", ["size", 1.27, 1.27]],
                      ["justify", "left", "bottom"]],
                     ["uuid", uid("netlbl", net)]])

    for k, (jx, jy) in enumerate(junction_points(pin_pts)):
        body.append(["junction", ["at", jx, jy], ["diameter", 0],
                     ["color", 0, 0, 0, 0], ["uuid", uid("jct", str(k))]])

    body.append(["sheet_instances", ["path", S.Str("/"), ["page", S.Str("1")]]])
    body.append(["embedded_fonts", "no"])
    return S.dumps(body) + "\n"


def parse_netlist(text):
    tree = S.parse(text)[0]
    nets = {}
    for net in S.find(S.one(tree, "nets"), "net"):
        name = str(S.one(net, "name")[1])
        nodes = {(str(S.one(n, "ref")[1]), str(S.one(n, "pin")[1])) for n in S.find(net, "node")}
        nets[name] = nodes
    return nets


def main():
    configure(sys.argv[1:])
    symtrees, pinmap = {}, {}
    for lib_id in dict.fromkeys(v[0] for v in COMPONENTS.values()):
        lib, part = lib_id.split(":")
        tree, pins = S.resolve(lib, part)
        symtrees[lib_id], pinmap[lib_id] = tree, pins

    problems = check(pinmap)
    if problems:
        raise SystemExit("circuit check failed:\n  " + "\n  ".join(problems))

    (HERE / f"{PROJECT}.net").write_text(emit_netlist())
    (HERE / f"{PROJECT}.kicad_sch").write_text(emit_schematic(pinmap, symtrees))
    print(f"generated: {len(COMPONENTS)} components, {len(NETS)} nets")

    exported = HERE / "_verify.net"
    r = subprocess.run([str(KICAD_CLI), "sch", "export", "netlist",
                        "--output", str(exported), str(HERE / f"{PROJECT}.kicad_sch")],
                       capture_output=True, text=True)
    if r.returncode != 0:
        print("kicad-cli failed:\n" + (r.stderr or r.stdout))
        raise SystemExit(1)

    mine = parse_netlist((HERE / f"{PROJECT}.net").read_text())
    theirs = parse_netlist(exported.read_text())
    # KiCad names a net after its label prefixed with the sheet path ("/GND").
    theirs = {k.lstrip("/"): v for k, v in theirs.items()
              if not k.lstrip("/").startswith("unconnected-")}

    fails = []
    for name, nodes in mine.items():
        if name not in theirs:
            fails.append(f"net {name} missing from the schematic")
        elif theirs[name] != nodes:
            fails.append(f"net {name}: schematic has {sorted(theirs[name])}, "
                         f"intended {sorted(nodes)}")
    for name in theirs:
        if name not in mine:
            fails.append(f"schematic has extra net {name}: {sorted(theirs[name])}")

    exported.unlink()
    if fails:
        print("VERIFICATION FAILED:\n  " + "\n  ".join(fails))
        raise SystemExit(1)
    print(f"verified: all {len(mine)} nets in the schematic match the netlist")


if __name__ == "__main__":
    main()
