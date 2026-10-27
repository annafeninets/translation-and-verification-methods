"""Аннотированный AST — вход HW4 (результат HW3).

У выражений поле `type` ('int'|'bool'|'void') уже заполнено семантическим анализом; `pos` = (строка, столбец).
Узлы с `type == "error"` или непустой `Program.errors` в IR не попадают: генерация останавливается с диагностикой.
Операторы: + - * / % < <= > >= == != and or (также принимаются && ||), унарные: - not (также !).
Интеграция с вашим HW3: сериализуйте AST в JSON (kind = имя класса из этого файла) и подайте через --ast-json,
либо напишите функцию-конвертер в эти классы.
"""
from __future__ import annotations
from dataclasses import dataclass, field
from typing import List, Optional


@dataclass
class Param:
    name: str
    type: Optional[str] = None
    pos: Optional[tuple] = None


@dataclass
class Num:
    value: int
    type: Optional[str] = None
    pos: Optional[tuple] = None


@dataclass
class Bool:
    value: bool
    type: Optional[str] = None
    pos: Optional[tuple] = None


@dataclass
class Name:
    name: str
    type: Optional[str] = None
    pos: Optional[tuple] = None


@dataclass
class BinOp:
    op: str
    left: object
    right: object
    type: Optional[str] = None
    pos: Optional[tuple] = None


@dataclass
class UnOp:
    op: str
    operand: object
    type: Optional[str] = None
    pos: Optional[tuple] = None


@dataclass
class Call:
    name: str
    args: list = field(default_factory=list)
    type: Optional[str] = None
    pos: Optional[tuple] = None


@dataclass
class VarDecl:
    name: str
    type: Optional[str] = None
    init: Optional[object] = None
    pos: Optional[tuple] = None


@dataclass
class Assign:
    name: str
    value: object
    pos: Optional[tuple] = None


@dataclass
class If:
    cond: object
    then: object
    orelse: Optional[object] = None
    pos: Optional[tuple] = None


@dataclass
class While:
    cond: object
    body: object
    pos: Optional[tuple] = None


@dataclass
class Return:
    value: Optional[object] = None
    pos: Optional[tuple] = None


@dataclass
class ExprStmt:
    expr: object
    pos: Optional[tuple] = None


@dataclass
class Block:
    stmts: list = field(default_factory=list)
    pos: Optional[tuple] = None


@dataclass
class FuncDecl:
    name: str
    params: List[Param]
    ret_type: Optional[str] = "void"
    body: Optional[Block] = None
    result: Optional[Param] = None          # именованный результат: returns r[: type]
    pos: Optional[tuple] = None


@dataclass
class Program:
    funcs: List[FuncDecl]
    errors: list = field(default_factory=list)


NODES = {c.__name__: c for c in (Param, Num, Bool, Name, BinOp, UnOp, Call, VarDecl, Assign,
                                 If, While, Return, ExprStmt, Block, FuncDecl, Program)}


def from_dict(d):
    """JSON -> AST: {"kind": "BinOp", "op": "+", "left": {...}, "right": {...}, "type": "int"}"""
    if isinstance(d, list):
        return [from_dict(x) for x in d]
    if isinstance(d, dict) and "kind" in d:
        cls = NODES[d["kind"]]
        return cls(**{k: from_dict(v) for k, v in d.items() if k != "kind"})
    return d
