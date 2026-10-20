"""Мини-фронтенд для демонстрации и тестов (заменяет парсер HW2 + семантику HW3).
Синтаксис:
  func name(a: int, b: bool): int { var x: int = a + 1; x = x * 2; if (c) {...} else {...}
                                    while (cond) {...} return x; }
"""
import re
from . import ast_nodes as A

PREC = {"||": 1, "&&": 2, "==": 3, "!=": 3, "<": 4, "<=": 4, ">": 4, ">=": 4,
        "+": 5, "-": 5, "*": 6, "/": 6, "%": 6}
TOK = re.compile(r"\s*(?:(\d+)|([A-Za-z_]\w*)|(&&|\|\||==|!=|<=|>=|[-+*/%<>=!(){};:,]))")


def tokenize(src):
    src = re.sub(r"//[^\n]*", "", src)
    pos, out = 0, []
    while pos < len(src):
        if src[pos:].strip() == "":
            break
        m = TOK.match(src, pos)
        if not m:
            raise SyntaxError(f"bad character near {src[pos:pos + 10]!r}")
        pos = m.end()
        out.append(m.group(1) or m.group(2) or m.group(3))
    return out


class Parser:
    def __init__(self, src):
        self.t, self.i = tokenize(src), 0

    def peek(self, k=0):
        return self.t[self.i + k] if self.i + k < len(self.t) else None

    def next(self):
        tok = self.peek()
        self.i += 1
        return tok

    def expect(self, s):
        if self.next() != s:
            raise SyntaxError(f"expected {s!r}, got {self.t[self.i - 1]!r}")

    def program(self):
        fs = []
        while self.peek() is not None:
            fs.append(self.func())
        return A.Program(fs)

    def func(self):
        self.expect("func")
        name = self.next()
        self.expect("(")
        params = []
        while self.peek() != ")":
            n = self.next()
            self.expect(":")
            params.append(A.Param(n, self.next()))
            if self.peek() == ",":
                self.next()
        self.expect(")")
        self.expect(":")
        rt = self.next()
        return A.FuncDecl(name, params, rt, self.block())

    def block(self):
        self.expect("{")
        st = []
        while self.peek() != "}":
            st.append(self.stmt())
        self.expect("}")
        return A.Block(st)

    def stmt(self):
        p = self.peek()
        if p == "{":
            return self.block()
        if p == "var":
            self.next()
            n = self.next()
            self.expect(":")
            ty = self.next()
            init = None
            if self.peek() == "=":
                self.next()
                init = self.expr()
            self.expect(";")
            return A.VarDecl(n, ty, init)
        if p == "if":
            self.next()
            self.expect("(")
            c = self.expr()
            self.expect(")")
            th = self.stmt()
            el = None
            if self.peek() == "else":
                self.next()
                el = self.stmt()
            return A.If(c, th, el)
        if p == "while":
            self.next()
            self.expect("(")
            c = self.expr()
            self.expect(")")
            return A.While(c, self.stmt())
        if p == "return":
            self.next()
            v = None if self.peek() == ";" else self.expr()
            self.expect(";")
            return A.Return(v)
        if self.peek(1) == "=":
            n = self.next()
            self.next()
            v = self.expr()
            self.expect(";")
            return A.Assign(n, v)
        e = self.expr()
        self.expect(";")
        return A.ExprStmt(e)

    def expr(self, minp=1):
        left = self.unary()
        while self.peek() in PREC and PREC[self.peek()] >= minp:
            op = self.next()
            left = A.BinOp(op, left, self.expr(PREC[op] + 1))
        return left

    def unary(self):
        if self.peek() in ("-", "!"):
            op = self.next()
            return A.UnOp(op, self.unary())
        return self.primary()

    def primary(self):
        t = self.next()
        if t == "(":
            e = self.expr()
            self.expect(")")
            return e
        if t == "true" or t == "false":
            return A.Bool(t == "true")
        if t is not None and t.isdigit():
            return A.Num(int(t))
        if self.peek() == "(":
            self.next()
            args = []
            while self.peek() != ")":
                args.append(self.expr())
                if self.peek() == ",":
                    self.next()
            self.expect(")")
            return A.Call(t, args)
        return A.Name(t)


def parse(src: str) -> A.Program:
    return Parser(src).program()
