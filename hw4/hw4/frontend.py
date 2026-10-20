"""Демо-фронтенд: лексер + парсер + семантика (замена HW1–HW3 для запуска и тестов).

Язык презентации:
    function f(x) returns r { let a = 2 * 3; r = x + a; if (x > 0) { return r; } return 0; }
Допустимы типы: function f(x: int) returns r: int, function g(a: int) returns bool, function h(x: int) {…} (void).
Типы int / bool; неуказанный тип параметра/результата — int. Ошибки печатаются как `error: <что> at L:C`.
Настоящий вход HW4 — аннотированный AST из вашего HW3 (см. ast_nodes.py, --ast-json).
"""
from __future__ import annotations
import re
from . import ast_nodes as A
from .diagnostics import Diagnostic, CompileError

KEYWORDS = {"function", "returns", "let", "if", "else", "while", "return", "true", "false",
            "and", "or", "not", "int", "bool"}
TYPES = {"int", "bool"}
TOKEN_RE = re.compile(
    r"(?P<ws>[ \t\r]+)|(?P<nl>\n)|(?P<comment>//[^\n]*)|(?P<num>\d+)|(?P<id>[A-Za-z_]\w*)"
    r"|(?P<op>&&|\|\||==|!=|<=|>=|[-+*/%<>=!(){};:,])")
PREC = {"or": 1, "||": 1, "and": 2, "&&": 2, "==": 3, "!=": 3, "<": 4, "<=": 4, ">": 4, ">=": 4,
        "+": 5, "-": 5, "*": 6, "/": 6, "%": 6}
NORM = {"&&": "and", "||": "or", "!": "not"}


class Tok:
    __slots__ = ("kind", "text", "line", "col")

    def __init__(self, kind, text, line, col):
        self.kind, self.text, self.line, self.col = kind, text, line, col


def tokenize(src):
    toks, pos, line, col = [], 0, 1, 1
    while pos < len(src):
        m = TOKEN_RE.match(src, pos)
        if not m:
            raise CompileError([Diagnostic(f"unexpected character {src[pos]!r}", line, col)])
        kind, text = m.lastgroup, m.group()
        if kind == "nl":
            line, col = line + 1, 1
        elif kind in ("ws", "comment"):
            col += len(text)
        else:
            toks.append(Tok("kw" if kind == "id" and text in KEYWORDS else kind, text, line, col))
            col += len(text)
        pos = m.end()
    toks.append(Tok("eof", "<eof>", line, col))
    return toks


class Parser:
    def __init__(self, toks):
        self.t, self.i = toks, 0

    @property
    def cur(self):
        return self.t[self.i]

    def look(self, k=1):
        return self.t[min(self.i + k, len(self.t) - 1)]

    def err(self, msg, tok=None):
        tok = tok or self.cur
        raise CompileError([Diagnostic(msg, tok.line, tok.col)])

    def next(self):
        tok = self.cur
        self.i += 1
        return tok

    def is_(self, kind, text=None, tok=None):
        tok = tok or self.cur
        return tok.kind == kind and (text is None or tok.text == text)

    def accept(self, kind, text=None):
        if self.is_(kind, text):
            return self.next()
        return None

    def expect(self, kind, text=None, what=None):
        if not self.is_(kind, text):
            self.err(f"expected {what or repr(text)}, found '{self.cur.text}'")
        return self.next()

    def pos(self, tok):
        return (tok.line, tok.col)

    # --- структура
    def program(self):
        funcs = []
        while self.cur.kind != "eof":
            funcs.append(self.function())
        return A.Program(funcs)

    def parse_type(self):
        tok = self.cur
        if tok.kind == "kw" and tok.text in TYPES:
            self.next()
            return tok.text
        self.err(f"unknown or unsupported type '{tok.text}'")

    def function(self):
        start = self.expect("kw", "function", "'function'")
        name = self.expect("id", what="function name").text
        self.expect("op", "(")
        params = []
        while not self.is_("op", ")"):
            pt = self.expect("id", what="parameter name")
            ty = self.parse_type() if self.accept("op", ":") else None
            params.append(A.Param(pt.text, ty, self.pos(pt)))
            if not self.accept("op", ","):
                break
        self.expect("op", ")")
        ret, result = "void", None
        if self.accept("kw", "returns"):
            if self.cur.kind == "kw" and self.cur.text in TYPES and not self.is_("op", ":", self.look()):
                ret = self.parse_type()
            else:
                rt = self.expect("id", what="result name or type")
                ty = self.parse_type() if self.accept("op", ":") else None
                result, ret = A.Param(rt.text, ty, self.pos(rt)), ty
        return A.FuncDecl(name, params, ret, self.block(), result, self.pos(start))

    def block(self):
        start = self.expect("op", "{")
        stmts = []
        while not self.is_("op", "}"):
            if self.cur.kind == "eof":
                self.err("expected '}', found end of file")
            stmts.append(self.stmt())
        self.expect("op", "}")
        return A.Block(stmts, self.pos(start))

    def stmt(self):
        tok = self.cur
        if self.is_("op", "{"):
            return self.block()
        if self.accept("kw", "let"):
            nm = self.expect("id", what="variable name")
            ty = self.parse_type() if self.accept("op", ":") else None
            init = self.expr() if self.accept("op", "=") else None
            self.expect("op", ";")
            return A.VarDecl(nm.text, ty, init, self.pos(nm))
        if self.accept("kw", "if"):
            self.expect("op", "(")
            c = self.expr()
            self.expect("op", ")")
            th = self.stmt()
            el = self.stmt() if self.accept("kw", "else") else None
            return A.If(c, th, el, self.pos(tok))
        if self.accept("kw", "while"):
            self.expect("op", "(")
            c = self.expr()
            self.expect("op", ")")
            return A.While(c, self.stmt(), self.pos(tok))
        if self.accept("kw", "return"):
            v = None if self.is_("op", ";") else self.expr()
            self.expect("op", ";")
            return A.Return(v, self.pos(tok))
        if tok.kind == "id" and self.is_("op", "=", self.look()):
            self.next()
            self.next()
            v = self.expr()
            self.expect("op", ";")
            return A.Assign(tok.text, v, self.pos(tok))
        e = self.expr()
        self.expect("op", ";")
        return A.ExprStmt(e, self.pos(tok))

    # --- выражения
    def expr(self, minp=1):
        left = self.unary()
        while True:
            c = self.cur
            if c.kind in ("op", "kw") and c.text in PREC and PREC[c.text] >= minp:
                self.next()
                right = self.expr(PREC[c.text] + 1)
                left = A.BinOp(NORM.get(c.text, c.text), left, right, pos=self.pos(c))
            else:
                return left

    def unary(self):
        c = self.cur
        if (c.kind == "op" and c.text in ("-", "!")) or self.is_("kw", "not"):
            self.next()
            return A.UnOp("-" if c.text == "-" else "not", self.unary(), pos=self.pos(c))
        return self.primary()

    def primary(self):
        c = self.next()
        if c.kind == "num":
            return A.Num(int(c.text), pos=self.pos(c))
        if c.kind == "kw" and c.text in ("true", "false"):
            return A.Bool(c.text == "true", pos=self.pos(c))
        if c.kind == "id":
            if self.accept("op", "("):
                args = []
                while not self.is_("op", ")"):
                    args.append(self.expr())
                    if not self.accept("op", ","):
                        break
                self.expect("op", ")")
                return A.Call(c.text, args, pos=self.pos(c))
            return A.Name(c.text, pos=self.pos(c))
        if c.kind == "op" and c.text == "(":
            e = self.expr()
            self.expect("op", ")")
            return e
        self.err(f"unexpected '{c.text}' in expression", c)


class Sema:
    """Семантика: таблицы символов, типизация, диагностика; аннотирует AST (поле type)."""

    def __init__(self, prog):
        self.prog, self.errs, self.sigs, self.scopes, self.fn = prog, [], {}, [], None

    def err(self, msg, pos):
        line, col = pos or (0, 0)
        self.errs.append(Diagnostic(msg, line, col))

    def run(self):
        for f in self.prog.funcs:
            for p in f.params:
                p.type = p.type or "int"
            if f.result is not None:
                f.result.type = f.result.type or "int"
                f.ret_type = f.result.type
            if f.name in self.sigs:
                self.err(f"function '{f.name}' is already defined", f.pos)
            self.sigs[f.name] = ([p.type for p in f.params], f.ret_type)
        for f in self.prog.funcs:
            self.func(f)
        return sorted(self.errs, key=lambda d: (d.line, d.col))

    def declare(self, name, ty, pos):
        if name in self.scopes[-1]:
            self.err(f"variable '{name}' is already declared in this scope", pos)
        self.scopes[-1][name] = ty

    def lookup(self, name):
        for sc in reversed(self.scopes):
            if name in sc:
                return sc[name]
        return None

    def func(self, f):
        self.fn, self.scopes = f, [{}]
        for p in f.params:
            self.declare(p.name, p.type, p.pos)
        if f.result is not None:
            self.declare(f.result.name, f.result.type, f.result.pos)
        for s in f.body.stmts:
            self.stmt(s)
        if f.ret_type != "void" and f.result is None and not self.always_returns(f.body):
            self.err(f"function '{f.name}' may end without return", f.pos)

    def always_returns(self, s):
        if isinstance(s, A.Return):
            return True
        if isinstance(s, A.Block):
            return any(self.always_returns(x) for x in s.stmts)
        if isinstance(s, A.If):
            return s.orelse is not None and self.always_returns(s.then) and self.always_returns(s.orelse)
        return False

    def val(self, e):
        t = self.expr(e)
        if t == "void":
            self.err("function without a result used as a value", getattr(e, "pos", None))
            e.type = t = "error"
        return t

    def cond(self, e, what):
        t = self.val(e)
        if t not in ("bool", "error"):
            self.err(f"{what} must be bool, got {t}", getattr(e, "pos", None))

    def stmt(self, s):
        if isinstance(s, A.Block):
            self.scopes.append({})
            for x in s.stmts:
                self.stmt(x)
            self.scopes.pop()
        elif isinstance(s, A.VarDecl):
            it = self.val(s.init) if s.init is not None else None
            if s.type is None:
                if it is None:
                    self.err(f"cannot infer type of '{s.name}': add a type or an initializer", s.pos)
                    s.type = "error"
                else:
                    s.type = it
            elif it not in (None, "error") and it != s.type:
                self.err(f"cannot initialize '{s.name}' of type {s.type} with {it}", s.pos)
            self.declare(s.name, s.type, s.pos)
        elif isinstance(s, A.Assign):
            vt, rt = self.lookup(s.name), self.val(s.value)
            if vt is None:
                self.err(f"undefined variable '{s.name}'", s.pos)
            elif rt != "error" and vt != "error" and rt != vt:
                self.err(f"cannot assign {rt} to '{s.name}' of type {vt}", s.pos)
        elif isinstance(s, A.If):
            self.cond(s.cond, "condition of 'if'")
            self.stmt(s.then)
            if s.orelse is not None:
                self.stmt(s.orelse)
        elif isinstance(s, A.While):
            self.cond(s.cond, "condition of 'while'")
            self.stmt(s.body)
        elif isinstance(s, A.Return):
            ret = self.fn.ret_type
            if s.value is None:
                if ret != "void":
                    self.err(f"'return' without value in function returning {ret}", s.pos)
            else:
                t = self.val(s.value)
                if ret == "void":
                    self.err("void function cannot return a value", s.pos)
                elif t not in ("error", ret):
                    self.err(f"return type mismatch: expected {ret}, got {t}", s.pos)
        elif isinstance(s, A.ExprStmt):
            self.expr(s.expr)

    def expr(self, e):
        if isinstance(e, A.Num):
            e.type = "int"
        elif isinstance(e, A.Bool):
            e.type = "bool"
        elif isinstance(e, A.Name):
            t = self.lookup(e.name)
            if t is None:
                self.err(f"undefined variable '{e.name}'", e.pos)
                t = "error"
            e.type = t
        elif isinstance(e, A.UnOp):
            t = self.val(e.operand)
            want = "int" if e.op == "-" else "bool"
            if t != "error" and t != want:
                self.err(f"operator '{e.op}' requires {want}, got {t}", e.pos)
                t = "error"
            e.type = want if t != "error" else "error"
        elif isinstance(e, A.BinOp):
            lt, rt = self.val(e.left), self.val(e.right)
            op = e.op
            res = "int" if op in ("+", "-", "*", "/", "%") else "bool"
            if "error" in (lt, rt):
                res = "error"
            elif op in ("and", "or"):
                if lt != "bool" or rt != "bool":
                    self.err(f"operator '{op}' requires bool operands, got {lt} and {rt}", e.pos)
                    res = "error"
            elif op in ("==", "!="):
                if lt != rt:
                    self.err(f"operands of '{op}' must have the same type, got {lt} and {rt}", e.pos)
                    res = "error"
            elif lt != "int" or rt != "int":
                self.err(f"operator '{op}' requires int operands, got {lt} and {rt}", e.pos)
                res = "error"
            e.type = res
        elif isinstance(e, A.Call):
            sig = self.sigs.get(e.name)
            ats = [self.val(a) for a in e.args]
            if sig is None:
                self.err(f"undefined function '{e.name}'", e.pos)
                e.type = "error"
            else:
                pts, ret = sig
                if len(pts) != len(ats):
                    self.err(f"function '{e.name}' expects {len(pts)} argument(s), got {len(ats)}", e.pos)
                else:
                    for i, (pt, at) in enumerate(zip(pts, ats)):
                        if at not in ("error", pt):
                            self.err(f"argument {i + 1} of '{e.name}': expected {pt}, got {at}", e.args[i].pos)
                e.type = ret
        return e.type


def parse_program(src):
    return Parser(tokenize(src)).program()


def compile_source(src):
    """Исходник -> аннотированный AST; при ошибках CompileError со списком `error: … at L:C`."""
    prog = parse_program(src)
    errs = Sema(prog).run()
    if errs:
        raise CompileError(errs)
    return prog
