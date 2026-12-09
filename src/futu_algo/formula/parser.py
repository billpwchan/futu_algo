"""Parser for 通达信 / 富途指标 formulas.

The language is the one shared by TDX, Futu's and moomoo's indicator editors and most Chinese
charting software::

    N:=20;
    MID:MA(CLOSE,N),COLORWHITE;
    BUY:CROSS(C,MID) AND V>MA(V,5)*1.5;
    SELL:CROSS(MID,C);

Statements end with ``;``. ``X:=expr`` defines a hidden variable, ``X:expr`` an output line,
and anything after a top-level comma is a drawing attribute, which is ignored. Full-width
punctuation copied from chat apps is normalised first, because it is the commonest reason a
pasted formula fails in the editors themselves.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from futu_algo.errors import FormulaError
from futu_algo.i18n import t

_FULL_WIDTH = str.maketrans(
    {
        "：": ":", "；": ";", "，": ",", "（": "(", "）": ")", "＝": "=", "＞": ">",
        "＜": "<", "＋": "+", "－": "-", "＊": "*", "／": "/", "！": "!", "｛": "{",
        "｝": "}", "“": "'", "”": "'", "‘": "'", "’": "'", "　": " ", "．": ".",
        "０": "0", "１": "1", "２": "2", "３": "3", "４": "4", "５": "5", "６": "6",
        "７": "7", "８": "8", "９": "9", "＆": "&", "｜": "|", "×": "*", "÷": "/",
    }
)


@dataclass(frozen=True)
class Num:
    value: float


@dataclass(frozen=True)
class Name:
    name: str


@dataclass(frozen=True)
class Call:
    name: str
    args: tuple[Node, ...]


@dataclass(frozen=True)
class Unary:
    op: str
    operand: Node


@dataclass(frozen=True)
class Binary:
    op: str
    left: Node
    right: Node


@dataclass(frozen=True)
class Text:
    value: str


Node = Num | Name | Call | Unary | Binary | Text


@dataclass(frozen=True)
class Statement:
    name: str | None
    expr: Node
    output: bool
    line: int


@dataclass(frozen=True)
class Token:
    kind: str  # num, name, op, str, end
    text: str
    line: int


_TOKEN = re.compile(
    r"""
    (?P<ws>[ \t\r]+)
  | (?P<nl>\n)
  | (?P<comment>\{[^}]*\}|//[^\n]*)
  | (?P<num>\d+\.\d*|\.\d+|\d+)
  | (?P<str>'[^']*'|"[^"]*")
  | (?P<op>:=|>=|<=|<>|!=|==|&&|\|\||[-+*/(),;:<>=!])
  | (?P<name>[A-Za-z_一-鿿#$][A-Za-z0-9_一-鿿#$.]*)
    """,
    re.VERBOSE,
)

_WORD_OPS = {"AND": "AND", "OR": "OR", "NOT": "NOT"}


def normalise(source: str) -> str:
    return source.translate(_FULL_WIDTH)


def tokenize(source: str) -> list[Token]:
    text = normalise(source)
    tokens: list[Token] = []
    pos, line = 0, 1
    while pos < len(text):
        m = _TOKEN.match(text, pos)
        if m is None:
            raise FormulaError(t("formula.bad_char", line=line, char=text[pos]), line=line)
        kind = m.lastgroup
        value = m.group()
        if kind == "nl":
            line += 1
        elif kind == "comment":
            line += value.count("\n")
        elif kind == "name" and value.upper() in _WORD_OPS:
            tokens.append(Token("op", _WORD_OPS[value.upper()], line))
        elif kind == "op":
            op = {"&&": "AND", "||": "OR", "!": "NOT", "==": "=", "!=": "<>"}.get(value, value)
            tokens.append(Token("op", op, line))
        elif kind in ("num", "name", "str"):
            tokens.append(Token(kind, value, line))
        pos = m.end()
    tokens.append(Token("end", "", line))
    return tokens


_BINARY_PRECEDENCE = {
    "OR": 1,
    "AND": 2,
    "=": 3, "<>": 3, ">": 3, "<": 3, ">=": 3, "<=": 3,
    "+": 4, "-": 4,
    "*": 5, "/": 5,
}


class _Parser:
    def __init__(self, tokens: list[Token]) -> None:
        self.tokens = tokens
        self.i = 0

    @property
    def tok(self) -> Token:
        return self.tokens[self.i]

    def take(self) -> Token:
        tok = self.tokens[self.i]
        self.i += 1
        return tok

    def expect(self, text: str) -> Token:
        tok = self.take()
        if tok.kind != "op" or tok.text != text:
            got = tok.text or t("formula.end")
            raise FormulaError(t("formula.expected", line=tok.line, want=text, got=got), line=tok.line)
        return tok

    def at(self, text: str) -> bool:
        return self.tok.kind == "op" and self.tok.text == text

    def program(self) -> list[Statement]:
        out: list[Statement] = []
        while self.tok.kind != "end":
            if self.at(";"):
                self.take()
                continue
            out.append(self.statement())
            if self.tok.kind != "end":
                self.expect(";")
        return out

    def statement(self) -> Statement:
        line = self.tok.line
        nxt = self.tokens[self.i + 1] if self.i + 1 < len(self.tokens) else None
        if self.tok.kind == "name" and nxt is not None and nxt.kind == "op" and nxt.text in (":=", ":"):
            name = self.take().text
            output = self.take().text == ":"
            expr = self.expression()
        else:
            name, output = None, True
            expr = self.expression()
        while self.at(","):
            # Drawing attributes (COLORRED, LINETHICK2, NODRAW, ...) do not affect values.
            self.take()
            while self.tok.kind not in ("end",) and not self.at(";") and not self.at(","):
                self.take()
        return Statement(name, expr, output, line)

    def expression(self, min_prec: int = 1) -> Node:
        left = self.unary()
        while (
            self.tok.kind == "op"
            and self.tok.text in _BINARY_PRECEDENCE
            and _BINARY_PRECEDENCE[self.tok.text] >= min_prec
        ):
            op = self.take().text
            right = self.expression(_BINARY_PRECEDENCE[op] + 1)
            left = Binary(op, left, right)
        return left

    def unary(self) -> Node:
        if self.at("-"):
            self.take()
            return Unary("-", self.unary())
        if self.at("+"):
            self.take()
            return self.unary()
        if self.at("NOT"):
            self.take()
            if self.at("("):
                self.take()
                inner = self.expression()
                self.expect(")")
                return Unary("NOT", inner)
            return Unary("NOT", self.unary())
        return self.primary()

    def primary(self) -> Node:
        tok = self.take()
        if tok.kind == "num":
            return Num(float(tok.text))
        if tok.kind == "str":
            return Text(tok.text[1:-1])
        if tok.kind == "name":
            if self.at("("):
                self.take()
                args: list[Node] = []
                if not self.at(")"):
                    args.append(self.expression())
                    while self.at(","):
                        self.take()
                        args.append(self.expression())
                self.expect(")")
                return Call(tok.text.upper(), tuple(args))
            return Name(tok.text)
        if tok.kind == "op" and tok.text == "(":
            inner = self.expression()
            self.expect(")")
            return inner
        got = tok.text or t("formula.end")
        raise FormulaError(t("formula.missing_value", line=tok.line, got=got), line=tok.line)


def parse(source: str) -> list[Statement]:
    if not source or not source.strip():
        raise FormulaError(t("formula.empty"))
    return _Parser(tokenize(source)).program()
