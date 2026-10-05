"""AST Funny — ровно набор узлов со слайда 9 ("AST: что строим").

Каждый узел несёт позицию (line, col) для диагностики/отладки следующих
этапов. Вывод — JSON (для snapshot-тестов) или S-выражение, как и
предписано слайдом 9.
"""
from __future__ import annotations

import dataclasses
import json
from dataclasses import dataclass, field


@dataclass
class Node:
    line: int
    col: int


@dataclass
class Program(Node):
    functions: list["Function"] = field(default_factory=list)


@dataclass
class Function(Node):
    name: str
    params: list[str]
    returns: str
    requires: "Expr | None"
    ensures: "Expr | None"
    body: "Block"


@dataclass
class Block(Node):
    stmts: list["Stmt"] = field(default_factory=list)


@dataclass
class Assign(Node):
    """target = value. target — Ident(name) или ArrayIndex(base, index)."""
    target: "Ident | ArrayIndex"
    value: "Expr"


@dataclass
class If(Node):
    cond: "Expr"
    then: Block
    otherwise: "Block | None"


@dataclass
class While(Node):
    cond: "Expr"
    body: Block


@dataclass
class Assert(Node):
    expr: "Expr"


@dataclass
class Assume(Node):
    expr: "Expr"


Stmt = Assign | If | While | Assert | Assume | Block


@dataclass
class ArrayIndex(Node):
    """base[index] — и для чтения (внутри Expr), и как target в Assign (запись)."""
    base: "Expr"
    index: "Expr"


@dataclass
class BinaryOp(Node):
    op: str  # or, and, == != < <= > >=, + -, * /
    left: "Expr"
    right: "Expr"


@dataclass
class UnaryOp(Node):
    op: str  # "-" или "not"
    operand: "Expr"


@dataclass
class Call(Node):
    name: str
    args: list["Expr"] = field(default_factory=list)


@dataclass
class Ident(Node):
    name: str


@dataclass
class Int(Node):
    value: int


@dataclass
class Bool(Node):
    value: bool


Expr = ArrayIndex | BinaryOp | UnaryOp | Call | Ident | Int | Bool


# ---------------- сериализация ----------------

def to_dict(node):
    if isinstance(node, Node):
        d = {"node": type(node).__name__}
        for f in dataclasses.fields(node):
            if f.name in ("line", "col"):
                continue
            d[f.name] = to_dict(getattr(node, f.name))
        d["pos"] = f"{node.line}:{node.col}"
        return d
    if isinstance(node, list):
        return [to_dict(x) for x in node]
    return node


def to_json(node, indent: int = 2) -> str:
    return json.dumps(to_dict(node), ensure_ascii=False, indent=indent)


def to_sexp(node) -> str:
    if isinstance(node, Node):
        parts = [type(node).__name__]
        for f in dataclasses.fields(node):
            if f.name in ("line", "col"):
                continue
            v = getattr(node, f.name)
            parts.append(to_sexp(v))
        return "(" + " ".join(parts) + ")"
    if isinstance(node, list):
        return "[" + " ".join(to_sexp(x) for x in node) + "]"
    return repr(node)
