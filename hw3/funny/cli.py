"""python -m funny.cli prog.fn [--format json|tree] [--no-ast]"""
import argparse
import json
import sys
from . import analyze, to_dict, dump_tree


def main(argv=None):
    ap = argparse.ArgumentParser(prog="funny", description="Семантическая проверка Funny (HW3)")
    ap.add_argument("file", help="файл с программой или '-' для stdin")
    ap.add_argument("--format", choices=["json", "tree"], default="json")
    ap.add_argument("--no-ast", action="store_true", help="печатать только ошибки")
    a = ap.parse_args(argv)
    src = sys.stdin.read() if a.file == "-" else open(a.file, encoding="utf-8").read()
    name = "<stdin>" if a.file == "-" else a.file
    res = analyze(src)
    for d in res.diagnostics:
        print(d.format(name, src), file=sys.stderr)
    if not a.no_ast and res.syntax_ok:
        d = to_dict(res.program)
        print(json.dumps(d, ensure_ascii=False, indent=2) if a.format == "json" else "\n".join(dump_tree(d)))
    if res.diagnostics:
        print(f"{len(res.diagnostics)} error(s)", file=sys.stderr)
    return 1 if res.diagnostics else 0


if __name__ == "__main__":
    sys.exit(main())
