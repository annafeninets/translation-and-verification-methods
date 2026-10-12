"""Семантический анализ: таблицы символов, типизация, вывод типов локальных.

Проходы:
  1) собрать сигнатуры всех функций в глобальную область (функции можно вызывать до объявления);
  2) по порядку проверить глобальные переменные и тела функций.
Ошибки копятся в списке diags, анализ не останавливается после первой.
"""
from .diagnostics import Diagnostic
from .nodes import *
from .ty import *

BUILTINS = {
    "print": FuncT((ANY,), VOID),
    "len": FuncT((STRING,), INT),
    "to_string": FuncT((INT,), STRING),
}


class Symbol:
    def __init__(self, name, kind, type, pos, depth, decl=None):
        self.name, self.kind, self.type, self.pos, self.depth, self.decl = name, kind, type, pos, depth, decl
        self.inferred = False      # тип выведен, а не задан аннотацией
        self.infer_pos = None      # где зафиксирован тип
        self.reported = False      # ошибка про вывод уже выдана


class Scope:
    def __init__(self, parent=None):
        self.parent = parent
        self.depth = 0 if parent is None else parent.depth + 1
        self.syms = {}
        self.later = {}  # имена var, объявленные ниже в этом же блоке -> позиция (для «use before declaration»)


def plural(n):
    return f"{n} argument" + ("" if n == 1 else "s")


class Checker:
    def __init__(self, program, diags):
        self.prog, self.diags = program, diags
        self.cur_func = None
        self.vars = []  # символы без аннотации (для проверки «тип так и не выведен»)

    def err(self, pos, msg):
        self.diags.append(Diagnostic(pos[0], pos[1], msg, "semantic"))

    # ---------- таблица символов ----------
    def declare(self, scope, name, kind, type, pos, decl):
        prev = scope.syms.get(name)
        if prev is not None:
            where = "is a builtin" if prev.pos is None else f"previous declaration at {prev.pos[0]}:{prev.pos[1]}"
            self.err(pos, f"redeclaration of '{name}' in the same scope ({where})")
            return None
        sym = Symbol(name, kind, type, pos, scope.depth, decl)
        scope.syms[name] = sym
        scope.later.pop(name, None)
        return sym

    def lookup(self, name, pos, scope):
        sc = scope
        while sc is not None:
            if name in sc.syms:
                return sc.syms[name]
            if name in sc.later:
                p = sc.later[name]
                self.err(pos, f"'{name}' is used before its declaration (declared at {p[0]}:{p[1]})")
                return None
            sc = sc.parent
        self.err(pos, f"undeclared identifier '{name}'")
        return None

    def resolve(self, ann, allow_void):
        if isinstance(ann, ArrayTypeAnn):
            return ArrayT(self.resolve(ann.elem, False))
        if isinstance(ann, NamedType):
            t = PRIMS.get(ann.name)
            if t is None:
                self.err(ann.pos, f"unknown type '{ann.name}'")
                return ERROR
            if t == VOID and not allow_void:
                self.err(ann.pos, "'void' is not allowed here")
                return ERROR
            return t
        ps = tuple(self.resolve(p, False) for p in ann.params)
        return FuncT(ps, self.resolve(ann.ret, True) if ann.ret else VOID)

    # ---------- верхний уровень ----------
    def run(self):
        g = self.glob = Scope()
        for n, t in BUILTINS.items():
            g.syms[n] = Symbol(n, "builtin", t, None, 0)
        for d in self.prog.decls:
            if isinstance(d, FuncDecl):
                for p in d.params:
                    p.ty = self.resolve(p.ann, False)
                d.sig = FuncT(tuple(p.ty for p in d.params),
                              self.resolve(d.ret_ann, True) if d.ret_ann else VOID)
                d.sym = self.declare(g, d.name, "func", d.sig, d.pos, d)
            else:
                g.later.setdefault(d.name, d.pos)
        for d in self.prog.decls:
            if isinstance(d, FuncDecl):
                self.check_func(d, g)
            else:
                self.check_var(d, g)
        for sym in self.vars:
            if sym.type is None and not sym.reported:
                self.err(sym.pos, f"cannot infer type of '{sym.name}': it is never assigned a value "
                                  f"(add a type annotation or an initializer)")

    def check_func(self, d, g):
        scope, self.cur_func = Scope(g), d
        for p in d.params:
            p.sym = self.declare(scope, p.name, "param", p.ty, p.pos, p)
        for clause in d.requires:
            t = self.value(clause, scope)
            if t not in (BOOL, ERROR):
                self.err(clause.pos, f"requires clause must be bool, got {t}")
        self.check_stmts(d.body.stmts, scope)
        for clause in d.ensures:
            t = self.value(clause, scope)
            if t not in (BOOL, ERROR):
                self.err(clause.pos, f"ensures clause must be bool, got {t}")
        if d.sig.ret not in (VOID, ERROR) and not self.always_returns(d.body):
            self.err(d.pos, f"function '{d.name}' may finish without returning a value of type {d.sig.ret}")
        self.cur_func = None

    def always_returns(self, s):
        if isinstance(s, Return):
            return True
        if isinstance(s, Block):
            return any(self.always_returns(x) for x in s.stmts)
        if isinstance(s, If):
            return s.orelse is not None and self.always_returns(s.then) and self.always_returns(s.orelse)
        return False  # while считаем способным не выполниться (консервативно)

    # ---------- операторы ----------
    def check_stmts(self, stmts, scope):
        for s in stmts:
            if isinstance(s, VarDecl):
                scope.later.setdefault(s.name, s.pos)
        for s in stmts:
            self.check_stmt(s, scope)

    def check_block(self, b, scope):
        self.check_stmts(b.stmts, Scope(scope))

    def check_stmt(self, s, scope):
        if isinstance(s, VarDecl):
            self.check_var(s, scope)
        elif isinstance(s, Assign):
            self.check_assign(s, scope)
        elif isinstance(s, If):
            self.cond(s.cond, scope, "if")
            self.check_block(s.then, scope)
            if isinstance(s.orelse, If):
                self.check_stmt(s.orelse, scope)
            elif s.orelse is not None:
                self.check_block(s.orelse, scope)
        elif isinstance(s, While):
            self.cond(s.cond, scope, "while")
            self.check_block(s.body, scope)
        elif isinstance(s, Return):
            self.check_return(s, scope)
        elif isinstance(s, ExprStmt):
            self.expr(s.expr, scope)  # void-вызов как оператор допустим
        elif isinstance(s, Block):
            self.check_block(s, scope)

    def cond(self, e, scope, what):
        t = self.value(e, scope)
        if not unify(t, BOOL):
            self.err(e.pos, f"{what} condition type mismatch: expected bool, got {t}")

    def check_var(self, d, scope):
        ann_t = self.resolve(d.ann, False) if d.ann else None
        init_t = self.value(d.init, scope) if d.init else None  # до declare: `var x = x` - ошибка
        if ann_t is not None and init_t is not None and not unify(ann_t, init_t):
            self.err(d.init.pos, f"cannot initialize '{d.name}' of type {ann_t} with a value of type {init_t}")
        t = ann_t if ann_t is not None else init_t  # None => ждём первого присваивания
        d.inferred, d.ty = d.ann is None, t
        kind = "global" if scope is self.glob else "var"
        d.sym = self.declare(scope, d.name, kind, t, d.pos, d)
        if d.sym is not None and d.ann is None:
            d.sym.inferred = True
            d.sym.infer_pos = d.init.pos if d.init else None
            self.vars.append(d.sym)

    def check_assign(self, s, scope):
        tgt = s.target
        if isinstance(tgt, Index):
            at = self.value(tgt.array, scope)
            it = self.value(tgt.index, scope)
            vt = self.value(s.value, scope)
            if it not in (INT, ERROR):
                self.err(tgt.index.pos, f"array index must be int, got {it}")
            if at == ERROR or it == ERROR:
                tgt.ty = ERROR
            elif not isinstance(at, ArrayT):
                self.err(tgt.pos, f"cannot index value of type {at}; expected array<T>")
                tgt.ty = ERROR
            else:
                tgt.ty = at.elem
                if not unify(at.elem, vt):
                    self.err(s.value.pos, f"cannot assign value of type {vt} to array element of type {at.elem}")
            return
        sym = tgt.sym = self.lookup(tgt.name, tgt.pos, scope)
        vt = self.value(s.value, scope)
        if sym is None:
            tgt.ty = ERROR
        elif sym.kind in ("func", "builtin"):
            self.err(tgt.pos, f"cannot assign to function '{tgt.name}'")
            tgt.ty = ERROR
        elif sym.type is None:  # первое присваивание фиксирует тип
            if vt == ERROR:
                sym.reported = True
                tgt.ty = ERROR
            else:
                sym.type, sym.infer_pos = vt, s.value.pos
                if isinstance(sym.decl, VarDecl):
                    sym.decl.ty = vt
                tgt.ty = vt
        else:
            tgt.ty = sym.type
            if not unify(sym.type, vt):
                note = ""
                if sym.inferred and sym.infer_pos:
                    note = f" (type was inferred at {sym.infer_pos[0]}:{sym.infer_pos[1]})"
                self.err(s.value.pos, f"cannot assign value of type {vt} to '{tgt.name}' "
                                      f"of type {sym.type}{note}")

    def check_return(self, s, scope):
        f = self.cur_func
        ret = f.sig.ret
        if s.value is not None:
            t = self.value(s.value, scope)
            if ret == VOID:
                self.err(s.pos, f"void function '{f.name}' cannot return a value")
            elif not unify(ret, t):
                self.err(s.value.pos, f"return type mismatch in '{f.name}': expected {ret}, got {t}")
        elif ret not in (VOID, ERROR):
            self.err(s.pos, f"'return' without a value in function '{f.name}' returning {ret}")

    # ---------- выражения ----------
    def value(self, e, scope):
        """Выражение, результат которого используется: void недопустим."""
        t = self.expr(e, scope)
        if t == VOID:
            self.err(e.pos, "expression of type void cannot be used as a value")
            return ERROR
        return t

    def expr(self, e, scope):
        e.ty = self._expr(e, scope)
        return e.ty

    def _expr(self, e, scope):
        if isinstance(e, IntLit):
            return INT
        if isinstance(e, BoolLit):
            return BOOL
        if isinstance(e, StrLit):
            return STRING
        if isinstance(e, Ident):
            sym = e.sym = self.lookup(e.name, e.pos, scope)
            if sym is None:
                return ERROR
            if sym.type is None:
                if not sym.reported:
                    self.err(e.pos, f"cannot infer type of '{e.name}': it is used before any value is assigned")
                    sym.reported = True
                return ERROR
            return sym.type
        if isinstance(e, Unary):
            t = self.value(e.operand, scope)
            want = INT if e.op == "-" else BOOL
            if t == ERROR:
                return want
            if t != want:
                self.err(e.pos, f"operator '{e.op}' is not applicable to type {t} (expected {want})")
            return want
        if isinstance(e, Binary):
            return self.binary(e, scope)
        if isinstance(e, Call):
            return self.call(e, scope)
        if isinstance(e, Index):
            at = self.value(e.array, scope)
            it = self.value(e.index, scope)
            if it not in (INT, ERROR):
                self.err(e.index.pos, f"array index must be int, got {it}")
            if at == ERROR or it == ERROR:
                return ERROR
            if not isinstance(at, ArrayT):
                self.err(e.pos, f"cannot index value of type {at}; expected array<T>")
                return ERROR
            return at.elem
        raise TypeError(f"unknown expression node {type(e).__name__}")

    def binary(self, e, scope):
        lt, rt, op = self.value(e.left, scope), self.value(e.right, scope), e.op
        if op in ("+", "-", "*", "/", "%"):
            res = INT
        elif op in ("&&", "||", "==", "!=", "<", "<=", ">", ">="):
            res = BOOL
        if ERROR in (lt, rt):
            return ERROR if op == "+" else res
        bad = f"operator '{op}' is not applicable to types {lt} and {rt}"
        if op == "+":
            if lt == rt and lt in (INT, STRING):
                return lt
            self.err(e.pos, bad + " (expected int + int or string + string)")
            return ERROR
        if op in ("-", "*", "/", "%", "<", "<=", ">", ">="):
            if not (lt == INT and rt == INT):
                self.err(e.pos, bad + " (expected int operands)")
            return res
        if op in ("&&", "||"):
            if not (lt == BOOL and rt == BOOL):
                self.err(e.pos, bad + " (expected bool operands)")
            return res
        # == и !=
        if not (unify(lt, rt) and lt in (INT, BOOL, STRING)):
            self.err(e.pos, f"cannot compare {lt} with {rt} using '{op}'")
        return res

    def call(self, e, scope):
        ft = self.expr(e.callee, scope)
        ats = [self.value(a, scope) for a in e.args]
        if ft == ERROR:
            return ERROR
        if not isinstance(ft, FuncT):
            self.err(e.pos, f"cannot call a value of type {ft}")
            return ERROR
        name = e.callee.name if isinstance(e.callee, Ident) else "expression"
        if len(ats) != len(ft.params):
            self.err(e.pos, f"function '{name}' expects {plural(len(ft.params))}, got {len(ats)}")
        for i, (p, a) in enumerate(zip(ft.params, ats), 1):
            if not unify(p, a):
                self.err(e.args[i - 1].pos, f"argument {i} of call to '{name}': expected {p}, got {a}")
        return ft.ret
