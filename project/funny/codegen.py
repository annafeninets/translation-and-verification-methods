"""Кодогенерация IR (HW4) → JVM байт-код (Jasmin-синтаксис или прямой class).

Контракт (из памятки проекта):
  copy x = y          → iload / istore
  binop (+ - *)       → iadd / isub / imul
  unop (−x)           → ineg
  cond / goto         → if_icmp* / goto
  label               → L_n:
  call                → invokestatic
  return              → ireturn
  массивы             → ImmutableIntArray (get / length / with / of)

Ограничения прототипа (T1): выражения, присваивания, if/while.
Полная версия (Финал): вызовы, массивы, обессахаривание обновлений.
"""
from __future__ import annotations
from typing import Dict, List, Optional, Text, IO
from .ir import (
    Const, Var, Temp, Operand, Instr, Function, Program,
    is_reg, ARITH, REL
)


class CodegenError(Exception):
    pass


class JasminEmitter:
    """Генерирует текст Jasmin (.j) для одного модуля Funny → один public final класс."""

    def __init__(self, class_name: str = "Main", runtime: str = "ImmutableIntArray"):
        self.class_name = class_name
        self.runtime = runtime
        self.lines: List[str] = []
        self.local_map: Dict[str, int] = {}   # operand str → local index
        self.next_local = 0
        self.max_stack = 8
        self.max_locals = 0
        self.label_counter = 0

    def emit(self, *parts: str) -> None:
        self.lines.append(" ".join(str(p) for p in parts if p is not None))

    def comment(self, text: str) -> None:
        self.lines.append(f"  ; {text}")

    def alloc_local(self, name: str) -> int:
        if name not in self.local_map:
            self.local_map[name] = self.next_local
            self.next_local += 1
            self.max_locals = max(self.max_locals, self.next_local)
        return self.local_map[name]

    def reg_index(self, op: Operand) -> int:
        key = str(op)
        return self.alloc_local(key)

    def load(self, op: Operand) -> None:
        if isinstance(op, Const):
            v = op.value
            if isinstance(v, bool):
                self.emit("  iconst_1" if v else "  iconst_0")
            elif v in (-1, 0, 1, 2, 3, 4, 5):
                self.emit(f"  iconst_{v}" if v >= 0 else "  iconst_m1")
            elif -128 <= v <= 127:
                self.emit(f"  bipush {v}")
            elif -32768 <= v <= 32767:
                self.emit(f"  sipush {v}")
            else:
                self.emit(f"  ldc {v}")
        else:
            idx = self.reg_index(op)
            if idx <= 3:
                self.emit(f"  iload_{idx}")
            else:
                self.emit(f"  iload {idx}")

    def store(self, op: Operand) -> None:
        if not is_reg(op):
            raise CodegenError(f"cannot store into non-reg {op}")
        idx = self.reg_index(op)
        if idx <= 3:
            self.emit(f"  istore_{idx}")
        else:
            self.emit(f"  istore {idx}")

    def emit_function(self, fn: Function) -> None:
        # reset per-function
        self.local_map.clear()
        self.next_local = 0
        # params occupy first locals
        for p in fn.params:
            self.alloc_local(str(p))
        # named result if any
        if fn.result is not None:
            self.alloc_local(str(fn.result))

        # method descriptor: all int for now (arrays later)
        nparams = len(fn.params)
        desc = "(" + ("I" * nparams) + ")I"   # упрощённо: один int return
        if fn.ret_type == "void":
            desc = "(" + ("I" * nparams) + ")V"

        self.emit(f".method public static {fn.name}{desc}")
        self.emit(f"  .limit stack {self.max_stack}")
        # max_locals will be patched after body
        limit_pos = len(self.lines)
        self.emit("  .limit locals PLACEHOLDER")

        for instr in fn.body:
            self.emit_instr(instr)

        # if no explicit return at end, add default
        if not fn.body or fn.body[-1].op != "return":
            if fn.ret_type != "void":
                self.emit("  iconst_0")
                self.emit("  ireturn")
            else:
                self.emit("  return")

        self.lines[limit_pos] = f"  .limit locals {max(self.next_local, 1)}"
        self.emit(".end method")
        self.emit("")

    def emit_instr(self, i: Instr) -> None:
        op = i.op
        if op == "label":
            self.emit(f"{i.target}:")
            return
        if op == "copy":
            self.load(i.args[0])
            self.store(i.dst)
            return
        if op == "binop":
            self.load(i.args[0])
            self.load(i.args[1])
            o = i.operator
            if o == "+":
                self.emit("  iadd")
            elif o == "-":
                self.emit("  isub")
            elif o == "*":
                self.emit("  imul")
            elif o == "/":
                self.emit("  idiv")
            elif o == "%":
                self.emit("  irem")
            elif o in REL:
                # сравнение → 0/1
                # if_icmpXX true_label; iconst_0; goto end; true: iconst_1; end:
                t = f"LCMP_T_{self.label_counter}"
                e = f"LCMP_E_{self.label_counter}"
                self.label_counter += 1
                cmp_map = {
                    "==": "if_icmpeq", "!=": "if_icmpne",
                    "<": "if_icmplt", "<=": "if_icmple",
                    ">": "if_icmpgt", ">=": "if_icmpge",
                }
                self.emit(f"  {cmp_map[o]} {t}")
                self.emit("  iconst_0")
                self.emit(f"  goto {e}")
                self.emit(f"{t}:")
                self.emit("  iconst_1")
                self.emit(f"{e}:")
            else:
                raise CodegenError(f"unsupported binop {o}")
            if i.dst is not None:
                self.store(i.dst)
            return
        if op == "unop":
            self.load(i.args[0])
            if i.operator == "-":
                self.emit("  ineg")
            elif i.operator == "not":
                # 0 → 1, nonzero → 0
                t = f"LNOT_T_{self.label_counter}"
                e = f"LNOT_E_{self.label_counter}"
                self.label_counter += 1
                self.emit(f"  ifeq {t}")
                self.emit("  iconst_0")
                self.emit(f"  goto {e}")
                self.emit(f"{t}:")
                self.emit("  iconst_1")
                self.emit(f"{e}:")
            else:
                raise CodegenError(f"unsupported unop {i.operator}")
            if i.dst is not None:
                self.store(i.dst)
            return
        if op == "cond":
            # if left op right goto target
            if len(i.args) == 2 and i.operator:
                self.load(i.args[0])
                self.load(i.args[1])
                cmp_map = {
                    "==": "if_icmpeq", "!=": "if_icmpne",
                    "<": "if_icmplt", "<=": "if_icmple",
                    ">": "if_icmpgt", ">=": "if_icmpge",
                }
                self.emit(f"  {cmp_map[i.operator]} {i.target}")
            else:
                # if c goto target (c is bool/int)
                self.load(i.args[0])
                self.emit(f"  ifne {i.target}")
            return
        if op == "goto":
            self.emit(f"  goto {i.target}")
            return
        if op == "call":
            for a in i.args:
                self.load(a)
            # assume static method in same class, all int
            n = len(i.args)
            desc = "(" + ("I" * n) + ")I"
            self.emit(f"  invokestatic {self.class_name}/{i.callee}{desc}")
            if i.dst is not None:
                self.store(i.dst)
            return
        if op == "return":
            if i.args:
                self.load(i.args[0])
                self.emit("  ireturn")
            else:
                self.emit("  return")
            return
        raise CodegenError(f"unsupported IR op: {op}")

    def emit_class(self, prog: Program, source_name: str = "Funny") -> str:
        self.lines = []
        self.emit(f"; Generated from {source_name}")
        self.emit(f".source {source_name}")
        self.emit(f".class public final {self.class_name}")
        self.emit(".super java/lang/Object")
        self.emit("")
        # default constructor (not used, but required by some tools)
        self.emit(".method public <init>()V")
        self.emit("  aload_0")
        self.emit("  invokespecial java/lang/Object/<init>()V")
        self.emit("  return")
        self.emit(".end method")
        self.emit("")

        for name, fn in prog.funcs.items():
            self.emit_function(fn)

        return "\n".join(self.lines) + "\n"


def generate_jasmin(prog: Program, class_name: str = "Main") -> str:
    em = JasminEmitter(class_name=class_name)
    return em.emit_class(prog)


def write_jasmin(prog: Program, path: str, class_name: str = "Main") -> None:
    text = generate_jasmin(prog, class_name)
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)
