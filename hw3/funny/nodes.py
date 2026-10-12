"""AST. Каждый узел хранит pos=(строка, столбец).
Поля ty / sig / sym заполняются семантическим анализом (аннотированный AST).
Позиция Binary - это позиция оператора, Call - позиция вызываемого выражения.
Если у вас уже есть AST из HW2 - см. README, раздел «Подключение к вашему AST»."""
from dataclasses import dataclass, field
from typing import Any, List, Optional


def node(cls):
    return dataclass(eq=False)(cls)


@node
class Node:
    pos: tuple = field(default=(0, 0), kw_only=True)


# ---- аннотации типов (синтаксис) ----
@node
class TypeAnn(Node):
    pass


@node
class NamedType(TypeAnn):
    name: str = ""

    def __str__(self):
        return self.name


@node
class ArrayTypeAnn(TypeAnn):
    elem: TypeAnn = None

    def __str__(self):
        return f"array<{self.elem}>"


@node
class FuncTypeAnn(TypeAnn):
    params: List[TypeAnn] = field(default_factory=list)
    ret: Optional[TypeAnn] = None

    def __str__(self):
        return f"func({', '.join(map(str, self.params))}) -> {self.ret or 'void'}"


# ---- объявления и операторы ----
@node
class Program(Node):
    decls: List[Node] = field(default_factory=list)


@node
class Param(Node):
    name: str = ""
    ann: Optional[TypeAnn] = None
    ty: Any = None
    sym: Any = None


@node
class FuncDecl(Node):
    name: str = ""
    params: List[Param] = field(default_factory=list)
    ret_ann: Optional[TypeAnn] = None
    body: Optional["Block"] = None
    requires: List[Any] = field(default_factory=list)
    ensures: List[Any] = field(default_factory=list)
    sig: Any = None
    sym: Any = None


@node
class VarDecl(Node):
    name: str = ""
    ann: Optional[TypeAnn] = None
    init: Optional[Node] = None
    ty: Any = None
    inferred: bool = False
    sym: Any = None


@node
class Block(Node):
    stmts: List[Node] = field(default_factory=list)


@node
class If(Node):
    cond: Any = None
    then: Optional[Block] = None
    orelse: Optional[Node] = None  # Block | If | None


@node
class While(Node):
    cond: Any = None
    body: Optional[Block] = None


@node
class Return(Node):
    value: Any = None


@node
class Assign(Node):
    target: Any = None  # Ident
    value: Any = None


@node
class ExprStmt(Node):
    expr: Any = None


# ---- выражения ----
@node
class Expr(Node):
    ty: Any = field(default=None, kw_only=True)


@node
class IntLit(Expr):
    value: int = 0


@node
class BoolLit(Expr):
    value: bool = False


@node
class StrLit(Expr):
    value: str = ""


@node
class Ident(Expr):
    name: str = ""
    sym: Any = None


@node
class Unary(Expr):
    op: str = ""
    operand: Any = None


@node
class Binary(Expr):
    op: str = ""
    left: Any = None
    right: Any = None


@node
class Call(Expr):
    callee: Any = None
    args: List[Any] = field(default_factory=list)


@node
class Index(Expr):
    array: Any = None
    index: Any = None
