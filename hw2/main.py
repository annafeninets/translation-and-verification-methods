"""CLI: python main.py {parse|test} ...

parse <file> [--ast json|sexp|none]  — разобрать файл, вывести AST и диагностику
test [-v]                            — прогнать тесты (ровно 13 примеров слайда
                                        15 + дополнительные регрессионные)
"""
from __future__ import annotations

import argparse
import sys
import funny_ast
from parser import parse


def cmd_parse(args) -> int:
    with open(args.file, encoding="utf-8") as f:
        text = f.read()
    prog, errors = parse(text)
    if args.ast == "json":
        print(funny_ast.to_json(prog))
    elif args.ast == "sexp":
        print(funny_ast.to_sexp(prog))
    if errors:
        print(f"\n{len(errors)} ошибок:", file=sys.stderr)
        for e in errors:
            print(f"  {e}", file=sys.stderr)
    return 1 if errors else 0


def cmd_test(args) -> int:
    from checks import all_checks
    checks = all_checks()
    cats: dict[str, list] = {}
    for c in checks:
        cats.setdefault(c.category, []).append(c)
    for cat, items in cats.items():
        ok = sum(c.ok for c in items)
        print(f"  {cat:<18} {ok}/{len(items)}")
    print()
    for c in checks:
        if args.verbose or not c.ok:
            status = "PASS" if c.ok else "FAIL"
            print(f"  {status} [{c.category}] {c.name}")
            print(f"       вход:      {c.shown_input}")
            print(f"       ожидалось: {c.expected!r}")
            print(f"       получено:  {c.actual!r}")
    failed = sum(not c.ok for c in checks)
    print(f"\nИтого: {len(checks) - failed}/{len(checks)} тестов пройдено")
    return 1 if failed else 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="main.py", description="HW2_Parser: LL(1)-парсер Funny")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p_parse = sub.add_parser("parse", help="разобрать файл, вывести AST и диагностику")
    p_parse.add_argument("file")
    p_parse.add_argument("--ast", choices=["json", "sexp", "none"], default="json")

    p_test = sub.add_parser("test", help="прогнать тесты")
    p_test.add_argument("-v", "--verbose", action="store_true",
                         help="показать все 13 тестов слайда 15 построчно, а не только FAIL")

    args = ap.parse_args(argv)
    return cmd_parse(args) if args.cmd == "parse" else cmd_test(args)


if __name__ == "__main__":
    sys.exit(main())
