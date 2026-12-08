"""Convert a Yosys JSON netlist into the project IR.

The result carries ``provenance="synthesis"`` on every entity, so the UI can
show it next to the RTL view without mixing the two. The conversion is
deliberately conservative:

- cell types that map to an operator we already know become that operator;
- anything else becomes a generic ``cell`` block with its real pins, never a
  guessed gate;
- bit-level connectivity is preserved; when a whole port comes from one driver
  the connection is aggregated, otherwise it is split per bit.

Nothing here invents structure: every component and connection comes from a
cell or a port that Yosys actually emitted.
"""

from __future__ import annotations

import re
from collections import OrderedDict

from ..models.ir import (
    Component,
    Connection,
    Diagnostic,
    EnableInfo,
    Endpoint,
    FFType,
    Module,
    Pin,
    Port,
    PortDirection,
    Register,
    ResetInfo,
    ResetType,
    Severity,
    Signal,
    SignalKind,
)

# Yosys cell type -> IR kind. Operators keep the pin names the UI already knows.
_OPERATOR_KINDS: dict[str, str] = {
    "$add": "add", "$sub": "sub", "$mul": "mul", "$div": "div", "$mod": "mod",
    "$neg": "neg", "$not": "not", "$logic_not": "lnot",
    "$and": "and", "$or": "or", "$xor": "xor", "$xnor": "xnor",
    "$logic_and": "land", "$logic_or": "lor",
    "$reduce_and": "reduce_and", "$reduce_or": "reduce_or",
    "$reduce_xor": "reduce_xor", "$reduce_bool": "reduce_or",
    "$eq": "eq", "$ne": "ne", "$eqx": "eq", "$nex": "ne",
    "$lt": "lt", "$le": "le", "$gt": "gt", "$ge": "ge",
    "$shl": "shl", "$shr": "shr", "$sshl": "shl", "$sshr": "shr",
    "$shift": "shl", "$shiftx": "shr",
    "$mux": "mux", "$pmux": "pmux", "$bwmux": "mux",
}

_UNARY_KINDS = {
    "neg", "not", "lnot", "reduce_and", "reduce_or", "reduce_xor",
}

# Cells whose behaviour is real but outside the subset we render symbolically.
_GENERIC_ONLY = {
    "$mem", "$memrd", "$memrd_v2", "$memwr", "$memwr_v2", "$meminit",
    "$meminit_v2", "$assert", "$assume", "$cover", "$live", "$fair",
    "$print", "$check", "$anyseq", "$anyconst", "$initstate", "$ff", "$sr",
}

_FF_CELLS = {
    "$dff", "$dffe", "$adff", "$adffe", "$sdff", "$sdffe", "$sdffce",
    "$dffsr", "$dlatch", "$adlatch",
}

_PIN_ALIASES = {"A": "a", "B": "b", "Y": "y", "S": "sel"}

_UNSAFE = re.compile(r"[^A-Za-z0-9_]+")
_RANGE_SUFFIX = re.compile(r"\[\d+(?::\d+)?\]$")


def _param_int(cell: dict, name: str, default: int = 0) -> int:
    """Yosys stores parameters as decimal or binary strings."""
    raw = (cell.get("parameters") or {}).get(name)
    if isinstance(raw, int):
        return raw
    if not isinstance(raw, str) or not raw:
        return default
    # Yosys writes integer parameters as bit strings ("000...1000"), not as
    # decimal text. Reading them as base 10 silently turns a width of 8 into
    # 10**28, so the bit-string interpretation comes first.
    if set(raw) <= {"0", "1"}:
        try:
            return int(raw, 2)
        except ValueError:
            return default
    try:
        return int(raw, 10)
    except ValueError:
        return default


def _clean_net_name(name: str) -> str:
    """``$0\\count[3:0]`` -> ``count``; leave real names untouched."""
    cleaned = name.lstrip("\\")
    cleaned = re.sub(r"^\$\d+\\", "", cleaned)
    cleaned = _RANGE_SUFFIX.sub("", cleaned)
    return cleaned


def _sanitize(name: str) -> str:
    cleaned = _UNSAFE.sub("_", name).strip("_")
    return cleaned or "cell"


def _bit_names(data: dict) -> dict[int, str]:
    """Prefer visible names over internal ``$...`` ones."""
    names: dict[int, str] = {}
    for raw_name, info in (data.get("netnames") or {}).items():
        clean = _clean_net_name(raw_name)
        hidden = info.get("hide_name") == 1 or clean.startswith("$")
        for bit in info.get("bits") or []:
            if not isinstance(bit, int):
                continue
            current = names.get(bit)
            if current is None or (current.startswith("$") and not hidden):
                names[bit] = clean
    return names


def _is_const(bit) -> bool:
    return isinstance(bit, str)


def _const_text(bits: list) -> str:
    text = "".join(str(b) for b in bits)
    return f"{len(text)}'b{text}"


MAX_NETLIST_CELLS = 3000


def to_modules(netlist: dict) -> tuple[list[Module], list[Diagnostic]]:
    """Convert every module in a Yosys netlist. Never raises on odd cells."""
    raw_modules = netlist.get("modules") or {}
    diagnostics: list[Diagnostic] = []
    modules: list[Module] = []

    total_cells = sum(len((m or {}).get("cells") or {}) for m in raw_modules.values())
    if total_cells > MAX_NETLIST_CELLS:
        diagnostics.append(
            Diagnostic(
                severity=Severity.WARNING,
                code="SV1202",
                message=(
                    f"the synthesized netlist has {total_cells} cells, above the "
                    f"{MAX_NETLIST_CELLS}-cell rendering limit; statistics are "
                    "still reported, but the netlist view was not built"
                ),
            )
        )
        return [], diagnostics
    for name, data in raw_modules.items():
        try:
            modules.append(_one_module(name, data, raw_modules, diagnostics))
        except Exception as exc:  # a single bad module must not kill the report
            diagnostics.append(
                Diagnostic(
                    severity=Severity.WARNING,
                    code="SV1200",
                    message=(
                        f"netlist module {name!r} could not be rendered: {exc}. "
                        "The synthesis statistics are still valid."
                    ),
                )
            )
    return modules, diagnostics


def _one_module(
    name: str, data: dict, all_modules: dict, diagnostics: list[Diagnostic]
) -> Module:
    bit_names = _bit_names(data)
    components: list[Component] = []
    registers: list[Register] = []
    instances: list = []
    pending: list[tuple[str, str, list]] = []  # (component id, pin, bits)
    drivers: dict[int, tuple[str, str]] = {}
    consts: dict[tuple, str] = {}
    used_ids: set[str] = set()

    def unique_id(candidate: str) -> str:
        base = candidate
        index = 2
        while candidate in used_ids:
            candidate = f"{base}_{index}"
            index += 1
        used_ids.add(candidate)
        return candidate

    # --- ports -------------------------------------------------------------
    ports: list[Port] = []
    for port_name, info in (data.get("ports") or {}).items():
        bits = info.get("bits") or []
        direction = info.get("direction", "input")
        try:
            port_dir = PortDirection(direction)
        except ValueError:
            port_dir = PortDirection.INOUT
        width = max(1, len(bits))
        ports.append(
            Port(name=port_name, direction=port_dir, width=width,
                 type_name="netlist")
        )
        if port_dir in (PortDirection.INPUT, PortDirection.INOUT):
            comp_id = unique_id(f"{name}.$in.{port_name}")
            components.append(
                Component(
                    id=comp_id, kind="input", name=port_name, width=width,
                    ports=[Pin(name="out", direction=PortDirection.OUTPUT, width=width)],
                    provenance="synthesis",
                )
            )
            for bit in bits:
                if isinstance(bit, int):
                    drivers[bit] = (comp_id, "out")
        if port_dir in (PortDirection.OUTPUT, PortDirection.INOUT):
            comp_id = unique_id(f"{name}.$out.{port_name}")
            components.append(
                Component(
                    id=comp_id, kind="output", name=port_name, width=width,
                    ports=[Pin(name="in", direction=PortDirection.INPUT, width=width)],
                    provenance="synthesis",
                )
            )

    # --- cells -------------------------------------------------------------
    cells = data.get("cells") or {}
    for index, (cell_name, cell) in enumerate(cells.items()):
        cell_type = str(cell.get("type", ""))
        connections = cell.get("connections") or {}
        width = max(1, _param_int(cell, "WIDTH", _cell_width(cell, connections)))

        if cell_type in _FF_CELLS or cell_type.startswith("$_DFF") or cell_type.startswith("$_SDFF") or cell_type.startswith("$_DLATCH"):
            comp = _register_component(
                name, cell_name, index, cell, cell_type, width, connections,
                bit_names, unique_id, registers, used_ids,
            )
            components.append(comp)
            for pin_name in ("Q", "y"):
                if pin_name in connections:
                    for bit in connections[pin_name]:
                        if isinstance(bit, int):
                            drivers[bit] = (comp.id, "Q")
            for input_pin in ("D", "CLK", "ARST", "SRST", "EN", "RST"):
                if input_pin in connections:
                    pending.append((comp.id, input_pin, connections[input_pin]))
            continue

        if cell_type in all_modules and cell_type != name:
            comp = _instance_component(
                name, cell_name, cell_type, width, connections, all_modules,
                bit_names, unique_id,
            )
            components.append(comp)
            for pin_name, pin_dir in (cell.get("port_directions") or {}).items():
                bits = connections.get(pin_name) or []
                if pin_dir == "output":
                    for bit in bits:
                        if isinstance(bit, int):
                            drivers[bit] = (comp.id, pin_name)
                else:
                    pending.append((comp.id, pin_name, bits))
            continue

        kind = _OPERATOR_KINDS.get(cell_type)
        if kind is None:
            if cell_type in _GENERIC_ONLY:
                diagnostics.append(
                    Diagnostic(
                        severity=Severity.WARNING,
                        code="SV1201",
                        message=(
                            f"cell {cell_type!r} is shown as a generic block; it "
                            "is outside the RTL subset this project renders "
                            "symbolically. Connectivity is preserved."
                        ),
                        file=None,
                    )
                )
            kind = "cell"

        pins, input_map, output_map = _operator_pins(kind, cell, connections)
        comp = Component(
            id=unique_id(f"{name}.$cell{index}"),
            kind=kind,
            name=_cell_label(cell_type, cell_name, index),
            width=width,
            ports=pins,
            props={"cell_type": cell_type},
            provenance="synthesis",
        )
        components.append(comp)

        for pin_name, bits in input_map:
            pending.append((comp.id, pin_name, bits))
        for pin_name, bits in output_map:
            for bit in bits:
                if isinstance(bit, int):
                    drivers[bit] = (comp.id, pin_name)

    # --- connections -------------------------------------------------------
    connections: list[Connection] = []
    counter = 0

    def add_connection(src: Endpoint, dst: Endpoint, bits: list) -> None:
        nonlocal counter
        counter += 1
        net = bit_names.get(bits[0]) if bits and isinstance(bits[0], int) else None
        connections.append(
            Connection(
                id=f"{name}.$net{counter}",
                src=src,
                dst=dst,
                net=net or f"{dst.component.split('.')[-1]}.{dst.pin}",
                width=max(1, len(bits)),
            )
        )

    def resolve(component_id: str, pin: str, bits: list) -> None:
        group: list = []
        for bit in bits:
            if _is_const(bit):
                key = (str(bit),)
                if key not in consts:
                    cid = unique_id(f"{name}.$const{len(consts)}")
                    consts[key] = cid
                    components.append(
                        Component(
                            id=cid, kind="const", name=_const_text([bit]),
                            width=1,
                            ports=[Pin(name="out", direction=PortDirection.OUTPUT, width=1)],
                            props={"value": _const_text([bit])},
                            provenance="synthesis",
                        )
                    )
                driver = (consts[key], "out")
            else:
                driver = drivers.get(bit)  # type: ignore[arg-type]
            if driver is None:
                continue
            if group and group[-1][0] == driver:
                group[-1][1].append(bit)
            else:
                group.append((driver, [bit]))
        for (comp, src_pin), group_bits in group:
            add_connection(Endpoint(component=comp, pin=src_pin),
                           Endpoint(component=component_id, pin=pin), group_bits)

    for component_id, pin, bits in pending:
        resolve(component_id, pin, bits)

    # module outputs
    for port_name, info in (data.get("ports") or {}).items():
        bits = info.get("bits") or []
        if info.get("direction") not in ("output", "inout"):
            continue
        out_id = f"{name}.$out.{port_name}"
        if out_id not in used_ids:
            continue
        resolve(out_id, "in", bits)

    # --- signals -----------------------------------------------------------
    signals: list[Signal] = []
    for raw_name, info in (data.get("netnames") or {}).items():
        bits = info.get("bits") or []
        clean = _clean_net_name(raw_name)
        if not bits:
            continue
        signals.append(
            Signal(
                id=f"{name}.{clean}",
                name=clean,
                kind=SignalKind.WIRE,
                width=max(1, len(bits)),
            )
        )

    return Module(
        name=name,
        ports=ports,
        signals=signals,
        registers=registers,
        components=components,
        connections=connections,
        instances=instances,
        diagnostics=[],
    )


def _cell_width(cell: dict, connections: dict) -> int:
    for pin in ("Y", "Q", "D", "A"):
        bits = connections.get(pin)
        if isinstance(bits, list) and bits:
            return len(bits)
    return 1


def _cell_label(cell_type: str, cell_name: str, index: int) -> str:
    short = cell_type.lstrip("$")
    cleaned = _sanitize(cell_name)
    # Yosys names internal cells after the source path
    # ("add_work_src_src0_sv_11_2"); that leaks the sandbox path and reads
    # badly, so those fall back to a short type+index label.
    if cleaned and not cleaned.startswith("cell") and "work_src" not in cleaned:
        return cleaned
    return f"{short}_{index}"


def _operator_pins(
    kind: str, cell: dict, connections: dict
) -> tuple[list[Pin], list[tuple[str, list]], list[tuple[str, list]]]:
    """Return (pins, input bindings, output bindings) using UI pin names."""
    input_bindings: list[tuple[str, list]] = []
    output_bindings: list[tuple[str, list]] = []
    pins: list[Pin] = []

    def add(pin: str, direction: PortDirection, bits: list) -> None:
        pins.append(
            Pin(name=pin, direction=direction, width=max(1, len(bits)))
        )

    if kind == "mux" or kind == "pmux":
        # Yosys $mux: Y = S ? B : A ; our mux: y = sel ? a : b
        mapping = [("sel", "S"), ("a", "B"), ("b", "A")]
        if kind == "pmux":
            mapping = [("sel", "S"), ("a", "B"), ("b", "A")]
    elif kind in _UNARY_KINDS:
        mapping = [("a", "A")]
    else:
        mapping = [("a", "A"), ("b", "B")]

    for our_pin, yosys_pin in mapping:
        bits = connections.get(yosys_pin) or []
        if not bits:
            continue
        add(our_pin, PortDirection.INPUT, bits)
        input_bindings.append((our_pin, bits))

    out_bits = connections.get("Y") or connections.get("Q") or []
    if out_bits:
        add("y", PortDirection.OUTPUT, out_bits)
        output_bindings.append(("y", out_bits))

    # A generic cell keeps every pin Yosys declared, even if we do not know it.
    if kind == "cell":
        known = {p.name for p in pins}
        for pin_name, direction in (cell.get("port_directions") or {}).items():
            mapped = _PIN_ALIASES.get(pin_name, pin_name.lower())
            if mapped in known:
                continue
            bits = connections.get(pin_name) or []
            if not bits:
                continue
            pin_dir = (
                PortDirection.OUTPUT if direction == "output" else PortDirection.INPUT
            )
            add(mapped, pin_dir, bits)
            if pin_dir == PortDirection.OUTPUT:
                output_bindings.append((mapped, bits))
            else:
                input_bindings.append((mapped, bits))

    return pins, input_bindings, output_bindings


def _register_component(
    module: str,
    cell_name: str,
    index: int,
    cell: dict,
    cell_type: str,
    width: int,
    connections: dict,
    bit_names: dict[int, str],
    unique_id,
    registers: list[Register],
    used_ids: set[str],
) -> Component:
    q_bits = connections.get("Q") or connections.get("y") or []
    label = None
    if q_bits and isinstance(q_bits[0], int):
        label = bit_names.get(q_bits[0])
    comp_id = unique_id(f"{module}.{_sanitize(label or cell_name or f'ff{index}')}")
    name = label or _sanitize(cell_name or f"ff{index}")

    ports = [Pin(name="Q", direction=PortDirection.OUTPUT, width=width)]
    if "D" in connections:
        ports.append(Pin(name="D", direction=PortDirection.INPUT, width=width))
    if "CLK" in connections:
        ports.append(Pin(name="CLK", direction=PortDirection.INPUT, width=1))
    for reset_pin in ("ARST", "SRST", "RST"):
        if reset_pin in connections:
            ports.append(Pin(name=reset_pin, direction=PortDirection.INPUT, width=1))
    if "EN" in connections:
        ports.append(Pin(name="EN", direction=PortDirection.INPUT, width=1))

    upper = cell_type.upper()
    if "DLATCH" in upper:
        ff_type = FFType.LATCH
    elif "ADFF" in upper or "DFF" in upper and "ARST" in connections:
        ff_type = FFType.DFFR
    elif "SDFF" in upper or "SRST" in connections:
        ff_type = FFType.SDFF
    elif "DFFE" in upper or "EN" in connections:
        ff_type = FFType.DFFE
    else:
        ff_type = FFType.DFF

    clock_bit = (connections.get("CLK") or [None])[0]
    clock = bit_names.get(clock_bit) if isinstance(clock_bit, int) else None
    edge = "posedge" if _param_int(cell, "CLK_POLARITY", 1) else "negedge"

    reset = None
    for pin_name, reset_type in (("ARST", ResetType.ASYNC), ("SRST", ResetType.SYNC)):
        bits = connections.get(pin_name)
        if not bits:
            continue
        bit = bits[0]
        signal = bit_names.get(bit) if isinstance(bit, int) else None
        polarity = "positive" if _param_int(cell, f"{pin_name}_POLARITY", 1) else "negative"
        raw_value = (cell.get("parameters") or {}).get(f"{pin_name}_VALUE")
        value = None
        if isinstance(raw_value, str) and raw_value and set(raw_value) <= {"0", "1"}:
            value = f"{len(raw_value)}'b{raw_value}"
        reset = ResetInfo(
            signal=signal or "reset", type=reset_type,
            polarity=polarity, value=value,
        )
        break

    enable = None
    if "EN" in connections:
        bit = connections["EN"][0]
        signal = bit_names.get(bit) if isinstance(bit, int) else None
        polarity = "positive" if _param_int(cell, "EN_POLARITY", 1) else "negative"
        enable = EnableInfo(signal=signal or "enable", polarity=polarity)

    registers.append(
        Register(
            id=comp_id,
            module=module,
            name=name,
            width=width,
            ff_type=ff_type,
            clock=clock,
            clock_edge=edge,
            reset=reset,
            enable=enable,
            provenance="synthesis",
        )
    )

    return Component(
        id=comp_id,
        kind="register",
        name=name,
        width=width,
        ports=ports,
        props={"cell_type": cell_type, "ff_type": ff_type.value},
        provenance="synthesis",
    )


def _instance_component(
    module: str,
    cell_name: str,
    module_type: str,
    width: int,
    connections: dict,
    all_modules: dict,
    bit_names: dict[int, str],
    unique_id,
) -> Component:
    sub = all_modules.get(module_type) or {}
    sub_ports = sub.get("ports") or {}
    pins: list[Pin] = []
    for port_name, info in sub_ports.items():
        try:
            direction = PortDirection(info.get("direction", "input"))
        except ValueError:
            direction = PortDirection.INOUT
        pins.append(
            Pin(
                name=port_name,
                direction=direction,
                width=max(1, len(info.get("bits") or [])),
            )
        )
    label = _sanitize(cell_name)
    return Component(
        id=unique_id(f"{module}.{label}"),
        kind="instance",
        name=label,
        width=width,
        ports=pins,
        props={"cell_type": module_type, "submodule": module_type},
        provenance="synthesis",
    )
