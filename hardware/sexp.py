"""S-expression reader/writer for KiCad files, plus symbol lookup.

Quoted strings are tagged with Str so the tree round-trips: KiCad cares about
the difference between the bare token `yes` and the string `"yes"`.
"""

from pathlib import Path

KICAD = Path("/Applications/KiCad/KiCad.app/Contents/SharedSupport")
SYMBOLS = KICAD / "symbols"
FOOTPRINTS = KICAD / "footprints"


class Str(str):
    """A token that was quoted in the source and must be quoted on output."""


def parse(text):
    stack, cur, buf, in_str, esc = [], [], [], False, False

    def flush():
        nonlocal buf
        if buf:
            tok = "".join(buf)
            buf = []
            try:
                cur.append(float(tok) if ("." in tok or tok.lstrip("-").isdigit()) else tok)
            except ValueError:
                cur.append(tok)

    for ch in text:
        if in_str:
            if esc:
                buf.append(ch); esc = False
            elif ch == "\\":
                esc = True
            elif ch == '"':
                cur.append(Str("".join(buf))); buf = []; in_str = False
            else:
                buf.append(ch)
        elif ch == '"':
            flush(); in_str = True; buf = []
        elif ch == "(":
            flush(); stack.append(cur); cur = []
        elif ch == ")":
            flush(); done = cur; cur = stack.pop(); cur.append(done)
        elif ch in " \t\r\n":
            flush()
        else:
            buf.append(ch)
    flush()
    return cur


def _atom(v):
    if isinstance(v, Str):
        return '"' + v.replace("\\", "\\\\").replace('"', '\\"') + '"'
    if isinstance(v, float):
        return str(int(v)) if v == int(v) else f"{v:g}"
    return str(v)


def dumps(node, indent=0):
    pad = "\t" * indent
    if not isinstance(node, list):
        return pad + _atom(node)
    head = node[0] if node else ""
    simple = all(not isinstance(c, list) for c in node[1:])
    if simple:
        return pad + "(" + " ".join(_atom(c) for c in node) + ")"
    rest = list(node[1:])
    lead = []
    while rest and not isinstance(rest[0], list):
        lead.append(_atom(rest.pop(0)))
    parts = [pad + "(" + " ".join([_atom(head)] + lead)]
    for c in rest:
        parts.append(dumps(c, indent + 1) if isinstance(c, list)
                     else "\t" * (indent + 1) + _atom(c))
    parts.append(pad + ")")
    return "\n".join(parts)


def find(node, tag):
    return [c for c in node if isinstance(c, list) and c and c[0] == tag]


def one(node, tag):
    hits = find(node, tag)
    return hits[0] if hits else None


_libcache = {}


def load_lib(name):
    if name not in _libcache:
        _libcache[name] = parse((SYMBOLS / f"{name}.kicad_sym").read_text())[0]
    return _libcache[name]


def raw_symbol(libname, symname):
    for sym in find(load_lib(libname), "symbol"):
        if str(sym[1]) == symname:
            return sym
    raise KeyError(f"{libname}:{symname} not found")


def resolve(libname, symname):
    """Return (symbol_tree, pins). Follows `extends` the way KiCad does:
    the derived symbol's properties over the base symbol's body and pins."""
    sym = raw_symbol(libname, symname)
    ext = one(sym, "extends")
    if ext is None:
        return sym, _pins(sym)

    base_name = str(ext[1])
    base = raw_symbol(libname, base_name)
    merged = [sym[0], sym[1]]
    for c in base[2:]:  # base[1] is the base's own name atom - skip it
        if not isinstance(c, list):
            continue
        if c[0] in ("property", "extends", "symbol"):
            continue
        merged.append(c)
    merged += find(sym, "property")
    for unit in find(base, "symbol"):
        clone = [x for x in unit]
        clone[1] = Str(str(unit[1]).replace(base_name, symname, 1))
        merged.append(clone)
    return merged, _pins(merged)


def _pins(sym):
    out = []
    for p in find(sym, "pin"):
        at, num, nm, ln = one(p, "at"), one(p, "number"), one(p, "name"), one(p, "length")
        out.append({"number": str(num[1]), "name": str(nm[1]) if nm else "",
                    "x": float(at[1]), "y": float(at[2]),
                    "angle": float(at[3]) if len(at) > 3 else 0.0,
                    "length": float(ln[1]) if ln else 2.54})
    for child in find(sym, "symbol"):
        out += _pins(child)
    return out
