"""Tokenizer for the supported Verilog / SystemVerilog subset.

Regex is used only to classify *characters* inside a single token (identifiers,
numbers). The structural understanding of the language lives in the parser,
never in a regex over the source text.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum


class TokKind(str, Enum):
    IDENT = "IDENT"
    NUMBER = "NUMBER"
    STRING = "STRING"
    OP = "OP"
    EOF = "EOF"


@dataclass(frozen=True, slots=True)
class Token:
    kind: TokKind
    value: str
    line: int
    column: int

    def __repr__(self) -> str:  # pragma: no cover - debugging aid
        return f"Token({self.kind.value},{self.value!r},{self.line}:{self.column})"


class LexError(Exception):
    def __init__(self, message: str, line: int, column: int) -> None:
        super().__init__(message)
        self.message = message
        self.line = line
        self.column = column


# Longest first: the scanner is greedy, order matters.
_OPERATORS = (
    "===", "!==", "<<<", ">>>", "&&", "||", "==", "!=", "<=", ">=",
    "<<", ">>", "~&", "~|", "~^", "^~", "**", "+:", "-:", "->",
    "+=", "-=", "++", "--",
    "+", "-", "*", "/", "%", "&", "|", "^", "~", "!", "<", ">",
    "=", "?", ":", ";", ",", ".", "(", ")", "[", "]", "{", "}", "@", "#",
)

_IDENT_START = set("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ_$")
_IDENT_CONT = _IDENT_START | set("0123456789")
_DIGITS = set("0123456789")
_BASE_CHARS = set("bBoOdDhH")


def tokenize(text: str) -> list[Token]:
    tokens: list[Token] = []
    i = 0
    n = len(text)
    line = 1
    col = 1

    def advance(count: int = 1) -> None:
        nonlocal i, line, col
        for _ in range(count):
            if text[i] == "\n":
                line += 1
                col = 1
            else:
                col += 1
            i += 1

    while i < n:
        ch = text[i]

        # whitespace
        if ch in " \t\r\n\f\v":
            advance()
            continue

        # line comment
        if text.startswith("//", i):
            while i < n and text[i] != "\n":
                advance()
            continue

        # block comment
        if text.startswith("/*", i):
            start_line, start_col = line, col
            advance(2)
            closed = False
            while i < n:
                if text.startswith("*/", i):
                    advance(2)
                    closed = True
                    break
                advance()
            if not closed:
                raise LexError("unterminated block comment", start_line, start_col)
            continue

        # compiler directives (kept as IDENT starting with backtick so the
        # parser can decide to ignore or reject them)
        if ch == "`":
            start_line, start_col = line, col
            advance()
            j = i
            while i < n and text[i] in _IDENT_CONT:
                advance()
            tokens.append(Token(TokKind.IDENT, "`" + text[j:i], start_line, start_col))
            continue

        # attribute instance  (* ... *)
        if text.startswith("(*", i):
            start_line, start_col = line, col
            advance(2)
            while i < n and not text.startswith("*)", i):
                advance()
            if i >= n:
                raise LexError("unterminated attribute", start_line, start_col)
            advance(2)
            continue

        # string literal
        if ch == '"':
            start_line, start_col = line, col
            advance()
            buf: list[str] = []
            while i < n and text[i] != '"':
                if text[i] == "\\" and i + 1 < n:
                    buf.append(text[i + 1])
                    advance(2)
                    continue
                buf.append(text[i])
                advance()
            if i >= n:
                raise LexError("unterminated string", start_line, start_col)
            advance()
            tokens.append(Token(TokKind.STRING, "".join(buf), start_line, start_col))
            continue

        # identifier / keyword
        if ch in _IDENT_START:
            start_line, start_col = line, col
            j = i
            while i < n and text[i] in _IDENT_CONT:
                advance()
            tokens.append(Token(TokKind.IDENT, text[j:i], start_line, start_col))
            continue

        # identifier escaped with a leading backslash: \foo.bar
        if ch == "\\":
            start_line, start_col = line, col
            advance()
            j = i
            while i < n and not text[i].isspace():
                advance()
            tokens.append(Token(TokKind.IDENT, text[j:i], start_line, start_col))
            continue

        # sized / unsized numbers, optionally based: 8'hFF, 4'b0000, 12'd10, 'd5
        # plus unbased fill literals: '0, '1, 'x, 'z
        if ch in _DIGITS or (
            ch == "'"
            and i + 1 < n
            and (text[i + 1] in _BASE_CHARS or text[i + 1] in "01xXzZ")
        ):
            start_line, start_col = line, col
            j = i
            if ch == "'":
                advance()  # '
                advance()  # base char
                while i < n and (text[i] in _IDENT_CONT or text[i] == "?"):
                    advance()
            else:
                while i < n and text[i] in _IDENT_CONT:
                    advance()
                if i < n and text[i] == "'":
                    advance()
                    if i < n and text[i] in _BASE_CHARS:
                        advance()
                        while i < n and (text[i] in _IDENT_CONT or text[i] == "?"):
                            advance()
            value = text[j:i] if ch != "'" else "'" + text[j + 1 : i]
            tokens.append(Token(TokKind.NUMBER, value, start_line, start_col))
            continue

        # real numbers like 1.5e-3 are not needed; treat '.' as operator

        # operators
        for op in _OPERATORS:
            if text.startswith(op, i):
                tokens.append(Token(TokKind.OP, op, line, col))
                advance(len(op))
                break
        else:
            raise LexError(f"unexpected character {ch!r}", line, col)

    tokens.append(Token(TokKind.EOF, "", line, col))
    return tokens
