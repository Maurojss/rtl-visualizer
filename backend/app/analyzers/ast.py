"""AST node definitions for the supported RTL subset (frozen dataclasses)."""

from __future__ import annotations

from dataclasses import dataclass, field


# --------------------------------------------------------------------------- #
# Expressions
# --------------------------------------------------------------------------- #
class Expr:
    line: int
    column: int


@dataclass(slots=True)
class Ref(Expr):
    name: str
    line: int = 0
    column: int = 0


@dataclass(slots=True)
class Number(Expr):
    raw: str
    line: int = 0
    column: int = 0


@dataclass(slots=True)
class Unary(Expr):
    op: str
    operand: Expr
    line: int = 0
    column: int = 0


@dataclass(slots=True)
class Binary(Expr):
    op: str
    left: Expr
    right: Expr
    line: int = 0
    column: int = 0


@dataclass(slots=True)
class Ternary(Expr):
    cond: Expr
    then: Expr
    otherwise: Expr
    line: int = 0
    column: int = 0


@dataclass(slots=True)
class Slice(Expr):
    target: Expr
    msb: Expr
    lsb: Expr | None = None
    part_select: bool = False
    descending: bool = False
    line: int = 0
    column: int = 0


@dataclass(slots=True)
class Concat(Expr):
    items: list[Expr]
    line: int = 0
    column: int = 0


@dataclass(slots=True)
class Repeat(Expr):
    count: Expr
    item: Expr
    line: int = 0
    column: int = 0


@dataclass(slots=True)
class Call(Expr):
    name: str
    args: list[Expr]
    line: int = 0
    column: int = 0


# --------------------------------------------------------------------------- #
# Statements
# --------------------------------------------------------------------------- #
@dataclass(slots=True)
class Assign:
    lhs: Expr
    rhs: Expr
    nonblocking: bool
    line: int = 0
    column: int = 0


@dataclass(slots=True)
class If:
    cond: Expr
    then: list["Stmt"]
    otherwise: list["Stmt"] | None
    line: int = 0
    column: int = 0


@dataclass(slots=True)
class CaseItem:
    labels: list[Expr] | None  # None == default
    body: list["Stmt"]


@dataclass(slots=True)
class Case:
    kind: str  # "case" | "casez" | "casex"
    subject: Expr
    items: list[CaseItem]
    line: int = 0
    column: int = 0


@dataclass(slots=True)
class Begin:
    stmts: list["Stmt"]
    line: int = 0
    column: int = 0


@dataclass(slots=True)
class Empty:
    line: int = 0
    column: int = 0


@dataclass(slots=True)
class For:
    """`for (int i = 0; i < N; i = i + 1)` inside an always block.

    Kept as a loop in the AST; elaboration unrolls it with constant bounds so
    that `q[i]` becomes a constant bit select. An unrollable loop is a
    diagnostic, never a silent single iteration.
    """

    var: str
    init: Expr
    cond: Expr
    step: Expr
    body: list["Stmt"]
    line: int = 0
    column: int = 0


Stmt = Assign | If | Case | Begin | Empty | For


# --------------------------------------------------------------------------- #
# Declarations
# --------------------------------------------------------------------------- #
@dataclass(slots=True)
class ParamDecl:
    name: str
    value: str
    line: int = 0


@dataclass(slots=True)
class PortDecl:
    name: str
    direction: str
    type_name: str
    packed_dims: list[tuple[Expr, Expr]] = field(default_factory=list)
    signed: bool = False
    line: int = 0


@dataclass(slots=True)
class SignalDecl:
    names: list[str]
    kind: str  # logic | reg | wire | bit | integer
    packed_dims: list[tuple[Expr, Expr]] = field(default_factory=list)
    signed: bool = False
    line: int = 0


@dataclass(slots=True)
class AlwaysBlock:
    kind: str  # always | always_ff | always_comb | always_latch
    edges: list[tuple[str, str]]  # (posedge|negedge|level, signal)
    body: list[Stmt]
    line: int = 0


@dataclass(slots=True)
class ContinuousAssign:
    lhs: Expr
    rhs: Expr
    line: int = 0


@dataclass(slots=True)
class InstanceDecl:
    module: str
    name: str
    connections: list[tuple[str | None, Expr | None]]
    line: int = 0


@dataclass(slots=True)
class GenFor:
    """`generate for` / module-scope `for (genvar i = ...)`.

    ``body`` is a synthetic module that collects the items inside the loop, so
    the item parser is reused instead of duplicated. Elaboration unrolls it and
    renames the generated instances with the loop value.
    """

    var: str
    init: Expr
    cond: Expr
    step: Expr
    body: "ModuleDecl"
    label: str | None = None
    line: int = 0


@dataclass(slots=True)
class ModuleDecl:
    name: str
    params: list[ParamDecl] = field(default_factory=list)
    ports: list[PortDecl] = field(default_factory=list)
    signals: list[SignalDecl] = field(default_factory=list)
    always: list[AlwaysBlock] = field(default_factory=list)
    assigns: list[ContinuousAssign] = field(default_factory=list)
    instances: list[InstanceDecl] = field(default_factory=list)
    generates: list[GenFor] = field(default_factory=list)
    constants: dict[str, str] = field(default_factory=dict)
    line: int = 0
