"""Value Change Dump (VCD) reader.

Only what the desk needs: the header, the variable table with scopes, and the
value changes per signal. Values are kept as binary strings with ``x``/``z``
preserved, because hiding an unknown as a zero would be a lie about the
simulation.

The parser is line based on purpose. A VCD from Icarus for a few hundred
nanoseconds is tiny; the size is capped before parsing (see ``runner``), so a
malicious or runaway dump never reaches this code.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

_TIMESCALE = re.compile(r"(\d+)\s*([fpnum]?s)")
_SCALE_NS = {
    "fs": 1e-6,
    "ps": 1e-3,
    "ns": 1.0,
    "us": 1e3,
    "ms": 1e6,
    "s": 1e9,
}


@dataclass
class VcdVar:
    id: str
    scope: str
    name: str
    width: int


@dataclass
class ParsedVcd:
    timescale_ns: float = 1.0
    signals: dict[str, list[tuple[int, str]]] = field(default_factory=dict)
    variables: list[VcdVar] = field(default_factory=list)

    def changes(self, path: str) -> list[tuple[int, str]]:
        return self.signals.get(path, [])


def _pad(bits: str, width: int) -> str:
    if len(bits) == width:
        return bits
    if len(bits) > width:
        return bits[-width:]
    fill = "0" if all(c in "01" for c in bits) else bits[0]
    return fill * (width - len(bits)) + bits


def parse(text: str) -> ParsedVcd:
    result = ParsedVcd()
    scopes: list[str] = []
    # One identifier can name several variables: alias nets (the testbench
    # clock and the DUT clock port, for instance) share an id in a VCD. Every
    # alias must receive the trace, otherwise a lookup by path silently misses.
    vars_by_id: dict[str, list[VcdVar]] = {}
    timescale_ns = 1.0
    time = 0
    lines = text.splitlines()
    index = 0

    while index < len(lines):
        line = lines[index].strip()
        index += 1
        if not line:
            continue

        if line.startswith("$"):
            keyword = line.split()[0]
            if keyword == "$timescale":
                buffer = line
                while "$end" not in buffer and index < len(lines):
                    buffer += " " + lines[index].strip()
                    index += 1
                match = _TIMESCALE.search(buffer.replace("$timescale", ""))
                if match:
                    timescale_ns = int(match.group(1)) * _SCALE_NS[match.group(2)]
            elif keyword == "$scope":
                parts = line.split()
                if len(parts) >= 3:
                    scopes.append(parts[2])
            elif keyword == "$upscope":
                if scopes:
                    scopes.pop()
            elif keyword == "$var":
                parts = line.split()
                if len(parts) >= 5:
                    try:
                        width = int(parts[2])
                    except ValueError:
                        continue
                    var = VcdVar(
                        id=parts[3],
                        scope=".".join(scopes),
                        name=parts[4],
                        width=width,
                    )
                    vars_by_id.setdefault(var.id, []).append(var)
                    result.variables.append(var)
            continue

        if line.startswith("#"):
            try:
                time = int(line[1:])
            except ValueError:
                continue
            continue

        head = line[0]
        if head in "bB":
            bits, _, identifier = line[1:].partition(" ")
            _record(result, vars_by_id, identifier, bits, time, timescale_ns)
        elif head in "01xXzZ":
            _record(result, vars_by_id, line[1:], head.lower(), time, timescale_ns)
        # real values (r) are ignored: the desk models digital signals only.

    result.timescale_ns = timescale_ns
    return result


def _record(
    result: ParsedVcd,
    vars_by_id: dict[str, list[VcdVar]],
    identifier: str,
    bits: str,
    time: int,
    timescale_ns: float,
) -> None:
    stamp = int(round(time * timescale_ns))
    for var in vars_by_id.get(identifier, ()):
        path = f"{var.scope}.{var.name}" if var.scope else var.name
        value = _pad(bits.lower(), var.width)
        trace = result.signals.setdefault(path, [])
        if trace and trace[-1][0] == stamp:
            trace[-1] = (stamp, value)
        elif not trace or trace[-1][1] != value:
            trace.append((stamp, value))


def rising_edges(changes: list[tuple[int, str]]) -> list[int]:
    """Return the timestamps where a 1-bit signal goes from non-1 to 1."""
    edges: list[int] = []
    previous = "0"
    for stamp, value in changes:
        if value == "1" and previous != "1":
            edges.append(stamp)
        previous = value
    return edges


def value_at(changes: list[tuple[int, str]], stamp: int) -> str | None:
    """Value of a signal at ``stamp`` (last change at or before it)."""
    value: str | None = None
    for change_time, change_value in changes:
        if change_time > stamp:
            break
        value = change_value
    return value


def as_hex(bits: str) -> str | None:
    if any(c not in "01" for c in bits):
        return None
    digits = max(1, (len(bits) + 3) // 4)
    return f"{int(bits, 2):0{digits}x}"
