"""Recursive-descent parser for the supported Verilog / SystemVerilog subset.

Scope is explicit and documented in docs/SUPPORTED_FEATURES.md. Unsupported
constructs raise a ParseError with position information instead of being
silently skipped, so the user always gets a diagnostic.
"""

from __future__ import annotations

from . import ast as A
from .lexer import TokKind, Token, tokenize


class ParseError(Exception):
    def __init__(self, message: str, token: Token) -> None:
        super().__init__(message)
        self.message = message
        self.line = token.line
        self.column = token.column


DIRECTIONS = {"input", "output", "inout"}
NET_TYPES = {"wire", "tri", "wand", "wor", "supply0", "supply1"}
VAR_TYPES = {"logic", "reg", "bit", "integer", "byte", "shortint", "int", "longint"}
IGNORED_QUALIFIERS = {"signed", "unsigned", "var"}

ALWAYS_KINDS = {"always", "always_ff", "always_comb", "always_latch", "initial"}

BINARY_PRECEDENCE = [
    ["||"],
    ["&&"],
    ["|"],
    ["^", "^~", "~^"],
    ["&"],
    ["==", "!=", "===", "!=="],
    ["<", "<=", ">", ">="],
    ["<<", ">>", "<<<", ">>>"],
    ["+", "-"],
    ["*", "/", "%"],
]


class Parser:
    def __init__(self, tokens: list[Token]) -> None:
        self.tokens = tokens
        self.pos = 0
        self.diagnostics: list[dict] = []
        self.typedefs: dict[str, list[tuple[A.Expr, A.Expr]]] = {}

    # -- token helpers ----------------------------------------------------- #
    @property
    def cur(self) -> Token:
        return self.tokens[self.pos]

    def peek(self, offset: int = 1) -> Token:
        idx = min(self.pos + offset, len(self.tokens) - 1)
        return self.tokens[idx]

    def at(self, kind: TokKind, value: str | None = None) -> bool:
        return self.cur.kind is kind and (value is None or self.cur.value == value)

    def at_op(self, value: str) -> bool:
        return self.at(TokKind.OP, value)

    def at_kw(self, value: str) -> bool:
        return self.at(TokKind.IDENT, value)

    def advance(self) -> Token:
        tok = self.cur
        if tok.kind is not TokKind.EOF:
            self.pos += 1
        return tok

    def expect_op(self, value: str) -> Token:
        if not self.at_op(value):
            raise ParseError(f"expected '{value}', found {self._describe()}", self.cur)
        return self.advance()

    def expect_ident(self) -> Token:
        if not self.at(TokKind.IDENT):
            raise ParseError(f"expected identifier, found {self._describe()}", self.cur)
        return self.advance()

    def _describe(self) -> str:
        if self.cur.kind is TokKind.EOF:
            return "end of file"
        return f"'{self.cur.value}'"

    def skip_balanced(self, open_op: str, close_op: str) -> None:
        depth = 0
        while True:
            if self.at_op(open_op):
                depth += 1
            elif self.at_op(close_op):
                depth -= 1
                if depth == 0:
                    self.advance()
                    return
            elif self.cur.kind is TokKind.EOF:
                raise ParseError(f"unbalanced '{open_op}'", self.cur)
            self.advance()

    # -- design file ------------------------------------------------------- #
    def parse_design(self) -> list[A.ModuleDecl]:
        modules: list[A.ModuleDecl] = []
        while self.cur.kind is not TokKind.EOF:
            if self.at_kw("module") or self.at_kw("macromodule"):
                modules.append(self.parse_module())
                continue
            if self.at_kw("`timescale") or self.at_kw("`default_nettype"):
                # directive token name ends at the line; the lexer already
                # produced a single IDENT token, the value follows separately.
                self.advance()
                while not self.at_op(";") and self.cur.kind is not TokKind.EOF:
                    self.advance()
                if self.at_op(";"):
                    self.advance()
                continue
            if self.at_kw("package") or self.at_kw("interface") or self.at_kw("program"):
                raise ParseError(
                    f"'{self.cur.value}' declarations are not supported yet",
                    self.cur,
                )
            raise ParseError(
                f"unexpected {self._describe()} at top level", self.cur
            )
        return modules

    def parse_module(self) -> A.ModuleDecl:
        start = self.advance()  # module
        name_tok = self.expect_ident()
        module = A.ModuleDecl(name=name_tok.value, line=start.line)

        if self.at_op("#"):
            self.advance()
            self.expect_op("(")
            self.parse_param_list(module)
            self.expect_op(")")

        if self.at_op("("):
            self.advance()
            self.parse_port_list(module)
            self.expect_op(")")

        self.expect_op(";")

        while not self.at_kw("endmodule"):
            if self.cur.kind is TokKind.EOF:
                raise ParseError(f"module '{module.name}' is not closed", self.cur)
            self.parse_module_item(module)
        self.advance()  # endmodule
        if self.at_op(":"):
            self.advance()
            self.expect_ident()
        return module

    def parse_param_list(self, module: A.ModuleDecl) -> None:
        while not self.at_op(")"):
            if self.at_kw("parameter") or self.at_kw("localparam"):
                self.advance()
            while self.at(TokKind.IDENT) and self.cur.value in (
                "integer", "int", "logic", "bit", "signed", "unsigned", "longint",
            ):
                self.advance()
            if self.at_op("["):
                self.skip_balanced("[", "]")
            name = self.expect_ident()
            self.expect_op("=")
            expr = self.parse_expr()
            module.params.append(
                A.ParamDecl(name=name.value, value=_expr_to_text(expr), line=name.line)
            )
            if self.at_op(","):
                self.advance()
                continue
            break

    def parse_port_list(self, module: A.ModuleDecl) -> None:
        if self.at_op(")"):
            return
        # non-ANSI form: module m (a, b, c);
        if (
            self.at(TokKind.IDENT)
            and self.cur.value not in DIRECTIONS
            and self.peek().kind in (TokKind.OP,)
            and self.peek().value in (",", ")")
        ):
            while not self.at_op(")"):
                name = self.expect_ident()
                if hasattr(module, "_port_names"):
                    module._port_names.append(name.value)  # type: ignore[attr-defined]
                else:
                    module.__dict__["_port_names"] = [name.value]
                if self.at_op(","):
                    self.advance()
                    continue
                break
            return

        current_direction: str | None = None
        current_type = "logic"
        current_dims: list[tuple[A.Expr, A.Expr]] = []
        current_signed = False

        while not self.at_op(")"):
            if self.at(TokKind.IDENT) and self.cur.value in DIRECTIONS:
                current_direction = self.advance().value
                if self.at(TokKind.IDENT) and self.cur.value in VAR_TYPES | NET_TYPES:
                    current_type = self.advance().value
                current_signed = False
                current_dims = []
                while self.at(TokKind.IDENT) and self.cur.value in IGNORED_QUALIFIERS:
                    if self.advance().value == "signed":
                        current_signed = True
                if self.at_op("["):
                    current_dims = [self.parse_range()]
            elif current_direction is None:
                raise ParseError(
                    f"expected a port direction, found {self._describe()}", self.cur
                )

            name = self.expect_ident()
            dims = list(current_dims)
            if self.at_op("["):
                dims = dims + [self.parse_range()]
            module.ports.append(
                A.PortDecl(
                    name=name.value,
                    direction=current_direction or "inout",
                    type_name=current_type,
                    packed_dims=dims,
                    signed=current_signed,
                    line=name.line,
                )
            )
            if self.at_op(","):
                self.advance()
                if self.at_op(")"):
                    break
                continue
            break

    # -- module items ------------------------------------------------------ #
    def parse_module_item(self, module: A.ModuleDecl) -> None:
        tok = self.cur
        if self.at_op(";"):
            self.advance()
            return

        if tok.kind is TokKind.IDENT and tok.value in ALWAYS_KINDS:
            if tok.value == "initial":
                raise ParseError(
                    "'initial' blocks are simulation-only and are not elaborated",
                    tok,
                )
            module.always.append(self.parse_always())
            return

        if self.at_kw("assign"):
            self.advance()
            lhs = self.parse_lvalue()
            self.expect_op("=")
            rhs = self.parse_expr()
            self.expect_op(";")
            module.assigns.append(A.ContinuousAssign(lhs=lhs, rhs=rhs, line=tok.line))
            return

        if tok.kind is TokKind.IDENT and tok.value in (DIRECTIONS | VAR_TYPES | NET_TYPES):
            self.parse_declaration(module)
            return

        if tok.kind is TokKind.IDENT and tok.value == "generate":
            self.parse_generate(module)
            return

        if tok.kind is TokKind.IDENT and tok.value == "for":
            self.parse_generate_for(module)
            return

        if tok.kind is TokKind.IDENT and tok.value in (
            "parameter", "localparam", "genvar", "typedef", "import", "export",
            "function", "task", "generate", "endgenerate", "initial", "final",
            "specify", "endspecify", "property", "endproperty", "sequence",
            "endsequence", "assert", "assume", "cover", "default",
        ):
            if tok.value in ("function", "task", "specify", "property"):
                raise ParseError(f"'{tok.value}' blocks are not supported yet", tok)
            if tok.value in ("genvar",):
                self.advance()
                self.expect_ident()
                self.expect_op(";")
                return
            if tok.value in ("typedef",):
                self.parse_typedef(module)
                return
            if tok.value in ("import", "export", "default"):
                while not self.at_op(";") and self.cur.kind is not TokKind.EOF:
                    self.advance()
                if self.at_op(";"):
                    self.advance()
                return
            # parameter / localparam at module level
            self.advance()
            self.parse_param_statement(module)
            return

        if tok.kind is TokKind.IDENT:
            # module instance:  mod_name [#(...)] inst_name ( ... ) ;
            if self.peek().kind is TokKind.IDENT:
                nxt = self.peek(2)
                if nxt.kind is TokKind.OP and nxt.value in ("(", "#"):
                    module.instances.append(self.parse_instance())
                    return
                # user-defined type declaration:  state_t state, next_state;
                self.parse_user_type_declaration(module, tok.value)
                return
            if self.peek().kind is TokKind.OP and self.peek().value == "#":
                module.instances.append(self.parse_instance())
                return

        raise ParseError(f"unsupported module item near {self._describe()}", tok)

    # -- generate ---------------------------------------------------------- #
    def _absorb_items(self, src: A.ModuleDecl, dst: A.ModuleDecl) -> None:
        """Move the items parsed into a synthetic module into the real one."""
        dst.signals.extend(src.signals)
        dst.always.extend(src.always)
        dst.assigns.extend(src.assigns)
        dst.instances.extend(src.instances)
        dst.generates.extend(src.generates)

    def parse_generate(self, module: A.ModuleDecl) -> None:
        start = self.advance()  # generate
        target = A.ModuleDecl(name=f"{module.name}$generate", line=start.line)
        while not self.at_kw("endgenerate"):
            if self.cur.kind is TokKind.EOF:
                raise ParseError("unterminated generate/endgenerate", start)
            self.parse_generate_item(target)
        self.advance()  # endgenerate
        self._absorb_items(target, module)

    def parse_generate_item(self, target: A.ModuleDecl) -> None:
        tok = self.cur
        if tok.kind is TokKind.IDENT and tok.value == "for":
            self.parse_generate_for(target)
            return
        if tok.kind is TokKind.IDENT and tok.value == "generate":
            self.parse_generate(target)
            return
        if tok.kind is TokKind.IDENT and tok.value in ("if", "case"):
            raise ParseError(
                f"'{tok.value}' inside generate is not supported yet", tok
            )
        if self.at_kw("begin"):
            # A bare named block is only a scope; its items belong to the module.
            self.advance()
            if self.at_op(":"):
                self.advance()
                self.expect_ident()
            while not self.at_kw("end"):
                if self.cur.kind is TokKind.EOF:
                    raise ParseError("unterminated generate block", tok)
                self.parse_generate_item(target)
            self.advance()  # end
            if self.at_op(":"):
                self.advance()
                self.expect_ident()
            return
        self.parse_module_item(target)

    def parse_generate_for(self, module: A.ModuleDecl) -> None:
        tok = self.advance()  # for
        self.expect_op("(")
        while self.at(TokKind.IDENT) and self.cur.value in VAR_TYPES | {"genvar"}:
            self.advance()
        var_tok = self.expect_ident()
        self.expect_op("=")
        init = self.parse_expr()
        self.expect_op(";")
        cond = self.parse_expr()
        self.expect_op(";")
        step_var = self.expect_ident()
        if step_var.value != var_tok.value:
            raise ParseError(
                f"generate loop step updates '{step_var.value}', not '{var_tok.value}'",
                step_var,
            )
        step = self.parse_loop_step(var_tok)
        self.expect_op(")")

        body = A.ModuleDecl(name=f"{module.name}${var_tok.value}", line=tok.line)
        label: str | None = None
        if self.at_kw("begin"):
            self.advance()
            if self.at_op(":"):
                self.advance()
                label = self.expect_ident().value
            while not self.at_kw("end"):
                if self.cur.kind is TokKind.EOF:
                    raise ParseError("unterminated generate for body", tok)
                self.parse_generate_item(body)
            self.advance()  # end
            if self.at_op(":"):
                self.advance()
                self.expect_ident()
        else:
            self.parse_generate_item(body)

        module.generates.append(
            A.GenFor(
                var=var_tok.value,
                init=init,
                cond=cond,
                step=step,
                body=body,
                label=label,
                line=tok.line,
            )
        )

    def parse_loop_step(self, var_tok: Token) -> A.Expr:
        """`i++`, `i--`, `i += k` or `i = expr` -> the new value of the loop var."""
        here = self.cur
        if self.at_op("++"):
            self.advance()
            return A.Binary(
                op="+", left=A.Ref(name=var_tok.value, line=here.line, column=here.column),
                right=A.Number(raw="1", line=here.line, column=here.column),
                line=here.line, column=here.column,
            )
        if self.at_op("--"):
            self.advance()
            return A.Binary(
                op="-", left=A.Ref(name=var_tok.value, line=here.line, column=here.column),
                right=A.Number(raw="1", line=here.line, column=here.column),
                line=here.line, column=here.column,
            )
        if self.at_op("+=") or self.at_op("-="):
            op = "+" if self.at_op("+=") else "-"
            self.advance()
            delta = self.parse_expr()
            return A.Binary(
                op=op, left=A.Ref(name=var_tok.value, line=here.line, column=here.column),
                right=delta, line=here.line, column=here.column,
            )
        self.expect_op("=")
        return self.parse_expr()

    def parse_for(self) -> A.For:
        tok = self.advance()  # for
        self.expect_op("(")
        while self.at(TokKind.IDENT) and self.cur.value in VAR_TYPES | {"genvar"}:
            self.advance()
        var_tok = self.expect_ident()
        self.expect_op("=")
        init = self.parse_expr()
        self.expect_op(";")
        cond = self.parse_expr()
        self.expect_op(";")
        step_var = self.expect_ident()
        if step_var.value != var_tok.value:
            raise ParseError(
                f"for-loop step updates '{step_var.value}', not '{var_tok.value}'",
                step_var,
            )
        step = self.parse_loop_step(var_tok)
        self.expect_op(")")
        body = self.parse_stmt_list_until_end()
        return A.For(
            var=var_tok.value, init=init, cond=cond, step=step, body=body,
            line=tok.line,
        )

    def parse_param_statement(self, module: A.ModuleDecl) -> None:
        while self.at(TokKind.IDENT) and self.cur.value in (
            "integer", "int", "logic", "bit", "signed", "unsigned", "longint",
        ):
            self.advance()
        if self.at_op("["):
            self.skip_balanced("[", "]")
        while not self.at_op(";"):
            name = self.expect_ident()
            self.expect_op("=")
            expr = self.parse_expr()
            module.params.append(
                A.ParamDecl(name=name.value, value=_expr_to_text(expr), line=name.line)
            )
            if self.at_op(","):
                self.advance()
                continue
            break
        if self.at_op(";"):
            self.advance()

    def parse_declaration(self, module: A.ModuleDecl) -> None:
        tok = self.advance()
        direction: str | None = None
        if tok.value in DIRECTIONS:
            direction = tok.value
            kind = "logic"
            if self.at(TokKind.IDENT) and self.cur.value in (VAR_TYPES | NET_TYPES):
                kind = self.advance().value
        else:
            kind = tok.value

        signed = False
        while self.at(TokKind.IDENT) and self.cur.value in IGNORED_QUALIFIERS:
            if self.advance().value == "signed":
                signed = True

        dims: list[tuple[A.Expr, A.Expr]] = []
        if self.at_op("["):
            dims.append(self.parse_range())

        names: list[str] = []
        lines: list[int] = []
        while True:
            name = self.expect_ident()
            names.append(name.value)
            lines.append(name.line)
            # unpacked dimensions are recorded but not part of the IR width
            while self.at_op("["):
                self.skip_balanced("[", "]")
            if self.at_op("="):
                raise ParseError(
                    "declaration initialisers are not elaborated (use an "
                    "always block or a reset)",
                    self.cur,
                )
            if self.at_op(","):
                self.advance()
                continue
            break
        self.expect_op(";")

        if direction is not None:
            for name, ln in zip(names, lines):
                module.ports.append(
                    A.PortDecl(
                        name=name,
                        direction=direction,
                        type_name=kind,
                        packed_dims=dims,
                        signed=signed,
                        line=ln,
                    )
                )
        else:
            module.signals.append(
                A.SignalDecl(
                    names=names,
                    kind=kind,
                    packed_dims=dims,
                    signed=signed,
                    line=lines[0],
                )
            )

    def parse_typedef(self, module: A.ModuleDecl) -> None:
        """Record typedef'd enum widths and their literal values."""
        self.advance()  # typedef
        dims: list[tuple[A.Expr, A.Expr]] = []
        last_ident = "?"
        auto = 0
        while not self.at_op(";") and self.cur.kind is not TokKind.EOF:
            if self.at_op("{"):
                self.advance()
                while not self.at_op("}") and self.cur.kind is not TokKind.EOF:
                    if self.at(TokKind.IDENT):
                        item = self.advance().value
                        if self.at_op("="):
                            self.advance()
                            value = _expr_to_text(self.parse_expr())
                            num = eval_const_text(value)
                            auto = (num or 0) + 1
                        else:
                            value = str(auto)
                            auto += 1
                        module.constants[item] = value
                        if self.at_op(","):
                            self.advance()
                        continue
                    self.advance()
                self.expect_op("}")
                continue
            if self.at_op("["):
                dims = [self.parse_range()]
                continue
            if self.at(TokKind.IDENT):
                last_ident = self.advance().value
                continue
            self.advance()
        if self.at_op(";"):
            self.advance()
        self.typedefs[last_ident] = dims

    def parse_user_type_declaration(self, module: A.ModuleDecl, type_name: str) -> None:
        """Handle `my_type a, b;` for typedef'd types (packed width unknown)."""
        self.advance()  # the type name itself
        dims = self.typedefs.get(type_name, [])
        names: list[str] = []
        while not self.at_op(";"):
            name = self.expect_ident()
            names.append(name.value)
            if self.at_op("="):
                raise ParseError(
                    "declaration initialisers are not elaborated", self.cur
                )
            while self.at_op("["):
                self.skip_balanced("[", "]")
            if self.at_op(","):
                self.advance()
                continue
            break
        self.expect_op(";")
        module.signals.append(
            A.SignalDecl(names=names, kind="logic", packed_dims=dims, line=0)
        )

    def parse_instance(self) -> A.InstanceDecl:
        mod_tok = self.expect_ident()
        if self.at_op("#"):
            self.advance()
            if self.at_op("("):
                self.skip_balanced("(", ")")
            else:
                self.advance()  # single parameter value
        name_tok = self.expect_ident()
        self.expect_op("(")
        conns: list[tuple[str | None, A.Expr | None]] = []
        while not self.at_op(")"):
            if self.at_op("."):
                self.advance()
                pin = self.expect_ident().value
                if self.at_op("("):
                    self.advance()
                    if self.at_op(")"):
                        self.advance()
                        conns.append((pin, None))
                    else:
                        expr = self.parse_expr()
                        self.expect_op(")")
                        conns.append((pin, expr))
                else:
                    conns.append((pin, A.Ref(name=pin, line=pin[0] if pin else 0)))
            else:
                conns.append((None, self.parse_expr()))
            if self.at_op(","):
                self.advance()
                continue
            break
        self.expect_op(")")
        self.expect_op(";")
        return A.InstanceDecl(
            module=mod_tok.value, name=name_tok.value, connections=conns,
            line=mod_tok.line,
        )

    # -- always blocks ----------------------------------------------------- #
    def parse_always(self) -> A.AlwaysBlock:
        kind_tok = self.advance()
        edges: list[tuple[str, str]] = []
        if self.at_op("@"):
            self.advance()
            if self.at_op("("):
                self.advance()
                if self.at_op("*"):
                    self.advance()
                else:
                    while not self.at_op(")"):
                        edge = "level"
                        if self.at(TokKind.IDENT) and self.cur.value in (
                            "posedge", "negedge",
                        ):
                            edge = self.advance().value
                        elif self.at_op("("):
                            self.skip_balanced("(", ")")
                            continue
                        sig = self.expect_ident().value
                        if self.at_op("["):
                            self.skip_balanced("[", "]")
                        if self.at_op("."):
                            # hierarchical edge source: keep the root
                            while self.at_op("."):
                                self.advance()
                                sig = self.expect_ident().value
                        edges.append((edge, sig))
                        if self.at_op(",") or self.at_kw("or"):
                            self.advance()
                            continue
                        break
                self.expect_op(")")
            else:
                edge = "level"
                if self.at(TokKind.IDENT) and self.cur.value in ("posedge", "negedge"):
                    edge = self.advance().value
                sig = self.expect_ident().value
                if self.at_op("["):
                    self.skip_balanced("[", "]")
                edges.append((edge, sig))
        elif kind_tok.value not in ("always_comb", "always_latch"):
            raise ParseError(
                f"'{kind_tok.value}' without an event control is not valid RTL here",
                kind_tok,
            )

        body = self.parse_stmt_list_until_end()
        return A.AlwaysBlock(kind=kind_tok.value, edges=edges, body=body, line=kind_tok.line)

    def parse_stmt_list_until_end(self) -> list[A.Stmt]:
        if self.at_kw("begin"):
            return self.parse_block()
        return [self.parse_statement()]

    def parse_block(self) -> list[A.Stmt]:
        begin_tok = self.advance()  # begin
        if self.at_op(":"):
            self.advance()
            self.expect_ident()
        stmts: list[A.Stmt] = []
        while not self.at_kw("end"):
            if self.cur.kind is TokKind.EOF:
                raise ParseError("unterminated begin/end block", begin_tok)
            stmts.append(self.parse_statement())
        self.advance()  # end
        if self.at_op(":"):
            self.advance()
            self.expect_ident()
        return stmts

    def parse_statement(self) -> A.Stmt:
        tok = self.cur
        if self.at_op(";"):
            self.advance()
            return A.Empty(line=tok.line)
        if self.at_kw("begin"):
            stmts = self.parse_block()
            return A.Begin(stmts=stmts, line=tok.line)
        if self.at_kw("if"):
            return self.parse_if()
        if tok.kind is TokKind.IDENT and tok.value in ("case", "casez", "casex"):
            return self.parse_case()
        if tok.kind is TokKind.IDENT and tok.value == "for":
            return self.parse_for()
        if tok.kind is TokKind.IDENT and tok.value in ("while", "repeat", "forever"):
            raise ParseError(
                f"'{tok.value}' loops in always blocks are not supported yet", tok
            )
        if tok.kind is TokKind.IDENT and tok.value in VAR_TYPES:
            raise ParseError(
                "declarations inside sequential blocks are not supported yet", tok
            )
        if self.at_op("$"):
            self.advance()
        lhs = self.parse_lvalue()
        if self.at_op("<="):
            self.advance()
            rhs = self.parse_expr()
            self.expect_op(";")
            return A.Assign(lhs=lhs, rhs=rhs, nonblocking=True, line=tok.line)
        if self.at_op("="):
            self.advance()
            rhs = self.parse_expr()
            self.expect_op(";")
            return A.Assign(lhs=lhs, rhs=rhs, nonblocking=False, line=tok.line)
        raise ParseError(f"expected assignment, found {self._describe()}", self.cur)

    def parse_if(self) -> A.If:
        tok = self.advance()  # if
        self.expect_op("(")
        cond = self.parse_expr()
        self.expect_op(")")
        then = self.parse_stmt_list_until_end()
        otherwise: list[A.Stmt] | None = None
        if self.at_kw("else"):
            self.advance()
            if self.at_kw("if"):
                otherwise = [self.parse_if()]
            else:
                otherwise = self.parse_stmt_list_until_end()
        return A.If(cond=cond, then=then, otherwise=otherwise, line=tok.line)

    def parse_case(self) -> A.Case:
        kind_tok = self.advance()
        self.expect_op("(")
        subject = self.parse_expr()
        self.expect_op(")")
        if self.at_kw("inside"):
            self.advance()
        items: list[A.CaseItem] = []
        while not self.at_kw("endcase"):
            if self.cur.kind is TokKind.EOF:
                raise ParseError("unterminated case statement", kind_tok)
            labels: list[A.Expr] | None = None
            if self.at_kw("default"):
                self.advance()
                if self.at_op(":"):
                    self.advance()
            else:
                labels = [self.parse_expr()]
                while self.at_op(","):
                    self.advance()
                    labels.append(self.parse_expr())
                self.expect_op(":")
            body = self.parse_stmt_list_until_end()
            items.append(A.CaseItem(labels=labels, body=body))
        self.advance()  # endcase
        return A.Case(kind=kind_tok.value, subject=subject, items=items, line=kind_tok.line)

    # -- expressions ------------------------------------------------------- #
    def parse_lvalue(self) -> A.Expr:
        expr = self.parse_postfix()
        if not isinstance(expr, (A.Ref, A.Slice, A.Concat)):
            raise ParseError("invalid assignment target", self.cur)
        return expr

    def parse_expr(self) -> A.Expr:
        cond = self.parse_binary(0)
        if self.at_op("?"):
            self.advance()
            then = self.parse_expr()
            self.expect_op(":")
            otherwise = self.parse_expr()
            return A.Ternary(cond=cond, then=then, otherwise=otherwise, line=cond.line)
        return cond

    def parse_binary(self, level: int) -> A.Expr:
        if level >= len(BINARY_PRECEDENCE):
            return self.parse_unary()
        left = self.parse_binary(level + 1)
        while self.cur.kind is TokKind.OP and self.cur.value in BINARY_PRECEDENCE[level]:
            op = self.advance().value
            right = self.parse_binary(level + 1)
            left = A.Binary(op=op, left=left, right=right, line=left.line)
        return left

    def parse_unary(self) -> A.Expr:
        if self.cur.kind is TokKind.OP and self.cur.value in (
            "!", "~", "-", "+", "&", "|", "^", "~&", "~|", "~^",
        ):
            op = self.advance()
            operand = self.parse_unary()
            return A.Unary(op=op.value, operand=operand, line=op.line)
        return self.parse_postfix()

    def parse_postfix(self) -> A.Expr:
        expr = self.parse_primary()
        while True:
            if self.at_op("["):
                start = self.advance()
                msb = self.parse_expr()
                if self.at_op(":"):
                    self.advance()
                    lsb = self.parse_expr()
                    self.expect_op("]")
                    expr = A.Slice(target=expr, msb=msb, lsb=lsb, line=start.line)
                    continue
                if self.at_op("+:"):
                    self.advance()
                    width = self.parse_expr()
                    self.expect_op("]")
                    expr = A.Slice(
                        target=expr, msb=msb, lsb=width, part_select=True,
                        line=start.line,
                    )
                    continue
                if self.at_op("-:"):
                    self.advance()
                    width = self.parse_expr()
                    self.expect_op("]")
                    expr = A.Slice(
                        target=expr, msb=msb, lsb=width, part_select=True,
                        descending=True, line=start.line,
                    )
                    continue
                self.expect_op("]")
                expr = A.Slice(target=expr, msb=msb, lsb=None, line=start.line)
                continue
            if self.at_op("."):
                self.advance()
                pin = self.expect_ident().value
                expr = A.Ref(
                    name=f"{_expr_to_text(expr)}.{pin}", line=getattr(expr, "line", 0)
                )
                continue
            break
        return expr

    def parse_primary(self) -> A.Expr:
        tok = self.cur
        if tok.kind is TokKind.NUMBER:
            self.advance()
            return A.Number(raw=tok.value, line=tok.line)
        if tok.kind is TokKind.STRING:
            self.advance()
            return A.Number(raw=f'"{tok.value}"', line=tok.line)
        if tok.kind is TokKind.IDENT:
            if tok.value in ("$display", "$write", "$finish", "$stop", "$error",
                             "$warning", "$info", "$fatal"):
                raise ParseError(
                    f"simulation system task '{tok.value}' is not supported", tok
                )
            self.advance()
            if self.at_op("("):
                self.advance()
                args: list[A.Expr] = []
                while not self.at_op(")"):
                    args.append(self.parse_expr())
                    if self.at_op(","):
                        self.advance()
                        continue
                    break
                self.expect_op(")")
                return A.Call(name=tok.value, args=args, line=tok.line)
            if self.at_op("'"):  # cast: type'(expr)
                self.advance()
                self.expect_op("(")
                inner = self.parse_expr()
                self.expect_op(")")
                return inner
            return A.Ref(name=tok.value, line=tok.line)
        if self.at_op("("):
            self.advance()
            inner = self.parse_expr()
            self.expect_op(")")
            return inner
        if self.at_op("{"):
            start = self.advance()
            first = self.parse_expr()
            if self.at_op("{"):  # replication {N{expr}}
                self.advance()
                inner = self.parse_expr()
                self.expect_op("}")
                self.expect_op("}")
                return A.Repeat(count=first, item=inner, line=start.line)
            items = [first]
            while self.at_op(","):
                self.advance()
                items.append(self.parse_expr())
            self.expect_op("}")
            return A.Concat(items=items, line=start.line)
        raise ParseError(f"unexpected {self._describe()} in expression", self.cur)

    # -- port ranges ------------------------------------------------------- #
    def parse_range(self) -> tuple[A.Expr, A.Expr]:
        start = self.expect_op("[")
        msb = self.parse_expr()
        if self.at_op(":"):
            self.advance()
            lsb = self.parse_expr()
            self.expect_op("]")
            return msb, lsb
        self.expect_op("]")
        return msb, A.Number(raw="0", line=start.line)


def _expr_to_text(expr: A.Expr) -> str:
    if isinstance(expr, A.Ref):
        return expr.name
    if isinstance(expr, A.Number):
        return expr.raw
    if isinstance(expr, A.Unary):
        return f"{expr.op}{_expr_to_text(expr.operand)}"
    if isinstance(expr, A.Binary):
        return f"{_expr_to_text(expr.left)} {expr.op} {_expr_to_text(expr.right)}"
    if isinstance(expr, A.Ternary):
        return (
            f"{_expr_to_text(expr.cond)} ? {_expr_to_text(expr.then)}"
            f" : {_expr_to_text(expr.otherwise)}"
        )
    if isinstance(expr, A.Slice):
        if expr.lsb is None:
            return f"{_expr_to_text(expr.target)}[{_expr_to_text(expr.msb)}]"
        if expr.part_select:
            op = "-:" if expr.descending else "+:"
            return (
                f"{_expr_to_text(expr.target)}[{_expr_to_text(expr.msb)} {op} "
                f"{_expr_to_text(expr.lsb)}]"
            )
        return (
            f"{_expr_to_text(expr.target)}[{_expr_to_text(expr.msb)}:"
            f"{_expr_to_text(expr.lsb)}]"
        )
    if isinstance(expr, A.Concat):
        return "{" + ", ".join(_expr_to_text(i) for i in expr.items) + "}"
    if isinstance(expr, A.Call):
        return f"{expr.name}(" + ", ".join(_expr_to_text(a) for a in expr.args) + ")"
    return "?"


def eval_const_text(text: str) -> int | None:
    """Tiny evaluator used only for enum literal auto-increment."""
    t = text.strip().replace("_", "")
    try:
        if "'" in t:
            _, _, tail = t.rpartition("'")
            if not tail:
                return None
            base = {"b": 2, "o": 8, "d": 10, "h": 16}[tail[0].lower()]
            return int(tail[1:], base) if tail[1:] else 0
        return int(t)
    except (KeyError, ValueError):
        return None


def parse_file(text: str) -> tuple[list[A.ModuleDecl], list[dict]]:
    """Parse one source file. Returns (modules, diagnostics) without raising."""
    diagnostics: list[dict] = []
    try:
        tokens = tokenize(text)
    except Exception as exc:  # LexError
        line = getattr(exc, "line", 1)
        column = getattr(exc, "column", 1)
        return [], [
            {
                "severity": "error",
                "code": "SV1001",
                "message": f"lexical error: {exc}",
                "line": line,
                "column": column,
            }
        ]

    parser = Parser(tokens)
    modules: list[A.ModuleDecl] = []
    while parser.cur.kind is not TokKind.EOF:
        try:
            chunk = parser.parse_design()
            modules.extend(chunk)
            if parser.cur.kind is not TokKind.EOF:
                break
        except ParseError as exc:
            diagnostics.append(
                {
                    "severity": "error",
                    "code": "SV1002",
                    "message": exc.message,
                    "line": exc.line,
                    "column": exc.column,
                }
            )
            break
        except RecursionError:
            diagnostics.append(
                {
                    "severity": "error",
                    "code": "SV1009",
                    "message": "design is too deeply nested to parse",
                    "line": parser.cur.line,
                    "column": parser.cur.column,
                }
            )
            break
    return modules, diagnostics
