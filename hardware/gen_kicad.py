"""Generate the KiCad schematic and netlist, then verify one against the other.

    python3 hardware/gen_kicad.py

Writes garage-controller.kicad_sch and garage-controller.net, then has
kicad-cli export a netlist from the schematic and diffs it against the
generated one. Any mismatch is a failure.
"""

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


def layout(pinmap):
    """Place components on a grid roomy enough for pin stubs and labels."""
    spans = {}
    for ref, (lib_id, *_r) in COMPONENTS.items():
        ys = [p["y"] for p in pinmap[lib_id]]
        spans[ref] = max(ys) - min(ys) if ys else 0
    cell_h = max(spans.values()) + 40.64
    cell_w = 76.2
    cols = 5
    pos = {}
    for i, ref in enumerate(COMPONENTS):
        r, c = divmod(i, cols)
        pos[ref] = (50.8 + c * cell_w, 50.8 + r * cell_h + spans[ref] / 2)
    return pos


def stub_vector(angle):
    """Sheet-space unit vector pointing away from the symbol body."""
    return (-math.cos(math.radians(angle)), math.sin(math.radians(angle)))


def emit_schematic(pinmap, symtrees):
    pos = layout(pinmap)
    net_of = {(r, p): n for n, nodes in NETS.items() for r, p in nodes}

    body = ["kicad_sch", ["version", 20251024], ["generator", S.Str("gen_kicad")],
            ["generator_version", S.Str("10.0")], ["uuid", S.Str(SHEET_UUID)],
            ["paper", S.Str("A2")]]

    libs = ["lib_symbols"]
    for lib_id in dict.fromkeys(v[0] for v in COMPONENTS.values()):
        tree = [x for x in symtrees[lib_id]]
        tree[1] = S.Str(lib_id)
        libs.append(tree)
    body.append(libs)

    for ref, (lib_id, value, fp, _desc) in COMPONENTS.items():
        X, Y = pos[ref]
        inst = ["symbol", ["lib_id", S.Str(lib_id)], ["at", X, Y, 0], ["unit", 1],
                ["exclude_from_sim", "no"], ["in_bom", "yes"], ["on_board", "yes"],
                ["dnp", "no"], ["uuid", uid("sym", ref)]]
        fields = [("Reference", ref, Y - 2.54, False),
                  ("Value", value, Y + 2.54, False),
                  ("Footprint", fp, Y + 5.08, True),
                  ("Datasheet", "", Y + 7.62, True),
                  ("Description", "", Y + 10.16, True)]
        for name, val, fy, hidden in fields:
            eff = ["effects", ["font", ["size", 1.27, 1.27]]]
            if hidden:
                eff.append(["hide", "yes"])
            inst.append(["property", S.Str(name), S.Str(val), ["at", X + 12.7, fy, 0], eff])
        inst.append(["instances", ["project", S.Str(PROJECT),
                     ["path", S.Str("/" + SHEET_UUID), ["reference", S.Str(ref)], ["unit", 1]]]])
        body.append(inst)

        for p in pinmap[lib_id]:
            key = (ref, p["number"])
            px, py = X + p["x"], Y - p["y"]
            if key in NO_CONNECT:
                body.append(["no_connect", ["at", px, py], ["uuid", uid("nc", ref, p["number"])]])
                continue
            if key not in net_of:
                continue
            dx, dy = stub_vector(p["angle"])
            ex, ey = px + dx * STUB, py + dy * STUB
            body.append(["wire", ["pts", ["xy", px, py], ["xy", ex, ey]],
                         ["stroke", ["width", 0], ["type", "default"]],
                         ["uuid", uid("wire", ref, p["number"])]])
            lang = {(1, 0): 0, (-1, 0): 180, (0, -1): 90, (0, 1): 270}[(round(dx), round(dy))]
            body.append(["label", S.Str(net_of[key]), ["at", ex, ey, lang],
                         ["effects", ["font", ["size", 1.27, 1.27]],
                          ["justify", "left", "bottom"]],
                         ["uuid", uid("lbl", ref, p["number"])]])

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
