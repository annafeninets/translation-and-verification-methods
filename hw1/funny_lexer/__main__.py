"""CLI: python -m funny_lexer {build,test,lex} ..."""
from __future__ import annotations

import argparse
import sys

from .build import build, write_outputs
from .checks import all_checks
from .lexer import LexError, tokenize
from .spec import DEFAULT_TOKENS, load_spec


def _load(args):
    return load_spec(args.spec) if args.spec else DEFAULT_TOKENS


def _summary(b) -> str:
    n_raw, n_min = len(b.dfa_raw), len(b.dfa_min)
    return (f"НКА: {len(b.nfa)} сост. | ДКА: {n_raw} сост. | после минимизации: {n_min} сост. "
            f"(ловушка: состояние {b.dfa_min.trap})")


def _print_checks(checks, verbose: bool) -> int:
    cats: dict[str, list] = {}
    for c in checks:
        cats.setdefault(c.category, []).append(c)
    for cat, items in cats.items():
        ok = sum(c.ok for c in items)
        print(f"  {cat:<15} {ok}/{len(items)}")
    for c in checks:
        if verbose or not c.ok:
            print(f"    {'PASS' if c.ok else 'FAIL'} [{c.category}] {c.name}: "
                  f"ожидалось {c.expected!r}, получено {c.actual!r}")
    failed = sum(not c.ok for c in checks)
    print(f"Итого: {len(checks) - failed}/{len(checks)} тестов пройдено")
    return failed


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="funny_lexer", description="HW1: лексер Funny (регэксп → НКА → ДКА → min ДКА)")
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name, help_ in (("build", "построить ДКА, экспортировать таблицы, сформировать отчёты"),
                        ("test", "прогнать тесты"), ("lex", "токенизировать файл")):
        p = sub.add_parser(name, help=help_)
        p.add_argument("--spec", help="файл со спецификацией токенов (по умолчанию — встроенный список)")
        if name == "build":
            p.add_argument("--out", default="out", help="каталог для результатов (по умолчанию out/)")
        if name == "test":
            p.add_argument("-v", "--verbose", action="store_true", help="печатать и успешные тесты")
        if name == "lex":
            p.add_argument("file")
            p.add_argument("--keep-skip", action="store_true", help="выдавать и WS/COMMENT")
    args = ap.parse_args(argv)

    b = build(_load(args))
    if args.cmd == "build":
        print(_summary(b))
        checks = all_checks(b)
        files = write_outputs(b, checks, args.out)
        print(f"Записано в {args.out}/: {', '.join(files)}")
        return _print_checks(checks, False) > 0
    if args.cmd == "test":
        print(_summary(b))
        return _print_checks(all_checks(b), args.verbose) > 0
    with open(args.file, encoding="utf-8", newline="") as f:  # newline="" сохраняет CRLF
        text = f.read()
    try:
        for t in tokenize(b.dfa_min, text, frozenset() if args.keep_skip else b.skip):
            print(f"{t.pos}\t{t.name}\t{t.lexeme!r}")
    except LexError as e:
        line = text.count("\n", 0, e.pos) + 1
        col = e.pos - (text.rfind("\n", 0, e.pos) + 1) + 1
        print(f"ошибка: {e} (строка {line}, столбец {col})", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
