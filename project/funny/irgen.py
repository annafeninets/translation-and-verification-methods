"""Генерация IR из аннотированного AST.

Нумерация: темпы t1, t2, … уникальны внутри функции; метки L1, L2, … — глобально по программе.
Узлы с ошибками типов (type == "error", непустой Program.errors) в IR не попадают: CompileError с диагностикой.
"""
from __future__ import annotations
import dataclasses
from . import ast_nodes as A
from .diagnostics import Diagnostic, CompileError
from .ir import (ARITH, REL, TEMP_RE, TERMINATORS, Const, Var, Temp, Function, Program,
                 mk_copy, mk_binop, mk_unop, mk_cond, mk_goto, mk_label, mk_call, mk_return)

NORM = {"&&": "and", "||": "or", "!": "not"}


def nop(op):
    return NORM.get(op, op)


def _pos(n):
    p = getattr(n, "pos", None)
    return tuple(p)[:2] if p else (0, 0)


def validate(prog):
    """Проверка аннотированного AST: ошибки HW3 останавливают генерацию."""
    errs = []
    for e in getattr(prog, "errors", None) or []:
        if isinstance(e, dict):
            errs.append(Diagnostic(e.get("message", "error"), *(tuple(e.get("pos") or (0, 0))[:2])))
        else:
            errs.append(Diagnostic(str(e)))

    def walk(n):
        if isinstance(n, list):
            for x in n:
                walk(x)
        elif dataclasses.is_dataclass(n):
            if getattr(n, "type", None) == "error":
                errs.append(Diagnostic("node has type error (reported by semantic analysis)", *_pos(n)))
            for f in dataclasses.fields(n):
                walk(getattr(n, f.name))
    walk(prog.funcs)
    return errs


class Ctx:
    def __init__(self):
        self.nlbl = 0  # L0, L1, ...


class FuncGen:
    def __init__(self, fd, sigs, ctx):
        self.fd, self.sigs, self.ctx = fd, sigs, ctx
        self.code, self.types = [], {}
        self.ntmp = 0
        self.scopes, self.used = [], set()
        self.result = None

    def emit(self, ins):
        self.code.append(ins)

    def label(self, l):
        self.emit(mk_label(l))

    def goto(self, l):
        if not (self.code and self.code[-1].op in TERMINATORS):
            self.emit(mk_goto(l))

    def new_label(self):
        lab = f"L{self.ctx.nlbl}"
        self.ctx.nlbl += 1
        return lab

    def new_temp(self, ty):
        self.ntmp += 1
        t = Temp(f"t{self.ntmp}")
        self.types[str(t)] = ty
        return t

    def declare(self, name, ty):
        uniq, k = name, 0
        while uniq in self.used or TEMP_RE.fullmatch(uniq):    # затенение / конфликт с именами темпов
            k += 1
            uniq = f"{name}_{k}"
        self.used.add(uniq)
        v = Var(uniq)
        self.scopes[-1][name] = v
        self.types[uniq] = ty
        return v

    def lookup(self, name):
        for sc in reversed(self.scopes):
            if name in sc:
                return sc[name]
        raise NameError(f"undeclared variable {name}")

    def type_of(self, e):
        if getattr(e, "type", None):
            return e.type
        if isinstance(e, A.Num):
            return "int"
        if isinstance(e, A.Bool):
            return "bool"
        if isinstance(e, A.Name):
            return self.types[str(self.lookup(e.name))]
        if isinstance(e, A.BinOp):
            return "int" if nop(e.op) in ARITH else "bool"
        if isinstance(e, A.UnOp):
            return "int" if e.op == "-" else "bool"
        if isinstance(e, A.Call):
            return self.sigs[e.name]
        raise TypeError(e)

    def run(self) -> Function:
        fd = self.fd
        self.scopes.append({})
        params = [self.declare(p.name, p.type or "int") for p in fd.params]
        ret = fd.ret_type or "void"
        if fd.result is not None:
            self.result = self.declare(fd.result.name, fd.result.type or ret)
        self.stmt(fd.body)
        if not (self.code and self.code[-1].op in TERMINATORS):       # «провал» в конец функции
            self.emit(mk_return(self.result))
        return Function(fd.name, params, ret, self.code, self.types, self.result)

    def stmt(self, s):
        if isinstance(s, A.Block):
            self.scopes.append({})
            for x in s.stmts:
                self.stmt(x)
            self.scopes.pop()
        elif isinstance(s, A.VarDecl):
            ty = s.type or (self.type_of(s.init) if s.init is not None else "int")
            val = self.expr(s.init) if s.init is not None else Const(False if ty == "bool" else 0)
            v = self.declare(s.name, ty)
            self.emit(mk_copy(v, val))
        elif isinstance(s, A.Assign):
            val = self.expr(s.value)
            self.emit(mk_copy(self.lookup(s.name), val))
        elif isinstance(s, A.If):
            lt, lend = self.new_label(), self.new_label()
            lf = self.new_label() if s.orelse is not None else lend
            self.cond(s.cond, lt, lf)
            self.label(lt)
            self.stmt(s.then)
            if s.orelse is not None:
                self.goto(lend)
                self.label(lf)
                self.stmt(s.orelse)
            self.label(lend)
        elif isinstance(s, A.While):
            lc, lb, le = self.new_label(), self.new_label(), self.new_label()
            self.label(lc)
            self.cond(s.cond, lb, le)
            self.label(lb)
            self.stmt(s.body)
            self.goto(lc)
            self.label(le)
        elif isinstance(s, A.Return):
            self.emit(mk_return(self.expr(s.value) if s.value is not None else None))
        elif isinstance(s, A.ExprStmt):
            self.expr(s.expr)
        else:
            raise TypeError(s)

    def cond(self, e, lt, lf):
        """Условие как управление: cond … goto lt; goto lf (&& и || — лениво)."""
        op = nop(getattr(e, "op", None))
        if isinstance(e, A.BinOp) and op in ("and", "or"):
            mid = self.new_label()
            if op == "and":
                self.cond(e.left, mid, lf)
            else:
                self.cond(e.left, lt, mid)
            self.label(mid)
            self.cond(e.right, lt, lf)
        elif isinstance(e, A.UnOp) and op == "not":
            self.cond(e.operand, lf, lt)
        elif isinstance(e, A.Bool):
            self.emit(mk_goto(lt if e.value else lf))
        elif isinstance(e, A.BinOp) and op in REL:
            l, r = self.expr(e.left), self.expr(e.right)
            self.emit(mk_cond(op, [l, r], lt))
            self.emit(mk_goto(lf))
        else:
            self.emit(mk_cond(None, [self.expr(e)], lt))
            self.emit(mk_goto(lf))

    def expr(self, e):
        if isinstance(e, A.Num):
            return Const(e.value)
        if isinstance(e, A.Bool):
            return Const(bool(e.value))
        if isinstance(e, A.Name):
            return self.lookup(e.name)
        op = nop(getattr(e, "op", None))
        if isinstance(e, A.BinOp) and op in ("and", "or"):
            t = self.new_temp("bool")
            lt, lf, le = self.new_label(), self.new_label(), self.new_label()
            self.cond(e, lt, lf)
            self.label(lt)
            self.emit(mk_copy(t, Const(True)))
            self.emit(mk_goto(le))
            self.label(lf)
            self.emit(mk_copy(t, Const(False)))
            self.label(le)
            return t
        if isinstance(e, A.BinOp):
            l, r = self.expr(e.left), self.expr(e.right)
            t = self.new_temp(self.type_of(e))
            self.emit(mk_binop(t, op, l, r))
            return t
        if isinstance(e, A.UnOp):
            a = self.expr(e.operand)
            t = self.new_temp(self.type_of(e))
            self.emit(mk_unop(t, op, a))
            return t
        if isinstance(e, A.Call):
            args = [self.expr(a) for a in e.args]
            rt = self.sigs[e.name]
            if rt == "void":
                self.emit(mk_call(None, e.name, args))
                return None
            t = self.new_temp(rt)
            self.emit(mk_call(t, e.name, args))
            return t
        raise TypeError(e)


def generate(prog: A.Program) -> Program:
    errs = validate(prog)
    if errs:
        raise CompileError(errs)
    sigs = {f.name: (f.ret_type or "void") for f in prog.funcs}
    ctx = Ctx()
    return Program({f.name: FuncGen(f, sigs, ctx).run() for f in prog.funcs})
