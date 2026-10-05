from __future__ import annotations

import glob
import os
from typing import Any, NamedTuple
import funny_ast as A
from parser import parse

HERE = os.path.dirname(os.path.abspath(__file__))
TESTS_DIR = os.path.join(HERE, "tests")
EXPECTED_DIR = os.path.join(TESTS_DIR, "expected")


class Check(NamedTuple):
    category: str
    name: str
    shown_input: str
    expected: Any
    actual: Any
    ok: bool


def _read(path: str) -> str:
    with open(path, encoding="utf-8") as f:
        return f.read()


# ---------------- slide 15: "Тесты" — позитивные ----------------
# (имя, файл, описание из слайда)
SLIDE15_POSITIVE = [
    ("pos_01", "function f() returns r { }"),
    ("pos_02", "function f(x) returns r { r = x; }"),
    ("pos_03", "function f(x, y) returns r { r = x + y; }"),
    ("pos_04", "function f(x) returns r { if (x > 0) { r = x; } else { r = 0; } }"),
    ("pos_05", "function f() returns r { while (true) { r = 1; } }"),
    ("pos_06", "function f(a) returns r { r = a[0]; a[1] = r; }"),
    ("pos_07", "function f(x) returns r requires x > 0 { r = x; }"),
]

SLIDE15_NEGATIVE = [
    ("neg_01", "function f( returns r { }", "незакрытая ("),
    ("neg_02", "function f() returns { }", "нет имени возврата"),
    ("neg_03", "function f( returns r { r = ; }", "нет выражения"),
    ("neg_04", "function f() returns r { if x > 0 { } }", "нет ("),
    ("neg_05", "", "пустой ввод"),
    ("neg_06", "function f() returns r { } extra", "лишние токены"),
]


def check_slide15_positive():
    out = []
    for key, src in SLIDE15_POSITIVE:
        text = _read(os.path.join(TESTS_DIR, f"{key}.funny"))
        assert text.strip() == src.strip() or text.strip() in src, (key, text)
        prog, errors = parse(text)
        ok_errors = len(errors) == 0
        expected_json = _read(os.path.join(EXPECTED_DIR, f"{key}.json")).rstrip("\n")
        actual_json = A.to_json(prog)
        ok_ast = actual_json == expected_json
        out.append(Check("slide15/positive", f"{key}: {src}", src,
                         "0 ошибок, AST == эталонный снапшот",
                         f"{len(errors)} ошибок, AST {'==' if ok_ast else '!='} эталонный снапшот",
                         ok_errors and ok_ast))
    return out


def check_slide15_negative():
    out = []
    for key, src, why in SLIDE15_NEGATIVE:
        text = _read(os.path.join(TESTS_DIR, f"{key}.funny"))
        prog, errors = parse(text)
        ok_errors = len(errors) >= 1
        expected_errs = _read(os.path.join(EXPECTED_DIR, f"{key}.txt")).rstrip("\n").split("\n")
        actual_errs = [str(e) for e in errors]
        ok_snapshot = actual_errs == expected_errs
        # каждая диагностика обязана нести позицию line:col (требование HW2)
        ok_positions = all(e.line >= 1 and e.col >= 1 for e in errors)
        label = f"{key}: {src!r} — {why}"
        out.append(Check("slide15/negative", label, f"{src!r} ({why})",
                         "≥1 ошибка с позицией, диагностика == эталонный снапшот",
                         f"{len(errors)} ошибок: {actual_errs}",
                         ok_errors and ok_positions and ok_snapshot))
    return out


# ---------------- форма AST: приоритет/ассоциативность операторов ----------------

def _expr_of(src: str):
    prog, errors = parse(f"function f() returns r {{ r = {src}; }}")
    assert not errors, (src, errors)
    return prog.functions[0].body.stmts[0].value


def check_expr_shapes():
    cases = [
        ("1 + 2 * 3  ->  +(1, *(2,3))", "1 + 2 * 3",
         lambda e: isinstance(e, A.BinaryOp) and e.op == "+"
                   and isinstance(e.right, A.BinaryOp) and e.right.op == "*"),
        ("a - b - c левоассоциативно  ->  -(-(a,b),c)", "a - b - c",
         lambda e: isinstance(e, A.BinaryOp) and e.op == "-"
                   and isinstance(e.left, A.BinaryOp) and e.left.op == "-"),
        ("-a * b  ->  *(-(a), b)  (унарный минус сильнее *)", "-a * b",
         lambda e: isinstance(e, A.BinaryOp) and e.op == "*" and isinstance(e.left, A.UnaryOp)),
        ("not a and b  ->  and(not(a), b)  (not сильнее and)", "not a and b",
         lambda e: isinstance(e, A.BinaryOp) and e.op == "and" and isinstance(e.left, A.UnaryOp)),
        ("a and b or c  ->  or(and(a,b), c)  (and сильнее or)", "a and b or c",
         lambda e: isinstance(e, A.BinaryOp) and e.op == "or" and isinstance(e.left, A.BinaryOp)
                   and e.left.op == "and"),
        ("a == b or c == d  -> or(==(a,b), ==(c,d))  (cmp сильнее or/and)", "a == b or c == d",
         lambda e: isinstance(e, A.BinaryOp) and e.op == "or"
                   and isinstance(e.left, A.BinaryOp) and e.left.op == "=="),
        ("a[i+1]  ->  ArrayIndex(a, +(i,1))", "a[i+1]",
         lambda e: isinstance(e, A.ArrayIndex) and isinstance(e.index, A.BinaryOp)),
        ("true/false  ->  Bool", "true", lambda e: isinstance(e, A.Bool) and e.value is True),
        ("скобки меняют приоритет: (1+2)*3", "(1+2)*3",
         lambda e: isinstance(e, A.BinaryOp) and e.op == "*" and isinstance(e.left, A.BinaryOp)
                   and e.left.op == "+"),
    ]
    out = []
    for name, src, pred in cases:
        e = _expr_of(src)
        ok = bool(pred(e))
        shown = type(e).__name__ + (f"({e.op})" if isinstance(e, A.BinaryOp) else "")
        out.append(Check("expr-shape", name, src, "форма соответствует ожиданию", shown, ok))
    return out


def check_cmp_not_chained():
    """cmp_expr := add_expr (cmp_op add_expr)? — ровно одно необязательное
    сравнение (не цепочка): a == b == c должно быть синтаксической ошибкой."""
    prog, errors = parse("function f() returns r { assert a == b == c; }")
    ok = len(errors) >= 1
    return [Check("expr-shape", "сравнения не образуют цепочку: a == b == c — ошибка",
                  "a == b == c", "≥1 синтаксическая ошибка", f"{len(errors)} ошибок", ok)]


def check_assign_target_is_arrayindex():
    prog, errors = parse("function f(a) returns r { a[i] = a[i] + 1; }")
    assert not errors
    stmt = prog.functions[0].body.stmts[0]
    ok = isinstance(stmt, A.Assign) and isinstance(stmt.target, A.ArrayIndex)
    return [Check("ast-nodes", "a[i] = ... -> Assign(target=ArrayIndex(...), value=...)",
                  "a[i] = a[i] + 1;", "Assign/ArrayIndex",
                  f"{type(stmt).__name__}/{type(stmt.target).__name__}", ok)]


# ---------------- восстановление после ошибки (режим паники) ----------------

def check_recovery_continues():
    src = "function bad() returns r { r = ; } function good(x) returns y { y = x + 1; }"
    prog, errors = parse(src)
    out = [
        Check("recovery", "ошибка в первой функции даёт ровно 1 диагностику",
              src, 1, len(errors), len(errors) == 1),
        Check("recovery", "обе функции присутствуют в AST после восстановления",
              src, 2, len(prog.functions), len(prog.functions) == 2),
    ]
    good = next((f for f in prog.functions if f.name == "good"), None)
    ok = good is not None and isinstance(good.body.stmts[0], A.Assign)
    out.append(Check("recovery", "вторая функция разобрана верно (паника не задела её)",
                     src, "Assign", type(good.body.stmts[0]).__name__ if good else None, ok))
    return out


# ---------------- парсер не зацикливается на "мусоре" ----------------

GARBAGE = [
    ")))))))))))))))",
    "{{{{{{{{{{{{{{{",
    "function function function",
    "returns returns returns",
    "===========",
    "function f( , , , ) returns r { }",
    "function f() returns r { if if if while while }",
    ";;;;;;;;;;;;;;;;;;;;;;",
    "function f() returns r { " * 50,
    "}" * 200,
    "or and not " * 30,
]


def check_no_infinite_loop():
    import parser as parser_mod
    out = []
    for i, src in enumerate(GARBAGE):
        calls = {"n": 0}
        orig_advance = parser_mod.Parser.advance

        def counted_advance(self, _orig=orig_advance, _calls=calls):
            _calls["n"] += 1
            if _calls["n"] > 100_000:
                raise RuntimeError("подозрение на зацикливание: > 100000 продвижений токена")
            return _orig(self)

        parser_mod.Parser.advance = counted_advance
        try:
            prog, errors = parse(src)
            ok, note = True, f"{calls['n']} продвижений, {len(errors)} ошибок"
        except RuntimeError as e:
            ok, note = False, str(e)
        finally:
            parser_mod.Parser.advance = orig_advance
        out.append(Check("no-infinite-loop", f"мусор #{i}: {src[:30]!r}...",
                         src[:60], "завершается", note, ok))
    return out


def all_checks() -> list[Check]:
    return (check_slide15_positive() + check_slide15_negative() + check_expr_shapes()
            + check_cmp_not_chained() + check_assign_target_is_arrayindex()
            + check_recovery_continues() + check_no_infinite_loop())
