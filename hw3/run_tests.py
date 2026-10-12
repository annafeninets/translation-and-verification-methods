#!/usr/bin/env python3
"""Показывает тесты, включая проверки типов условий if и цепочки сложения."""
from pathlib import Path
import sys
from funny import analyze, to_dict

ROOT = Path(__file__).parent
CASES = ROOT / "tests" / "cases"
POS = [
    "pos_types_ok", "pos_bool", "pos_call", "pos_array", "pos_nested",
    "pos_shadowing", "pos_while", "pos_requires_ensures",
    "pos_mutual_recursion", "pos_var_infer", "pos_if_bool_comparison",
]
NEG = [
    "neg_undeclared", "neg_redecl", "neg_type_mismatch", "neg_cond_type",
    "neg_while_cond", "neg_wrong_argc", "neg_wrong_arg_type",
    "neg_unknown_func", "neg_array_index", "neg_not_array",
    "neg_multiple_errors", "neg_no_cascade", "neg_expression_chain",
    "neg_if_assignment",
]
def main():
    passed = failed = skipped = 0
    print("HW3 — тесты (11 позитивных + 14 негативных)")
    print("=" * 72)
    for kind, names in (("POS", POS), ("NEG", NEG)):
        print(f"\n{kind}:")
        for name in names:
            path = CASES / f"{name}.fn"
            src = path.read_text(encoding="utf-8")
            result = analyze(src)
            if kind == "POS":
                ok = not result.diagnostics
                status = "PASS" if ok else "FAIL"
                detail = "ошибок нет" if ok else f"{len(result.diagnostics)} неожиданная(ых) ошибка(ок)"
                passed += int(ok); failed += int(not ok)
            else:
                ok = bool(result.diagnostics)
                if name == "neg_multiple_errors":
                    ok = len(result.diagnostics) == 3
                if name == "neg_no_cascade":
                    ok = len(result.diagnostics) == 1
                if name == "neg_expression_chain":
                    ok = (len(result.diagnostics) == 1 and
                          "operator '+' is not applicable to types string and int" in result.diagnostics[0].msg)
                if name == "neg_if_assignment":
                    ok = (not result.syntax_ok and bool(result.diagnostics) and
                          "expected ')'" in result.diagnostics[0].msg)
                status = "PASS" if ok else "FAIL"
                detail = f"получено ошибок: {len(result.diagnostics)}"
                passed += int(ok); failed += int(not ok)
            print(f"[{status:4}] {name}: {detail}")
            if name == "neg_expression_chain":
                print("       Проверяемое выражение: r=y+1+z")
                print("       Исходный код теста:")
                for line in src.splitlines():
                    print(f"       {line}")
            if name == "neg_cond_type":
                print("       Проверяемое условие: if (1)")
                print("       Ожидаемый тип условия: bool")
                print("       Фактический тип условия: int")
            if name == "neg_if_assignment":
                print("       Проверяемое условие: if(x=1)")
                print("       Ожидается: синтаксическая ошибка — '=' не является оператором сравнения")
                print("       Для булева условия используйте if (x == 1).")
                print("       Исходный код теста:")
                for line in src.splitlines():
                    print(f"       {line}")
            for d in result.diagnostics:
                if name in ("neg_expression_chain", "neg_if_assignment"):
                    for line in d.format(path.name, src).splitlines():
                        print(f"       {line}")
                else:
                    print(f"       {d.line}:{d.col}: error: {d.msg}")
            if status == "PASS" and kind == "POS":
                # Показываем, что положительный тест действительно построил AST.
                print(f"       AST: {len(result.program.decls)} верхнеуровневых объявлений")
                if name == "pos_if_bool_comparison":
                    from funny.nodes import If
                    fn = next(d for d in result.program.decls if hasattr(d, "body"))
                    if_stmt = next(st for st in fn.body.stmts if isinstance(st, If))
                    print("       Проверяемое условие: if (x == 1)")
                    print(f"       Тип выражения условия: {if_stmt.cond.ty} (ожидается bool)")
                    print("       Результат: условие корректно, семантических ошибок нет")
    print("\n" + "=" * 72)
    print(f"ИТОГО: PASS={passed}, FAIL={failed}, SKIP={skipped}, ВСЕГО={len(POS)+len(NEG)}")
    return 1 if failed else 0

if __name__ == "__main__":
    sys.exit(main())
