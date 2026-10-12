"""Рекурсивный спуск с восстановлением после ошибок (на уровне оператора/объявления)."""
from .diagnostics import Diagnostic
from .nodes import *

LEVELS = [("||",), ("&&",), ("==", "!="), ("<", "<=", ">", ">="), ("+", "-"), ("*", "/", "%")]


class ParseError(Exception):
    def __init__(self, tok, msg):
        super().__init__(msg)
        self.tok, self.msg = tok, msg


class Parser:
    def __init__(self, toks, diags):
        self.t, self.i, self.diags = toks, 0, diags

    # --- утилиты ---
    @property
    def cur(self):
        return self.t[self.i]

    def peek(self, k=1):
        return self.t[min(self.i + k, len(self.t) - 1)]

    def advance(self):
        tok = self.cur
        if tok.kind != "EOF":
            self.i += 1
        return tok

    def at(self, *kinds):
        return self.cur.kind in kinds

    def accept(self, kind):
        return self.advance() if self.at(kind) else None

    def found(self):
        return "end of file" if self.cur.kind == "EOF" else repr(self.cur.text)

    def expect(self, kind, what=None):
        if self.at(kind):
            return self.advance()
        raise ParseError(self.cur, f"expected {what or repr(kind)}, found {self.found()}")

    def report(self, e):
        self.diags.append(Diagnostic(e.tok.line, e.tok.col, e.msg, "syntax"))

    def sync_stmt(self):
        while not self.at(";", "}", "EOF"):
            self.advance()
        self.accept(";")

    def sync_top(self):
        depth, first = 0, True
        while not self.at("EOF"):
            if not first and depth == 0 and self.at("func", "var"):
                return
            first = False
            if self.at("{"):
                depth += 1
            elif self.at("}"):
                depth = max(0, depth - 1)
            self.advance()

    # --- грамматика ---
    def program(self):
        decls = []
        while not self.at("EOF"):
            try:
                if self.at("func"):
                    decls.append(self.func_decl())
                elif self.at("var"):
                    decls.append(self.var_decl())
                else:
                    raise ParseError(self.cur, "expected 'bool' got 'int'")
            except ParseError as e:
                self.report(e)
                self.sync_top()
        return Program(decls, pos=(1, 1))

    def type_ann(self):
        if self.at("func"):
            t = self.advance()
            self.expect("(", "'('")
            ps = []
            if not self.at(")"):
                while True:
                    ps.append(self.type_ann())
                    if not self.accept(","):
                        break
            self.expect(")", "')'")
            ret = self.type_ann() if self.accept("->") else None
            return FuncTypeAnn(ps, ret, pos=t.pos)
        if self.accept("array"):
            start = self.t[self.i - 1]
            self.expect("<", "'<'")
            elem = self.type_ann()
            self.expect(">", "'>'")
            return ArrayTypeAnn(elem, pos=start.pos)
        t = self.expect("ID", "type name")
        return NamedType(t.text, pos=t.pos)

    def func_decl(self):
        self.expect("func")
        name = self.expect("ID", "function name")
        self.expect("(", "'('")
        params = []
        if not self.at(")"):
            while True:
                pn = self.expect("ID", "parameter name")
                if not self.at(":"):
                    raise ParseError(self.cur, f"parameter '{pn.text}' needs a type annotation "
                                               f"('{pn.text}: type')")
                self.advance()
                params.append(Param(pn.text, self.type_ann(), pos=pn.pos))
                if not self.accept(","):
                    break
        self.expect(")", "')'")
        ret = self.type_ann() if self.accept("->") else None
        requires, ensures = [], []
        while self.at("requires", "ensures"):
            clause = self.advance()
            wrapped = bool(self.accept("("))
            expr = self.expr()
            if wrapped:
                self.expect(")", "')'")
            (requires if clause.kind == "requires" else ensures).append(expr)
        return FuncDecl(name.text, params, ret, self.block(), requires, ensures, pos=name.pos)

    def var_decl(self):
        self.expect("var")
        name = self.expect("ID", "variable name")
        ann = self.type_ann() if self.accept(":") else None
        init = self.expr() if self.accept("=") else None
        self.expect(";", "';'")
        return VarDecl(name.text, ann, init, pos=name.pos)

    def block(self):
        lb = self.expect("{", "'{'")
        stmts = []
        while not self.at("}", "EOF"):
            start = self.i
            try:
                stmts.append(self.stmt())
            except ParseError as e:
                self.report(e)
                self.sync_stmt()
                if self.i == start:
                    self.advance()
        self.expect("}", "'}'")
        return Block(stmts, pos=lb.pos)

    def stmt(self):
        c = self.cur
        if c.kind == "var":
            return self.var_decl()
        if c.kind == "if":
            return self.if_stmt()
        if c.kind == "while":
            self.advance()
            self.expect("(", "'('")
            cond = self.expr()
            self.expect(")", "')'")
            return While(cond, self.block(), pos=c.pos)
        if c.kind == "return":
            self.advance()
            v = None if self.at(";") else self.expr()
            self.expect(";", "';'")
            return Return(v, pos=c.pos)
        if c.kind == "{":
            return self.block()
        if c.kind == "ID" and self.peek().kind == "=":
            name = self.advance()
            self.advance()
            v = self.expr()
            self.expect(";", "';'")
            return Assign(Ident(name.text, pos=name.pos), v, pos=name.pos)
        if c.kind == "ID" and self.peek().kind == "[":
            target = self.postfix()
            if self.accept("="):
                v = self.expr()
                self.expect(";", "';'")
                return Assign(target, v, pos=target.pos)
            raise ParseError(self.cur, "expected '=' after indexed assignment target")
        e = self.expr()
        self.expect(";", "';'")
        return ExprStmt(e, pos=e.pos)

    def if_stmt(self):
        t = self.expect("if")
        self.expect("(", "'('")
        cond = self.expr()
        self.expect(")", "')'")
        then = self.block()
        orelse = None
        if self.accept("else"):
            orelse = self.if_stmt() if self.at("if") else self.block()
        return If(cond, then, orelse, pos=t.pos)

    # --- выражения ---
    def expr(self):
        return self.binary(0)

    def binary(self, lvl):
        if lvl == len(LEVELS):
            return self.unary()
        left = self.binary(lvl + 1)
        while self.cur.kind in LEVELS[lvl]:
            op = self.advance()
            left = Binary(op.text, left, self.binary(lvl + 1), pos=op.pos)
        return left

    def unary(self):
        if self.at("-", "!"):
            op = self.advance()
            return Unary(op.text, self.unary(), pos=op.pos)
        return self.postfix()

    def postfix(self):
        e = self.primary()
        while self.at("(", "["):
            if self.accept("["):
                idx = self.expr()
                self.expect("]", "']'")
                e = Index(e, idx, pos=e.pos)
                continue
            self.advance()
            args = []
            if not self.at(")"):
                while True:
                    args.append(self.expr())
                    if not self.accept(","):
                        break
            self.expect(")", "')'")
            e = Call(e, args, pos=e.pos)
        return e

    def primary(self):
        t = self.cur
        if t.kind == "INT":
            self.advance()
            return IntLit(int(t.text), pos=t.pos)
        if t.kind == "STRING":
            self.advance()
            return StrLit(t.value, pos=t.pos)
        if t.kind in ("true", "false"):
            self.advance()
            return BoolLit(t.kind == "true", pos=t.pos)
        if t.kind == "ID":
            self.advance()
            return Ident(t.text, pos=t.pos)
        if t.kind == "(":
            self.advance()
            e = self.expr()
            self.expect(")", "')'")
            return e
        raise ParseError(t, f"expected expression, found {self.found()}")
