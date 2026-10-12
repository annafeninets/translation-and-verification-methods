"""Типы языка и унификация.

Поддерживаемые типы: int, bool, string, void и функциональные func(T1,..)->R.
ERROR  - «отравленный» тип: уже была ошибка, каскадные ошибки не выдаём.
ANY    - только для параметров встроенных функций (print).
"""
from dataclasses import dataclass


@dataclass(frozen=True)
class Prim:
    name: str

    def __str__(self):
        return self.name


@dataclass(frozen=True)
class ArrayT:
    elem: object

    def __str__(self):
        return f"array<{self.elem}>"


@dataclass(frozen=True)
class FuncT:
    params: tuple
    ret: object

    def __str__(self):
        return f"func({', '.join(map(str, self.params))}) -> {self.ret}"


INT, BOOL, STRING, VOID = Prim("int"), Prim("bool"), Prim("string"), Prim("void")
ERROR, ANY = Prim("<error>"), Prim("any")
PRIMS = {"int": INT, "bool": BOOL, "string": STRING, "void": VOID}


def unify(a, b):
    """Совместимы ли типы a и b (структурное равенство; ERROR/ANY совместимы со всем)."""
    if a == ERROR or b == ERROR or a == ANY or b == ANY:
        return True
    if isinstance(a, ArrayT) and isinstance(b, ArrayT):
        return unify(a.elem, b.elem)
    if isinstance(a, FuncT) and isinstance(b, FuncT):
        return (len(a.params) == len(b.params)
                and all(unify(x, y) for x, y in zip(a.params, b.params))
                and unify(a.ret, b.ret))
    return a == b
