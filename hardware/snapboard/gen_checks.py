"""Generate a meter check list for a hand-built board, from circuit.py.

    python3 hardware/snapboard/gen_checks.py

The board is wired by hand, so nothing upstream of this file has seen it. The
netlist is still the source of truth, and a netlist is exactly a statement
about which points must beep and which must not - so the check list writes
itself rather than being remembered.

Run it with the dev board OUT of its sockets. That matters: J1 pin 14 and J2
pin 14 are both GND and are joined inside the module, so with the module
seated they will read continuous whether or not the BOARD joins them. Testing
with it out is the only way to find a ground that is held together by the
part you intend to unplug.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
from circuit import COMPONENTS, NETS

HERE = Path(__file__).parent

# Parts that circuit.py carries but THIS hand-built board deliberately does
# not. circuit.py is shared with the PCB, which still fits them, so the
# omission belongs here rather than in the netlist.
#
# A part listed here drops out of every check below. That matters more than it
# looks: a check list that asks for a beep from an empty pair of holes teaches
# you to shrug off a failing check, and the next failure you shrug off will be
# a real one.
#
# Empty since 2026-11-28, and worth keeping rather than deleting: C2 was the
# only entry, and the right answer turned out to be removing it from
# circuit.py instead, so the PCB stops fitting a part that never helped. The
# hook stays for the next time the two boards legitimately differ.
NOT_FITTED = {}

# Two-terminal parts that sit BETWEEN nets, so a continuity test across them
# reads the part rather than a short. Resistance is what proves it is fitted
# and the right value - the single most common hand-build fault is the right
# part in the wrong place.
SPANS = []
for ref, (_lib, value, _fp, desc) in COMPONENTS.items():
    if ref in NOT_FITTED:
        continue
    pins = {}
    for net, nodes in NETS.items():
        for r, p in nodes:
            if r == ref:
                pins[p] = net
    if len(pins) == 2 and ref[0] in "RC":
        a, b = (pins[k] for k in sorted(pins))
        SPANS.append((ref, value, a, b, desc))


def main():
    out = ["# Meter checks before this board gets power",
           "",
           "Generated from `hardware/circuit.py` by `gen_checks.py`. Do not edit by",
           "hand - correct the circuit and regenerate.",
           "",
           "**Dev board OUT of its sockets for all of it.** Its internal connections",
           "will mask a board fault otherwise - see the note at the top of the",
           "generator.",
           ""]

    if NOT_FITTED:
        out += ["**Not fitted on this board**, so absent from every check",
                "below:", ""]
        out += [f"- `{ref}` — {why}" for ref, why in NOT_FITTED.items()]
        out.append("")

    out += ["## 1. Continuity: these must beep",
           "",
           "Probe the first point, then each of the others in turn.",
           ""]

    for net, nodes in NETS.items():
        pts = [f"`{r}.{p}`" for r, p in nodes if r not in NOT_FITTED]
        if len(pts) < 2:
            continue
        out += [f"**{net}** — anchor on {pts[0]}, then:", ""]
        out += [f"- [ ] {p}" for p in pts[1:]]
        out.append("")

    out += ["## 2. Isolation: these must NOT beep", "",
            "Any pair that beeps here is a solder bridge or a group carrying two",
            "nets. Check every pair - a short between two signals is as bad as a",
            "short across the rails, and less obvious.",
            ""]
    names = list(NETS)
    for i, a in enumerate(names):
        for b in names[i + 1:]:
            note = ""
            span = [s for s in SPANS if {s[2], s[3]} == {a, b}]
            if span:
                note = (f" — reads **{span[0][1]}** through `{span[0][0]}`, "
                        f"not open and not a short")
            out.append(f"- [ ] `{a}` to `{b}`{note}")
    out.append("")

    out += ["## 3. Resistance: these prove the right part is in the right place",
            "",
            "Four of these resistors look identical and two values are in play.",
            "Swapping a 1k and a 100R leaves a board that powers up, passes every",
            "continuity test above, and senses the door wrongly.",
            ""]
    for ref, value, a, b, desc in SPANS:
        out.append(f"- [ ] `{a}` to `{b}` reads **{value}** ({ref} — {desc})")
    out.append("")

    out += ["## 4. Before J3 goes near the opener", "",
            "The drive is a bare NPN now, so there is no opto and no coil",
            "between this board and the opener. Nothing here is optional.",
            "",
            "- [ ] `Q1_BASE` to `GND` reads **10k** - R2 fitted, base held off",
            "- [ ] `TRIGGER` to `Q1_BASE` reads **1k** - R1 fitted",
            "- [ ] Q1's lead order confirmed by diode test, not by assuming",
            "      E-B-C. Red probe on the base forward-conducts to both other",
            "      leads; of those two the HIGHER reading is the emitter",
            "- [ ] `WALL_SW` to `GND` reads open with the board unpowered. An",
            "      NPN off is open both ways, so a reading here means Q1 is in",
            "      backwards or its collector is bridged to ground",
            "- [ ] Powered and idle, `WALL_SW` to `GND` is open. Watch it while",
            "      you reset the board, press EN, and flash new firmware -",
            "      every one of those floats GPIO26 before firmware claims it,",
            "      and R2 is the only thing holding the door shut",
            "- [ ] Only then connect `WALL+` and `WALL-`. Not `COM`, not",
            "      `+24VDC` - they are the accessory supply and are not part of",
            "      this interface",
            ""]

    path = HERE / "BUILD-CHECKS.md"
    path.write_text("\n".join(out))
    pairs = len(names) * (len(names) - 1) // 2
    # Count what the list actually asks for, not what the netlist holds - the
    # two differ by NOT_FITTED, and a summary that disagrees with the body is
    # how a check list quietly stops being trusted.
    fitted = [[n for n in nodes if n[0] not in NOT_FITTED]
              for nodes in NETS.values()]
    cont = sum(len(n) - 1 for n in fitted if len(n) > 1)
    print(f"{path.name}: {cont} continuity, {pairs} isolation, "
          f"{len(SPANS)} resistance checks")


if __name__ == "__main__":
    main()
