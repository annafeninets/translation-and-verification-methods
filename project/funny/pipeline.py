"""Сборка конвейера: AST -> IR -> (оптимизации) -> метрики/раскраска."""
from __future__ import annotations
from . import ast_nodes as A
from .cfg import CFG
from .ir import Program
from .irgen import generate
from .opt import OptConfig, normalize, optimize
from .regalloc import color_function


def build_pipeline(ast_prog: A.Program, conf: OptConfig, color_vars=True, order="degree"):
    raw = generate(ast_prog)
    before = Program({n: normalize(f) for n, f in raw.funcs.items()})
    after = Program({n: optimize(f, conf) for n, f in raw.funcs.items()})
    metrics = {}
    for n in before.funcs:
        b, a = before.funcs[n], after.funcs[n]
        cb, ca = color_function(b, color_vars, order), color_function(a, color_vars, order)
        assert cb.is_valid() and ca.is_valid()
        metrics[n] = {"instrs_before": b.instr_count(), "instrs_after": a.instr_count(),
                      "total_before": b.total_count(), "total_after": a.total_count(),
                      "temps_before": len(b.temps()), "temps_after": len(a.temps()),
                      "colors_before": cb.num_colors, "colors_after": ca.num_colors,
                      "blocks_before": len(CFG.build(b.body).blocks),
                      "blocks_after": len(CFG.build(a.body).blocks)}
    return before, after, metrics


def metrics_table(metrics) -> str:
    cols = [("instrs", "инструкции"), ("temps", "темпы"), ("colors", "цвета"), ("blocks", "блоки")]
    rows = [f"{'function':<12}" + "".join(f"{t:>16}" for _, t in cols) + f"{'всего инстр.':>16}"]
    for n, m in metrics.items():
        rows.append(f"{n:<12}" + "".join(f"{str(m[c + '_before']) + ' → ' + str(m[c + '_after']):>16}" for c, _ in cols)
                    + f"{str(m['total_before']) + ' → ' + str(m['total_after']):>16}")
    return "\n".join(rows)
