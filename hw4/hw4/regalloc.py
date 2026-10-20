"""Граф конфликтов по живости и жадная раскраска."""
from __future__ import annotations
from dataclasses import dataclass
from typing import Dict, Set
from .cfg import CFG
from .ir import Temp, Function
from .analysis import liveness

PALETTE = ["#8dd3c7", "#ffffb3", "#bebada", "#fb8072", "#80b1d3", "#fdb462",
           "#b3de69", "#fccde5", "#d9d9d9", "#bc80bd", "#ccebc5", "#ffed6f"]


@dataclass
class Coloring:
    nodes: list
    adj: Dict[object, Set[object]]
    colors: Dict[object, int]
    order: list

    @property
    def num_colors(self):
        return (max(self.colors.values()) + 1) if self.colors else 0

    def edges(self):
        seen, out = set(), []
        for a in self.nodes:
            for b in sorted(self.adj[a], key=str):
                if (b, a) not in seen:
                    seen.add((a, b))
                    out.append((a, b))
        return out

    @property
    def num_edges(self):
        return len(self.edges())

    def is_valid(self):
        return all(self.colors[a] != self.colors[b] for a in self.nodes for b in self.adj[a])

    def to_text(self, name=""):
        lines = [f"interference graph {name}: nodes={len(self.nodes)} edges={self.num_edges} colors={self.num_colors}".replace(" :", ":")]
        lines.append("edges:")
        lines += [f"  {a} — {b}" for a, b in self.edges()] or ["  (none)"]
        lines.append("greedy coloring (nodes by decreasing degree):")
        lines += [f"  {n} (degree {len(self.adj[n])}) -> c{self.colors[n] + 1}" for n in self.order]
        return "\n".join(lines)

    def to_dot(self, name="interference"):
        lines = [f'graph "{name}" {{', "  node [style=filled, fontname=monospace];"]
        for n in self.nodes:
            c = PALETTE[self.colors[n] % len(PALETTE)]
            lines.append(f'  "{n}" [label="{n}\\nc{self.colors[n] + 1}", fillcolor="{c}"];')
        lines += [f'  "{a}" -- "{b}";' for a, b in self.edges()]
        lines.append("}")
        return "\n".join(lines)


def interference_graph(cfg: CFG, include_vars=True):
    live_in, live_out = liveness(cfg)
    order, adj = {}, {}

    def touch(r):
        order.setdefault(r, None)
        adj.setdefault(r, set())

    def edge(a, b):
        if a != b:
            touch(a), touch(b)
            adj[a].add(b)
            adj[b].add(a)
    for b in cfg.blocks:
        live = set(live_out[b.label])
        for ins in reversed(b.instrs):
            for r in ins.defs() + ins.uses():
                touch(r)
            for d in ins.defs():
                for l in live:
                    if ins.op == "copy" and l in ins.args:
                        continue                 # копия: значения совпадают
                    edge(d, l)
            live -= set(ins.defs())
            live |= set(ins.uses())
    entry_live = list(live_in[cfg.entry])
    for i, a in enumerate(entry_live):           # значения, живые на входе (параметры), конфликтуют друг с другом
        for b in entry_live[i + 1:]:
            edge(a, b)
    keep = [n for n in order if include_vars or isinstance(n, Temp)]
    ks = set(keep)
    return keep, {n: {m for m in adj[n] if m in ks} for n in keep}


def greedy_color(nodes, adj, order="degree") -> Coloring:
    seq = sorted(nodes, key=lambda n: (-len(adj[n]), str(n))) if order == "degree" else list(nodes)
    colors = {}
    for n in seq:
        used = {colors[m] for m in adj[n] if m in colors}
        c = 0
        while c in used:
            c += 1
        colors[n] = c
    return Coloring(list(nodes), adj, colors, seq)


def color_function(func: Function, include_vars=True, order="degree") -> Coloring:
    nodes, adj = interference_graph(CFG.build(func.body), include_vars)
    return greedy_color(nodes, adj, order)


def liveness_text(func: Function) -> str:
    """live-out после каждой инструкции (как в таблице презентации)."""
    cfg = CFG.build(func.body)
    _, live_out = liveness(cfg)
    nm = cfg.names()
    lines = [f"liveness {func.name}  (live-out после инструкции):"]
    for b in cfg.blocks:
        live = set(live_out[b.label])
        rows = []
        for ins in reversed(b.instrs):
            rows.append((str(ins), sorted(map(str, live))))
            live -= set(ins.defs())
            live |= set(ins.uses())
        lines.append(f"{nm[b.label]}:")
        for text, lv in reversed(rows):
            lines.append(f"    {text:<24} {{{', '.join(lv)}}}")
    return "\n".join(lines)
