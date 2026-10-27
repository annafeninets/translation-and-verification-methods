"""Формат IR HW4 — контракт с кодогеном.

Операнды: Const (int/bool), Var (переменная), Temp (временная t1, t2, ...), метка (строка L1, L2, ...).
Восемь классов инструкций (текст  |  JSON):

  copy    b = a                      {"op":"copy","dst":O,"src":O}
  binop   t1 = a + b                 {"op":"binop","operator":"+","dst":O,"left":O,"right":O}
  unop    t2 = -a  |  t2 = not a     {"op":"unop","operator":"-"|"not","dst":O,"arg":O}
  cond    if x > 0 goto L1           {"op":"cond","operator":">","left":O,"right":O,"target":"L1"}
          if c goto L1               {"op":"cond","operator":null,"left":O,"right":null,"target":"L1"}
  goto    goto L2                    {"op":"goto","target":"L2"}
  label   L1:                        {"op":"label","name":"L1"}
  call    t3 = call f, 2, a, b       {"op":"call","dst":O|null,"callee":"f","nargs":2,"args":[O,O]}
  return  return r | return          {"op":"return","value":O|null}

Операнд в JSON: {"const":6} | {"var":"x"} | {"temp":"t1"}.
Правило ветвления: `cond` всегда сразу сопровождается `goto` на ложную ветку (пара cond+goto — двухстороннее
ветвление; goto после cond не начинает нового базового блока).
Семантика: int — 32 бита с переполнением; `/` и `%` — усечение к нулю (как idiv/irem в JVM).
"""
from __future__ import annotations
import re
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Union

ARITH = ("+", "-", "*", "/", "%")
REL = ("<", "<=", ">", ">=", "==", "!=")
BINOPS = set(ARITH) | set(REL)
COMMUTATIVE = {"+", "*", "==", "!="}
COMPUTE = {"copy", "binop", "unop", "call"}       # «вычислительные» инструкции (метрика из презентации)
TERMINATORS = {"goto", "return"}
TEMP_RE = re.compile(r"t\d+")


def wrap32(x: int) -> int:
    return ((x + 2 ** 31) % 2 ** 32) - 2 ** 31


class Const:
    __slots__ = ("value",)

    def __init__(self, value):
        object.__setattr__(self, "value", value)

    def _key(self):
        return (isinstance(self.value, bool), self.value)

    def __eq__(self, o):
        return isinstance(o, Const) and self._key() == o._key()

    def __hash__(self):
        return hash(self._key())

    def __repr__(self):
        return f"Const({self})"

    def __str__(self):
        if isinstance(self.value, bool):
            return "true" if self.value else "false"
        return str(self.value)


@dataclass(frozen=True)
class Var:
    name: str

    def __str__(self):
        return self.name


@dataclass(frozen=True)
class Temp:
    name: str            # "t1"

    def __str__(self):
        return self.name


Operand = Union[Const, Var, Temp]


def is_reg(o) -> bool:
    return isinstance(o, (Var, Temp))


def op_to_json(o):
    if o is None:
        return None
    if isinstance(o, Const):
        return {"const": o.value}
    if isinstance(o, Temp):
        return {"temp": o.name}
    return {"var": o.name}


def op_from_json(d):
    if d is None:
        return None
    if "const" in d:
        return Const(d["const"])
    if "temp" in d:
        return Temp(d["temp"])
    return Var(d["var"])


def eval_binop(op: str, a, b):
    """Единая семантика операций (свёртка констант и интерпретатор)."""
    if op == "+":
        return wrap32(a + b)
    if op == "-":
        return wrap32(a - b)
    if op == "*":
        return wrap32(a * b)
    if op in ("/", "%"):
        if b == 0:
            raise ZeroDivisionError("division by zero")
        q = abs(a) // abs(b)
        if (a < 0) != (b < 0):
            q = -q
        return wrap32(q) if op == "/" else wrap32(a - b * q)
    return {"<": a < b, "<=": a <= b, ">": a > b, ">=": a >= b, "==": a == b, "!=": a != b}[op]


def eval_unop(op: str, a):
    return wrap32(-a) if op == "-" else (not a)


@dataclass
class Instr:
    op: str                                   # copy|binop|unop|cond|goto|label|call|return
    dst: Optional[Operand] = None
    operator: Optional[str] = None
    args: List[Operand] = field(default_factory=list)
    target: Optional[str] = None              # метка: cond/goto — куда, label — имя
    callee: Optional[str] = None

    def copy(self) -> "Instr":
        return Instr(self.op, self.dst, self.operator, list(self.args), self.target, self.callee)

    def defs(self):
        return [self.dst] if self.dst is not None else []

    def uses(self):
        return [a for a in self.args if is_reg(a)]

    @property
    def is_terminator(self):
        return self.op in TERMINATORS

    def __str__(self):
        o, a = self.op, self.args
        if o == "copy":
            return f"{self.dst} = {a[0]}"
        if o == "binop":
            return f"{self.dst} = {a[0]} {self.operator} {a[1]}"
        if o == "unop":
            return f"{self.dst} = {'-' if self.operator == '-' else 'not '}{a[0]}"
        if o == "cond":
            if len(a) == 2:
                return f"if {a[0]} {self.operator} {a[1]} goto {self.target}"
            return f"if {a[0]} goto {self.target}"
        if o == "goto":
            return f"goto {self.target}"
        if o == "label":
            return f"{self.target}:"
        if o == "call":
            s = f"call {self.callee}, {len(a)}" + "".join(f", {x}" for x in a)
            return f"{self.dst} = {s}" if self.dst is not None else s
        if o == "return":
            return "return" + (f" {a[0]}" if a else "")
        raise ValueError(o)

    def to_dict(self):
        o, a = self.op, self.args
        if o == "copy":
            return {"op": o, "dst": op_to_json(self.dst), "src": op_to_json(a[0])}
        if o == "binop":
            return {"op": o, "operator": self.operator, "dst": op_to_json(self.dst),
                    "left": op_to_json(a[0]), "right": op_to_json(a[1])}
        if o == "unop":
            return {"op": o, "operator": self.operator, "dst": op_to_json(self.dst),
                    "arg": op_to_json(a[0])}
        if o == "cond":
            return {"op": o, "operator": self.operator, "left": op_to_json(a[0]),
                    "right": op_to_json(a[1]) if len(a) == 2 else None, "target": self.target}
        if o == "goto":
            return {"op": o, "target": self.target}
        if o == "label":
            return {"op": o, "name": self.target}
        if o == "call":
            return {"op": o, "dst": op_to_json(self.dst), "callee": self.callee,
                    "nargs": len(a), "args": [op_to_json(x) for x in a]}
        if o == "return":
            return {"op": o, "value": op_to_json(a[0]) if a else None}
        raise ValueError(o)

    @staticmethod
    def from_dict(d):
        o, f = d["op"], op_from_json
        if o == "copy":
            return mk_copy(f(d["dst"]), f(d["src"]))
        if o == "binop":
            return mk_binop(f(d["dst"]), d["operator"], f(d["left"]), f(d["right"]))
        if o == "unop":
            return mk_unop(f(d["dst"]), d["operator"], f(d["arg"]))
        if o == "cond":
            args = [f(d["left"])] + ([f(d["right"])] if d.get("right") is not None else [])
            return mk_cond(d.get("operator"), args, d["target"])
        if o == "goto":
            return mk_goto(d["target"])
        if o == "label":
            return mk_label(d["name"])
        if o == "call":
            return mk_call(f(d.get("dst")), d["callee"], [f(x) for x in d.get("args", [])])
        if o == "return":
            return mk_return(f(d.get("value")))
        raise ValueError(o)


def mk_copy(d, a): return Instr("copy", dst=d, args=[a])
def mk_binop(d, op, a, b): return Instr("binop", dst=d, operator=op, args=[a, b])
def mk_unop(d, op, a): return Instr("unop", dst=d, operator=op, args=[a])
def mk_cond(op, args, target): return Instr("cond", operator=op, args=list(args), target=target)
def mk_goto(t): return Instr("goto", target=t)
def mk_label(n): return Instr("label", target=n)
def mk_call(d, callee, args): return Instr("call", dst=d, args=list(args), callee=callee)
def mk_return(v=None): return Instr("return", args=[v] if v is not None else [])


@dataclass
class Function:
    name: str
    params: List[Var]
    ret_type: str
    body: List[Instr]
    types: Dict[str, str] = field(default_factory=dict)      # str(операнд) -> int|bool
    result: Optional[Var] = None                             # именованный результат (returns r)

    def with_body(self, body) -> "Function":
        return Function(self.name, self.params, self.ret_type, body, dict(self.types), self.result)

    def instr_count(self) -> int:
        """Метрика из презентации: copy/binop/unop/call (без меток, переходов и return)."""
        return sum(1 for i in self.body if i.op in COMPUTE)

    def total_count(self) -> int:
        return sum(1 for i in self.body if i.op != "label")

    def temps(self):
        s = set()
        for i in self.body:
            for o in i.defs() + i.uses():
                if isinstance(o, Temp):
                    s.add(o)
        return s

    def header(self):
        ps = ", ".join(f"{p}: {self.types.get(str(p), 'int')}" for p in self.params)
        ret = ""
        if self.ret_type != "void":
            ret = f" returns {self.result}: {self.ret_type}" if self.result else f" returns {self.ret_type}"
        return f"function {self.name}({ps}){ret}"

    def __str__(self):
        lines = [self.header() + " {"]
        for i in self.body:
            lines.append(str(i) if i.op == "label" else "  " + str(i))
        lines.append("}")
        return "\n".join(lines)

    def to_dict(self):
        ty = lambda n: self.types.get(str(n), "int")
        return {"name": self.name,
                "params": [{"name": str(p), "type": ty(p)} for p in self.params],
                "ret_type": self.ret_type,
                "result": {"name": str(self.result), "type": ty(self.result)} if self.result else None,
                "types": self.types,
                "body": [i.to_dict() for i in self.body]}

    @staticmethod
    def from_dict(d):
        res = Var(d["result"]["name"]) if d.get("result") else None
        return Function(d["name"], [Var(p["name"]) for p in d["params"]], d["ret_type"],
                        [Instr.from_dict(i) for i in d["body"]], dict(d.get("types", {})), res)


@dataclass
class Program:
    funcs: Dict[str, Function] = field(default_factory=dict)

    def __str__(self):
        return "\n\n".join(str(f) for f in self.funcs.values())

    def to_dict(self):
        return {"functions": [f.to_dict() for f in self.funcs.values()]}

    @staticmethod
    def from_dict(d):
        return Program({f["name"]: Function.from_dict(f) for f in d["functions"]})
