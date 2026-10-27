"""Анализ живости (итеративный, backward)."""
from .cfg import CFG


def liveness(cfg: CFG):
    cfg.recompute()
    gen, kill = {}, {}
    for b in cfg.blocks:
        g, k = set(), set()
        for ins in b.instrs:
            g |= {u for u in ins.uses() if u not in k}
            k |= set(ins.defs())
        gen[b.label], kill[b.label] = g, k
    live_in = {b.label: set() for b in cfg.blocks}
    live_out = {b.label: set() for b in cfg.blocks}
    by = cfg.by_label()
    changed = True
    while changed:
        changed = False
        for b in reversed(cfg.blocks):
            out = set()
            for s in b.succs:
                out |= live_in[s]
            inn = gen[b.label] | (out - kill[b.label])
            if out != live_out[b.label] or inn != live_in[b.label]:
                live_out[b.label], live_in[b.label] = out, inn
                changed = True
    return live_in, live_out
