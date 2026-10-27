"""CLI HW4.

  ./compile examples/f.src --dump-ir --dump-ir-opt --opt=const,algebraic,dce \
            --cfg-dot out/cfg.dot --igraph-dot out/igraph.dot
Без --opt оптимизации выключены: IR «до» и «после» совпадают (чистый IR для сравнения).
"""
from __future__ import annotations
import argparse, json, os, sys
from . import ast_nodes as A
from .cfg import CFG
from .diagnostics import CompileError
from .frontend import compile_source
from .interp import Interp
from .opt import OptConfig, OPT_NAMES
from .pipeline import build_pipeline, metrics_table
from .regalloc import color_function, liveness_text
from .codegen import generate_jasmin, write_jasmin
from .classfile import write_class


def parse_arg(s):
    return True if s == "true" else False if s == "false" else int(s)


def per_func_path(path, name, multi):
    if not multi:
        return path
    base, ext = os.path.splitext(path)
    return f"{base}_{name}{ext}"


def write(path, text):
    d = os.path.dirname(path)
    if d:
        os.makedirs(d, exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(text if text.endswith("\n") else text + "\n")


def dump_prog(prog, fmt):
    return json.dumps(prog.to_dict(), indent=2, ensure_ascii=False) if fmt == "json" else str(prog)


def main(argv=None):
    p = argparse.ArgumentParser(prog="compile", description="HW4: IR, CFG, оптимизации, раскраска")
    p.add_argument("source", help="исходник (.src) или JSON-AST при --ast-json")
    p.add_argument("--ast-json", action="store_true", help="вход — аннотированный AST из HW3 в JSON")
    p.add_argument("--opt", default="none", metavar="LIST",
                   help=f"оптимизации через запятую: {','.join(OPT_NAMES)} | all | none (по умолчанию none)")
    p.add_argument("--dump-ir", action="store_true", help="вывести IR до оптимизаций (чистый IR)")
    p.add_argument("--dump-ir-opt", action="store_true", help="вывести IR после оптимизаций")
    p.add_argument("--format", choices=["text", "json"], default="text", help="формат дампа IR")
    p.add_argument("--dump-cfg", action="store_true", help="CFG текстом (блоки и рёбра)")
    p.add_argument("--cfg-dot", metavar="PATH", help="CFG в DOT (при нескольких функциях — PATH с суффиксом _<func>)")
    p.add_argument("--dump-liveness", action="store_true", help="live-out после каждой инструкции")
    p.add_argument("--dump-igraph", action="store_true", help="граф конфликтов и раскраска текстом")
    p.add_argument("--igraph-dot", metavar="PATH", help="граф конфликтов в DOT")
    p.add_argument("--metrics", action="store_true", help="метрики до/после")
    p.add_argument("--stage", choices=["raw", "opt"], default="opt", help="для CFG/liveness/igraph: IR до или после оптимизаций")
    p.add_argument("--colors", choices=["all", "temps"], default="all", help="красить переменные и темпы (all) или только темпы")
    p.add_argument("--color-order", choices=["degree", "appearance"], default="degree")
    p.add_argument("--out", metavar="DIR", help="записать все артефакты (IR, CFG, графы, метрики) в каталог")
    p.add_argument("--run", metavar="FUNC", help="выполнить FUNC до и после оптимизаций и сравнить")
    p.add_argument("--args", nargs="*", default=[], type=parse_arg)
    p.add_argument("--jasmin", metavar="PATH", help="записать Jasmin-ассемблер (.j) для JVM")
    p.add_argument("--class-file", metavar="PATH", help="записать .class (бинарный байт-код JVM)")
    p.add_argument("--class-name", default="Main", help="имя генерируемого public final класса (по умолчанию Main)")
    a = p.parse_args(argv)

    try:
        conf = OptConfig.parse(a.opt)
    except ValueError as e:
        p.error(str(e))
    with open(a.source, encoding="utf-8") as fh:
        text = fh.read()
    try:
        ast = A.from_dict(json.loads(text)) if a.ast_json else compile_source(text)
        color_vars = a.colors == "all"
        before, after, metrics = build_pipeline(ast, conf, color_vars, a.color_order)
    except CompileError as e:
        for d in e.diagnostics:
            print(d, file=sys.stderr)
        print(f"compilation stopped: {len(e.diagnostics)} error(s), IR not generated", file=sys.stderr)
        return 1

    selected = any([a.dump_ir, a.dump_ir_opt, a.dump_cfg, a.cfg_dot, a.dump_liveness, a.dump_igraph,
                    a.igraph_dot, a.metrics, a.out, a.run])
    if not selected:
        a.dump_ir_opt = a.metrics = True
    stage = before if a.stage == "raw" else after
    multi = len(stage.funcs) > 1

    if a.dump_ir:
        print("=== IR до оптимизаций ===\n" + dump_prog(before, a.format))
    if a.dump_ir_opt:
        print(f"=== IR после оптимизаций (opt={conf}) ===\n" + dump_prog(after, a.format))
    if a.dump_cfg:
        for n, f in stage.funcs.items():
            print(CFG.build(f.body).to_text(n))
    if a.dump_liveness:
        for f in stage.funcs.values():
            print(liveness_text(f))
    if a.dump_igraph:
        for n, f in stage.funcs.items():
            print(color_function(f, color_vars, a.color_order).to_text(n))
    for n, f in stage.funcs.items():
        if a.cfg_dot:
            write(per_func_path(a.cfg_dot, n, multi), CFG.build(f.body).to_dot(n))
        if a.igraph_dot:
            write(per_func_path(a.igraph_dot, n, multi), color_function(f, color_vars, a.color_order).to_dot(n))
    if a.metrics:
        print("=== Метрики (до → после) ===\n" + metrics_table(metrics))

    if a.out:
        o = a.out
        write(os.path.join(o, "ir_before.txt"), str(before))
        write(os.path.join(o, "ir_after.txt"), str(after))
        write(os.path.join(o, "ir_before.json"), json.dumps(before.to_dict(), indent=2, ensure_ascii=False))
        write(os.path.join(o, "ir_after.json"), json.dumps(after.to_dict(), indent=2, ensure_ascii=False))
        write(os.path.join(o, "metrics.json"), json.dumps(metrics, indent=2))
        write(os.path.join(o, "metrics.txt"), metrics_table(metrics))
        for tag, prog in (("before", before), ("after", after)):
            for n, f in prog.funcs.items():
                cfg = CFG.build(f.body)
                col = color_function(f, color_vars, a.color_order)
                write(os.path.join(o, f"cfg_{n}_{tag}.dot"), cfg.to_dot(f"{n}_{tag}"))
                write(os.path.join(o, f"cfg_{n}_{tag}.txt"), cfg.to_text(n))
                write(os.path.join(o, f"igraph_{n}_{tag}.dot"), col.to_dot(f"{n}_{tag}"))
                write(os.path.join(o, f"igraph_{n}_{tag}.txt"), col.to_text(n))
                write(os.path.join(o, f"liveness_{n}_{tag}.txt"), liveness_text(f))

    if a.run:
        i1, i2 = Interp(before), Interp(after)
        r1, r2 = i1.call(a.run, a.args), i2.call(a.run, a.args)
        print(f"run {a.run}{tuple(a.args)}: до={r1} (выполнено {i1.steps}), после={r2} (выполнено {i2.steps})")
        if r1 != r2:
            print("ОШИБКА: результаты различаются!", file=sys.stderr)
            return 1

    if a.jasmin:
        # генерируем по оптимизированному IR
        text = generate_jasmin(after, class_name=a.class_name)
        write(a.jasmin, text)
        print(f"Jasmin written to {a.jasmin} (class {a.class_name})")
    if a.class_file:
        write_class(after, a.class_file, class_name=a.class_name)
        print(f"Class file written to {a.class_file} (class {a.class_name})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
