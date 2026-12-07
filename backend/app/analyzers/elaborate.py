"""Structural elaboration of the parsed RTL subset.

This module turns an AST into the tool-independent IR. It is *not* a synthesis
engine and it does not pretend to be one: it builds an RTL-level structural
view (registers + combinational operators + nets) and records exactly where
that view comes from. Anything the subset cannot represent becomes a
diagnostic instead of a guess.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from ..models.ir import (
    Component,
    Connection,
    Diagnostic,
    EnableInfo,
    Endpoint,
    FFType,
    Instance,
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
    SourceRef,
)
from . import ast as A

# --------------------------------------------------------------------------- #
# constant folding (parameters and ranges)
# --------------------------------------------------------------------------- #
def eval_const(expr: A.Expr, env: dict[str, int]) -> int | None:
    if isinstance(expr, A.Number):
        return _number_value(expr.raw)
    if isinstance(expr, A.Ref):
        return env.get(expr.name)
    if isinstance(expr, A.Unary):
        v = eval_const(expr.operand, env)
        if v is None:
            return None
        return {"-": -v, "~": ~v, "+": v, "!": int(not v)}.get(expr.op)
    if isinstance(expr, A.Binary):
        a = eval_const(expr.left, env)
        b = eval_const(expr.right, env)
        if a is None or b is None:
            return None
        try:
            return {
                "+": lambda: a + b, "-": lambda: a - b, "*": lambda: a * b,
                "/": lambda: a // b if b else 0, "%": lambda: a % b if b else 0,
                "<<": lambda: a << b, ">>": lambda: a >> b,
                "&": lambda: a & b, "|": lambda: a | b, "^": lambda: a ^ b,
            }[expr.op]()
        except (KeyError, ValueError):
            return None
    return None


def _number_value(raw: str) -> int | None:
    text = raw.replace("_", "")
    try:
        if "'" not in text:
            return int(text)
        _, _, base_digits = text.rpartition("'")
        if not base_digits:
            return None
        base_ch = base_digits[0].lower()
        digits = base_digits[1:]
        base = {"b": 2, "o": 8, "d": 10, "h": 16}[base_ch]
        return int(digits, base) if digits else 0
    except (KeyError, ValueError):
        return None


def number_width(raw: str) -> int:
    text = raw.replace("_", "")
    if "'" not in text:
        return 32
    size, _, _ = text.partition("'")
    if size:
        try:
            return max(1, int(size))
        except ValueError:
            return 32
    return 32


# --------------------------------------------------------------------------- #
@dataclass
class Net:
    name: str
    width: int
    driver: Endpoint | None = None
    source: SourceRef | None = None


@dataclass
class _Builder:
    module: Module
    file: str
    nets: dict[str, Net] = field(default_factory=dict)
    drivers: dict[str, Endpoint] = field(default_factory=dict)
    pending: list[tuple[Endpoint, str, str, int]] = field(default_factory=list)
    op_count: int = 0
    const_count: int = 0
    diagnostics: list[Diagnostic] = field(default_factory=list)
    instances_of: dict[str, str] = field(default_factory=dict)
    consts: dict[str, str] = field(default_factory=dict)

    # -- helpers ---------------------------------------------------------- #
    def diag(self, code: str, msg: str, line: int | None = None,
             severity: Severity = Severity.WARNING) -> None:
        self.diagnostics.append(
            Diagnostic(
                severity=severity, code=code, message=msg, file=self.file, line=line
            )
        )

    def add_component(self, comp: Component) -> Endpoint:
        self.module.components.append(comp)
        return Endpoint(component=comp.id, pin="y")

    def new_op(self, kind: str, pins: list[Pin], width: int, line: int,
               name: str | None = None, props: dict | None = None) -> str:
        self.op_count += 1
        cid = f"{self.module.name}.$op{self.op_count}"
        self.module.components.append(
            Component(
                id=cid,
                kind=kind,
                name=name or f"{kind}{self.op_count}",
                width=width,
                ports=pins,
                props=props or {},
                source=SourceRef(file=self.file, line=line),
            )
        )
        return cid

    def new_const(self, raw: str, width: int, line: int) -> str:
        self.const_count += 1
        cid = f"{self.module.name}.$const{self.const_count}"
        self.module.components.append(
            Component(
                id=cid,
                kind="const",
                name=raw,
                width=width,
                ports=[Pin(name="y", direction=PortDirection.OUTPUT, width=width)],
                props={"value": raw},
                source=SourceRef(file=self.file, line=line),
            )
        )
        return cid

    def net_width(self, name: str) -> int:
        net = self.nets.get(name)
        return net.width if net else 1

    # -- expression lowering ---------------------------------------------- #
    def lower(self, expr: A.Expr) -> Endpoint:
        """Return an endpoint that produces the value of ``expr``."""
        if isinstance(expr, A.Ref):
            if expr.name in self.consts:
                raw = self.consts[expr.name]
                cid = self.new_const(raw, number_width(raw), expr.line)
                return Endpoint(component=cid, pin="y")
            if expr.name in self.nets:
                return Endpoint(component=f"net:{expr.name}", pin="y")
            self.diag("SV2002", f"signal '{expr.name}' is used but never declared",
                      expr.line)
            self.nets[expr.name] = Net(name=expr.name, width=1)
            return Endpoint(component=f"net:{expr.name}", pin="y")

        if isinstance(expr, A.Number):
            width = number_width(expr.raw)
            cid = self.new_const(expr.raw, width, expr.line)
            return Endpoint(component=cid, pin="y")

        if isinstance(expr, A.Ternary):
            cond = self.lower(expr.cond)
            a = self.lower(expr.then)
            b = self.lower(expr.otherwise)
            width = max(self._ep_width(a), self._ep_width(b))
            cid = self.new_op(
                "mux",
                [
                    Pin(name="sel", direction=PortDirection.INPUT, width=1),
                    Pin(name="a", direction=PortDirection.INPUT, width=width),
                    Pin(name="b", direction=PortDirection.INPUT, width=width),
                    Pin(name="y", direction=PortDirection.OUTPUT, width=width),
                ],
                width,
                expr.line,
                name="mux",
            )
            self.pending += [
                (cond, cid, "sel", 1),
                (a, cid, "a", self._ep_width(a)),
                (b, cid, "b", self._ep_width(b)),
            ]
            return Endpoint(component=cid, pin="y")

        if isinstance(expr, A.Unary):
            ident = {"~": "not", "!": "lnot", "-": "neg", "&": "reduce_and",
                     "|": "reduce_or", "^": "reduce_xor"}
            kind = ident.get(expr.op)
            if kind is None:
                self.diag("SV2004", f"unary operator '{expr.op}' is not supported",
                          expr.line, Severity.ERROR)
                return self._error_sink(expr.line)
            operand = self.lower(expr.operand)
            width = 1 if kind.startswith("reduce") or kind == "lnot" else self._ep_width(operand)
            cid = self.new_op(
                kind,
                [
                    Pin(name="a", direction=PortDirection.INPUT,
                        width=self._ep_width(operand)),
                    Pin(name="y", direction=PortDirection.OUTPUT, width=width),
                ],
                width,
                expr.line,
            )
            self.pending.append((operand, cid, "a", self._ep_width(operand)))
            return Endpoint(component=cid, pin="y")

        if isinstance(expr, A.Binary):
            mapping = {
                "+": "add", "-": "sub", "*": "mul", "/": "div", "%": "mod",
                "&": "and", "|": "or", "^": "xor", "~^": "xnor", "^~": "xnor",
                "&&": "land", "||": "lor",
                "==": "eq", "!=": "ne", "===": "eq", "!==": "ne",
                "<": "lt", "<=": "le", ">": "gt", ">=": "ge",
                "<<": "shl", ">>": "shr", "<<<": "shl", ">>>": "shr",
            }
            kind = mapping.get(expr.op)
            if kind is None:
                self.diag("SV2004", f"binary operator '{expr.op}' is not supported",
                          expr.line, Severity.ERROR)
                return self._error_sink(expr.line)
            left = self.lower(expr.left)
            right = self.lower(expr.right)
            lw, rw = self._ep_width(left), self._ep_width(right)
            width = 1 if kind in ("eq", "ne", "lt", "le", "gt", "ge",
                                  "land", "lor") else max(lw, rw)
            cid = self.new_op(
                kind,
                [
                    Pin(name="a", direction=PortDirection.INPUT, width=lw),
                    Pin(name="b", direction=PortDirection.INPUT, width=rw),
                    Pin(name="y", direction=PortDirection.OUTPUT, width=width),
                ],
                width,
                expr.line,
                name=kind,
                props={"op": expr.op},
            )
            self.pending += [(left, cid, "a", lw), (right, cid, "b", rw)]
            return Endpoint(component=cid, pin="y")

        if isinstance(expr, A.Concat):
            parts = [self.lower(i) for i in expr.items]
            width = sum(self._ep_width(p) for p in parts) or 1
            pins = [
                Pin(name=f"in{i}", direction=PortDirection.INPUT,
                    width=self._ep_width(p))
                for i, p in enumerate(parts)
            ] + [Pin(name="y", direction=PortDirection.OUTPUT, width=width)]
            cid = self.new_op("concat", pins, width, expr.line)
            for i, p in enumerate(parts):
                self.pending.append((p, cid, f"in{i}", self._ep_width(p)))
            return Endpoint(component=cid, pin="y")

        if isinstance(expr, A.Repeat):
            count = eval_const(expr.count, {}) or 1
            inner = self.lower(expr.item)
            iw = self._ep_width(inner)
            replications = max(1, min(count, 64))
            pins = [
                Pin(name=f"in{i}", direction=PortDirection.INPUT, width=iw)
                for i in range(replications)
            ] + [Pin(name="y", direction=PortDirection.OUTPUT, width=iw * replications)]
            cid = self.new_op("concat", pins, iw * replications, expr.line)
            for i in range(replications):
                self.pending.append((inner, cid, f"in{i}", iw))
            return Endpoint(component=cid, pin="y")

        if isinstance(expr, A.Slice):
            target = self.lower(expr.target)
            tw = self._ep_width(target)
            if expr.lsb is None:
                width = 1
            else:
                msb = eval_const(expr.msb, {})
                lsb = eval_const(expr.lsb, {})
                width = abs((msb or 0) - (lsb or 0)) + 1 if expr.part_select is False else (lsb or 1)
            width = max(1, min(width, tw))
            cid = self.new_op(
                "slice",
                [
                    Pin(name="a", direction=PortDirection.INPUT, width=tw),
                    Pin(name="y", direction=PortDirection.OUTPUT, width=width),
                ],
                width,
                expr.line,
                props={"msb": _text(expr.msb), "lsb": _text(expr.lsb)},
            )
            self.pending.append((target, cid, "a", tw))
            return Endpoint(component=cid, pin="y")

        if isinstance(expr, A.Call):
            self.diag("SV2004", f"function call '{expr.name}' is not supported", expr.line,
                      Severity.ERROR)
            return self._error_sink(expr.line)

        self.diag("SV2004", "unsupported expression", getattr(expr, "line", None),
                  Severity.ERROR)
        return self._error_sink(getattr(expr, "line", 0))

    def _error_sink(self, line: int) -> Endpoint:
        cid = self.new_const("'x", 1, line)
        return Endpoint(component=cid, pin="y")

    def _ep_width(self, ep: Endpoint) -> int:
        if ep.component.startswith("net:"):
            return self.net_width(ep.component[4:])
        for comp in self.module.components:
            if comp.id == ep.component:
                return comp.width
        return 1


def _text(expr: A.Expr | None) -> str:
    if expr is None:
        return ""
    if isinstance(expr, A.Number):
        return expr.raw
    if isinstance(expr, A.Ref):
        return expr.name
    return "expr"


# --------------------------------------------------------------------------- #
# sequential analysis
# --------------------------------------------------------------------------- #
def _signal_of(expr: A.Expr) -> str | None:
    if isinstance(expr, A.Ref):
        return expr.name
    if isinstance(expr, A.Slice):
        return _signal_of(expr.target)
    if isinstance(expr, A.Unary) and expr.op in ("!", "~"):
        return _signal_of(expr.operand)
    return None


def _polarity(expr: A.Expr, signal: str) -> str:
    if isinstance(expr, A.Unary) and expr.op in ("!", "~"):
        return "negative"
    return "positive"


def _is_const(expr: A.Expr) -> bool:
    return isinstance(expr, A.Number)


def _strip_reset(stmts: list[A.Stmt], reset_signal: str) -> list[A.Stmt]:
    """Remove the top-level reset branch, keeping the operating path."""
    result: list[A.Stmt] = []
    for stmt in stmts:
        if isinstance(stmt, A.If) and _signal_of(stmt.cond) == reset_signal:
            if stmt.otherwise is not None:
                result.extend(stmt.otherwise)
            continue
        if isinstance(stmt, A.Begin):
            result.append(A.Begin(stmts=_strip_reset(stmt.stmts, reset_signal),
                                  line=stmt.line))
            continue
        result.append(stmt)
    return result


def _build_value(target: str, stmts: list[A.Stmt], line: int) -> A.Expr | None:
    """Compose the RHS for ``target`` through nested if/else (mux/feedback).

    ``value`` holds the most recent unconditional/last-wins value; a missing
    branch falls back to it, and to the register itself when there is none
    (that is exactly the hold/enable behaviour of a clocked block).
    """
    value: A.Expr | None = None
    for stmt in stmts:
        if isinstance(stmt, A.Assign) and _signal_of(stmt.lhs) == target:
            value = stmt.rhs
        elif isinstance(stmt, A.Begin):
            inner = _build_value(target, stmt.stmts, line)
            if inner is not None:
                value = inner
        elif isinstance(stmt, A.If):
            then_val = _build_value(target, stmt.then, line)
            else_val = (
                _build_value(target, stmt.otherwise, line)
                if stmt.otherwise is not None
                else None
            )
            base = value if value is not None else A.Ref(name=target, line=line)
            if then_val is not None and else_val is not None:
                value = A.Ternary(cond=stmt.cond, then=then_val,
                                  otherwise=else_val, line=line)
            elif then_val is not None:
                value = A.Ternary(cond=stmt.cond, then=then_val,
                                  otherwise=base, line=line)
            elif else_val is not None:
                value = A.Ternary(cond=stmt.cond, then=base,
                                  otherwise=else_val, line=line)
        elif isinstance(stmt, A.Case):
            base = value if value is not None else A.Ref(name=target, line=line)
            chain: A.Expr = base
            for item in reversed(stmt.items):
                arm = _build_value(target, item.body, line)
                if arm is None:
                    continue
                if item.labels is None:
                    chain = arm
                else:
                    cond = A.Binary(op="==", left=stmt.subject,
                                    right=item.labels[0], line=line)
                    chain = A.Ternary(cond=cond, then=arm, otherwise=chain,
                                      line=line)
            value = chain
    return value


# --------------------------------------------------------------------------- #
def elaborate_module(decl: A.ModuleDecl, file: str,
                     known_modules: set[str],
                     known_ports: dict[str, dict[str, tuple[str, int]]] | None = None
                     ) -> Module:
    known_ports = known_ports or {}
    module = Module(name=decl.name, source=SourceRef(file=file, line=decl.line))

    # constants
    env: dict[str, int] = {}
    for p in decl.params:
        module.parameters[p.name] = p.value
        val = eval_const(_parse_const_text(p.value), env)
        if val is not None:
            env[p.name] = val

    def width_of(dims: list[tuple[A.Expr, A.Expr]]) -> int:
        if not dims:
            return 1
        msb, lsb = dims[0]
        m = eval_const(msb, env)
        l = eval_const(lsb, env)
        if m is None or l is None:
            return 1
        return abs(m - l) + 1

    # ports
    seen_ports: set[str] = set()
    for p in decl.ports:
        if p.name in seen_ports:
            continue
        seen_ports.add(p.name)
        module.ports.append(
            Port(
                name=p.name,
                direction=PortDirection(p.direction),
                width=width_of(p.packed_dims),
                signed=p.signed,
                type_name=p.type_name,
                source=SourceRef(file=file, line=p.line),
            )
        )

    # signals
    declared: dict[str, Signal] = {}
    for p in module.ports:
        sig = Signal(
            id=f"{decl.name}.{p.name}", name=p.name, kind=SignalKind.PORT,
            width=p.width, signed=p.signed, source=p.source,
        )
        declared[p.name] = sig
        module.signals.append(sig)

    for s in decl.signals:
        w = width_of(s.packed_dims)
        kind = SignalKind.WIRE
        if s.kind in ("logic", "reg", "bit", "integer"):
            kind = SignalKind.LOGIC if s.kind == "logic" else SignalKind.REG
        for name in s.names:
            if name in declared:
                continue
            sig = Signal(
                id=f"{decl.name}.{name}", name=name, kind=kind, width=w,
                signed=s.signed,
                packed_dims=[(m, l) for m, l in _const_dims(s.packed_dims, env)],
                source=SourceRef(file=file, line=s.line),
            )
            declared[name] = sig
            module.signals.append(sig)

    b = _Builder(module=module, file=file)
    b.consts = dict(decl.constants)
    for sig in module.signals:
        b.nets[sig.name] = Net(name=sig.name, width=sig.width, source=sig.source)

    # ------------------------------------------------------------------ #
    # registers
    # ------------------------------------------------------------------ #
    register_targets: dict[str, Register] = {}

    for block in decl.always:
        lhs_names: list[str] = []
        for stmt in _walk_assigns(block.body):
            name = _signal_of(stmt.lhs)
            if name and name not in lhs_names:
                lhs_names.append(name)
        if not lhs_names:
            continue

        clock_signal = None
        clock_edge = None
        reset_signal = None
        if block.kind in ("always", "always_ff") and block.edges:
            edge_sigs = [s for e, s in block.edges if e in ("posedge", "negedge")]
            if not edge_sigs:
                b.diag("SV2010", "always block has no edge event; treated as "
                       "combinational", block.line)
            else:
                clock_signal = edge_sigs[0]
                clock_edge = next(e for e, s in block.edges if s == clock_signal)
                if len(edge_sigs) > 1:
                    reset_signal = edge_sigs[1]
        elif block.kind in ("always_comb", "always_latch"):
            clock_signal = None

        # detect latch: combinational block with conditional assignment
        latch_targets: set[str] = set()
        if block.kind in ("always_comb", "always_latch"):
            for name in lhs_names:
                if not _assigned_unconditionally(block.body, name):
                    latch_targets.add(name)

        for target in lhs_names:
            if target in register_targets:
                b.diag("SV2015",
                       f"'{target}' is driven by more than one always block",
                       block.line)
                continue
            width = declared[target].width if target in declared else 1
            if target not in declared:
                b.diag("SV2005", f"'{target}' is assigned but not declared", block.line)
                declared[target] = Signal(
                    id=f"{decl.name}.{target}", name=target,
                    kind=SignalKind.IMPLICIT, width=1,
                    source=SourceRef(file=file, line=block.line),
                )
                module.signals.append(declared[target])
                b.nets[target] = Net(name=target, width=1)

            # ---- reset classification ---------------------------------- #
            reset: ResetInfo | None = None
            reset_value: str | None = None
            operating: list[A.Stmt] = block.body

            if reset_signal is not None:
                if _has_top_reset(block.body, reset_signal):
                    value = _reset_value(block.body, target)
                    polarity = _reset_polarity_in(block.body, reset_signal)
                    reset = ResetInfo(
                        signal=reset_signal, type=ResetType.ASYNC,
                        polarity=polarity, value=value,
                    )
                    reset_value = value
                    operating = _strip_reset(block.body, reset_signal)

            if reset is None and block.kind in ("always", "always_ff") and clock_signal:
                sync = _sync_reset(block.body, target)
                if sync is not None:
                    sig_name, polarity, value = sync
                    reset = ResetInfo(
                        signal=sig_name, type=ResetType.SYNC,
                        polarity=polarity, value=value,
                    )
                    reset_value = value
                    operating = _strip_reset(block.body, sig_name)

            value_expr = _build_value(target, operating, block.line)
            if value_expr is None:
                b.diag("SV2011",
                       f"no operating value found for '{target}' after reset removal",
                       block.line)
                continue

            # A purely combinational block does not create storage. Only the
            # targets that are not assigned on every path become latches.
            if block.kind in ("always_comb", "always_latch") and target not in latch_targets:
                ep = b.lower(value_expr)
                if target in b.drivers:
                    b.diag("SV2003", f"'{target}' has multiple drivers", block.line)
                b.drivers[target] = ep
                continue

            enable: EnableInfo | None = None
            update_condition: str | None = None
            en_sig = _single_guard(operating, target)
            if en_sig is not None:
                enable = EnableInfo(signal=en_sig, polarity="positive")
                update_condition = f"if ({en_sig})"

            ff = FFType.DFF
            if target in latch_targets:
                ff = FFType.LATCH
            elif reset is not None and reset.type is ResetType.ASYNC:
                ff = FFType.DFFR
            elif reset is not None:
                ff = FFType.SDFF
            elif enable is not None:
                ff = FFType.DFFE

            reg = Register(
                id=f"{decl.name}.{target}",
                module=decl.name,
                name=target,
                width=width,
                ff_type=ff,
                clock=clock_signal,
                clock_edge=clock_edge,  # type: ignore[arg-type]
                reset=reset,
                enable=enable,
                update_condition=update_condition,
                source=SourceRef(file=file, line=block.line),
            )
            register_targets[target] = reg
            module.registers.append(reg)

            if ff is FFType.LATCH:
                b.diag("SV2006",
                       f"latch inferred for '{target}' (incomplete assignment)",
                       block.line)

            # ---- components -------------------------------------------- #
            pins = [
                Pin(name="D", direction=PortDirection.INPUT, width=width),
                Pin(name="Q", direction=PortDirection.OUTPUT, width=width),
            ]
            if clock_signal:
                pins.append(Pin(name="CLK", direction=PortDirection.INPUT, width=1))
            if reset is not None:
                pins.append(Pin(name="RST", direction=PortDirection.INPUT, width=1))
            if enable is not None:
                pins.append(Pin(name="EN", direction=PortDirection.INPUT, width=1))

            comp = Component(
                id=reg.id, kind="register", name=target, width=width, ports=pins,
                props={
                    "ff_type": ff.value,
                    "clock_edge": clock_edge or "level",
                    "reset": reset.model_dump() if reset else None,
                    "enable": enable.model_dump() if enable else None,
                    "reset_value": reset_value,
                },
                source=SourceRef(file=file, line=block.line),
            )
            module.components.append(comp)
            b.drivers[target] = Endpoint(component=reg.id, pin="Q")

            d_val = b.lower(value_expr)
            b.pending.append((d_val, reg.id, "D", width))
            if clock_signal:
                b.pending.append((Endpoint(component=f"net:{clock_signal}", pin="y"), reg.id, "CLK", 1))
            if reset is not None:
                b.pending.append((Endpoint(component=f"net:{reset.signal}", pin="y"), reg.id, "RST", 1))
            if enable is not None:
                b.pending.append((Endpoint(component=f"net:{enable.signal}", pin="y"), reg.id, "EN", 1))

    # ------------------------------------------------------------------ #
    # continuous assignments
    # ------------------------------------------------------------------ #
    for assign in decl.assigns:
        lhs_name = _signal_of(assign.lhs)
        if lhs_name is None:
            b.diag("SV2012", "unsupported assignment target", assign.line)
            continue
        if lhs_name in b.drivers:
            b.diag("SV2003", f"'{lhs_name}' has multiple drivers", assign.line,
                   Severity.WARNING)
        ep = b.lower(assign.rhs)
        if ep.component.startswith("net:"):
            src_net = ep.component[4:]
            driver = b.nets.get(src_net)
            b.drivers[lhs_name] = (
                Endpoint(component=f"net:{src_net}", pin="y")
            )
        else:
            b.drivers[lhs_name] = ep
        b.nets.setdefault(lhs_name, Net(name=lhs_name, width=b.net_width(lhs_name)))

    # ------------------------------------------------------------------ #
    # ports as components
    # ------------------------------------------------------------------ #
    for p in module.ports:
        if p.direction is PortDirection.INPUT:
            cid = f"{decl.name}.$in.{p.name}"
            module.components.append(
                Component(
                    id=cid, kind="input", name=p.name, width=p.width,
                    ports=[
                        Pin(name="out", direction=PortDirection.OUTPUT, width=p.width)
                    ],
                    props={"type": p.type_name, "signed": p.signed},
                    source=p.source,
                )
            )
            if p.name not in b.drivers:
                b.drivers[p.name] = Endpoint(component=cid, pin="out")
        elif p.direction is PortDirection.OUTPUT:
            module.components.append(
                Component(
                    id=f"{decl.name}.$out.{p.name}", kind="output", name=p.name,
                    width=p.width,
                    ports=[Pin(name="in", direction=PortDirection.INPUT, width=p.width)],
                    props={"type": p.type_name, "signed": p.signed},
                    source=p.source,
                )
            )

    # ------------------------------------------------------------------ #
    # instances
    # ------------------------------------------------------------------ #
    for inst in decl.instances:
        inst_id = f"{decl.name}.$inst.{inst.name}"
        if inst.module not in known_modules:
            b.diag("SV2001",
                   f"module '{inst.module}' instantiated as '{inst.name}' was not "
                   f"found in the submitted files", inst.line, Severity.ERROR)
        port_info = known_ports.get(inst.module, {})
        pins: list[Pin] = []
        for i, (pin, _expr) in enumerate(inst.connections):
            pname = pin or f"pos{i}"
            direction, width = port_info.get(pname, ("input", 1))
            pins.append(
                Pin(name=pname, direction=PortDirection(direction), width=width)
            )
        module.instances.append(
            Instance(
                id=inst_id,
                module=inst.module,
                name=inst.name,
                port_map={
                    (pin or f"pos{i}"): (_text(expr) if expr else "")
                    for i, (pin, expr) in enumerate(inst.connections)
                },
            )
        )
        module.components.append(
            Component(
                id=inst_id, kind="instance", name=inst.name, width=1, ports=pins,
                props={"module": inst.module},
                source=SourceRef(file=file, line=inst.line),
            )
        )
        # drive the local nets attached to output pins of the submodule
        for i, (pin, expr) in enumerate(inst.connections):
            if expr is None:
                continue
            pname = pin or f"pos{i}"
            direction, width = port_info.get(pname, ("input", 1))
            net_name = _signal_of(expr)
            if not net_name:
                b.diag("SV2016",
                       f"instance '{inst.name}' port '{pname}' is connected to a "
                       "non-net expression; only simple nets are supported",
                       inst.line)
                continue
            if direction == "output":
                b.drivers[net_name] = Endpoint(component=inst_id, pin=pname)
            elif direction == "inout":
                b.diag("SV2017",
                       f"instance '{inst.name}' uses inout port '{pname}', which is "
                       "not supported", inst.line)
            else:
                b.pending.append((Endpoint(component=f"net:{net_name}", pin="y"), inst_id, pname, width))

    # ------------------------------------------------------------------ #
    # resolve nets into connections
    # ------------------------------------------------------------------ #
    resolved: list[Connection] = []
    conn_count = 0

    def driver_endpoint(net_name: str) -> Endpoint | None:
        seen: set[str] = set()
        name = net_name
        while True:
            if name in seen:
                return None
            seen.add(name)
            ep = b.drivers.get(name)
            if ep is None:
                return None
            if not ep.component.startswith("net:"):
                return ep
            name = ep.component[4:]

    for src_ep, dst_id, dst_pin, width in b.pending:
        if src_ep.component.startswith("net:"):
            net_name = src_ep.component[4:]
            ep = driver_endpoint(net_name)
            if ep is None:
                b.diag("SV2013", f"signal '{net_name}' is read but never driven")
                continue
        else:
            net_name = dst_pin
            ep = src_ep
        conn_count += 1
        resolved.append(
            Connection(
                id=f"{decl.name}.$c{conn_count}",
                src=ep, dst=Endpoint(component=dst_id, pin=dst_pin),
                net=net_name, width=max(1, width),
            )
        )

    # output ports: connect their net driver to the output component
    for p in module.ports:
        if p.direction is not PortDirection.OUTPUT:
            continue
        ep = driver_endpoint(p.name)
        if ep is None:
            b.diag("SV2014", f"output '{p.name}' is never driven", None,
                   Severity.ERROR)
            continue
        conn_count += 1
        resolved.append(
            Connection(
                id=f"{decl.name}.$c{conn_count}",
                src=ep, dst=Endpoint(component=f"{decl.name}.$out.{p.name}", pin="in"),
                net=p.name, width=p.width,
            )
        )

    module.connections = resolved
    module.diagnostics = b.diagnostics
    return module


# --------------------------------------------------------------------------- #
# small helpers
# --------------------------------------------------------------------------- #
def _walk_assigns(stmts: list[A.Stmt]):
    for stmt in stmts:
        if isinstance(stmt, A.Assign):
            yield stmt
        elif isinstance(stmt, A.Begin):
            yield from _walk_assigns(stmt.stmts)
        elif isinstance(stmt, A.If):
            yield from _walk_assigns(stmt.then)
            if stmt.otherwise is not None:
                yield from _walk_assigns(stmt.otherwise)
        elif isinstance(stmt, A.Case):
            for item in stmt.items:
                yield from _walk_assigns(item.body)


def _has_top_reset(stmts: list[A.Stmt], reset: str) -> bool:
    for stmt in stmts:
        if isinstance(stmt, A.If) and _signal_of(stmt.cond) == reset:
            return True
        if isinstance(stmt, A.Begin) and _has_top_reset(stmt.stmts, reset):
            return True
    return False


def _reset_polarity_in(stmts: list[A.Stmt], reset: str) -> str:
    for stmt in stmts:
        if isinstance(stmt, A.If) and _signal_of(stmt.cond) == reset:
            return _polarity(stmt.cond, reset)
        if isinstance(stmt, A.Begin):
            pol = _reset_polarity_in(stmt.stmts, reset)
            if pol:
                return pol
    return "positive"


def _reset_value(stmts: list[A.Stmt], target: str) -> str | None:
    for stmt in stmts:
        if isinstance(stmt, A.If) and isinstance(stmt.then, list):
            for inner in stmt.then:
                if isinstance(inner, A.Assign) and _signal_of(inner.lhs) == target:
                    if isinstance(inner.rhs, A.Number):
                        return inner.rhs.raw
            nested = _reset_value(stmt.then, target)
            if nested:
                return nested
        if isinstance(stmt, A.Begin):
            nested = _reset_value(stmt.stmts, target)
            if nested:
                return nested
    return None


def _sync_reset(stmts: list[A.Stmt], target: str) -> tuple[str, str, str | None] | None:
    """Detect `if (rst) q <= const; else q <= d;` inside a clocked block."""
    for stmt in stmts:
        if not isinstance(stmt, A.If) or stmt.otherwise is None:
            continue
        sig = _signal_of(stmt.cond)
        if sig is None:
            continue
        then_assigns = list(_walk_assigns(stmt.then))
        if not then_assigns:
            continue
        if all(_signal_of(a.lhs) == target and _is_const(a.rhs) for a in then_assigns):
            value = next(
                (a.rhs.raw for a in then_assigns if isinstance(a.rhs, A.Number)), None
            )
            return sig, _polarity(stmt.cond, sig), value
        if isinstance(stmt.then, list):
            nested = _sync_reset(stmt.then, target)
            if nested:
                return nested
    return None


def _single_guard(stmts: list[A.Stmt], target: str) -> str | None:
    """`if (en) q <= d;` with no else arm => enable."""
    if len(stmts) == 1 and isinstance(stmts[0], A.If):
        stmt = stmts[0]
        if stmt.otherwise is None:
            sig = _signal_of(stmt.cond)
            if sig and not _is_const(stmt.cond):
                return sig
    return None


def _assigned_unconditionally(stmts: list[A.Stmt], target: str) -> bool:
    return any(
        isinstance(s, A.Assign) and _signal_of(s.lhs) == target for s in stmts
    )


def module_port_widths(decl: A.ModuleDecl) -> dict[str, tuple[str, int]]:
    """Port directions and widths of a module declaration, for instantiations."""
    env: dict[str, int] = {}
    for p in decl.params:
        val = eval_const(_parse_const_text(p.value), env)
        if val is not None:
            env[p.name] = val
    out: dict[str, tuple[str, int]] = {}
    for p in decl.ports:
        width = 1
        if p.packed_dims:
            msb, lsb = p.packed_dims[0]
            m = eval_const(msb, env)
            l = eval_const(lsb, env)
            if m is not None and l is not None:
                width = abs(m - l) + 1
        out[p.name] = (p.direction, width)
    return out


def _const_dims(dims, env):
    out = []
    for msb, lsb in dims:
        out.append((eval_const(msb, env) or 0, eval_const(lsb, env) or 0))
    return out


def _parse_const_text(text: str) -> A.Expr:
    # parameter values were stored as text; re-parse the tiny subset needed
    from .lexer import tokenize

    toks = tokenize(text)
    p = _MiniExpr(toks)
    return p.expr()


class _MiniExpr:
    def __init__(self, toks) -> None:
        self.toks = toks
        self.i = 0

    def cur(self):
        return self.toks[self.i]

    def expr(self) -> A.Expr:
        left = self.term()
        while self.cur().value in ("+", "-"):
            op = self.cur().value
            self.i += 1
            right = self.term()
            left = A.Binary(op=op, left=left, right=right)
        return left

    def term(self) -> A.Expr:
        left = self.atom()
        while self.cur().value in ("*", "/", "%", "<<", ">>"):
            op = self.cur().value
            self.i += 1
            right = self.atom()
            left = A.Binary(op=op, left=left, right=right)
        return left

    def atom(self) -> A.Expr:
        tok = self.cur()
        if tok.kind.value == "NUMBER":
            self.i += 1
            return A.Number(raw=tok.value)
        if tok.value == "(":
            self.i += 1
            inner = self.expr()
            if self.cur().value == ")":
                self.i += 1
            return inner
        if tok.value in ("-", "+"):
            self.i += 1
            return A.Unary(op=tok.value, operand=self.atom())
        self.i += 1
        return A.Ref(name=tok.value)
