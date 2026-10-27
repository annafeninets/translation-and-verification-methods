"""Базовые блоки и CFG.

Лидеры: первая инструкция функции; цель перехода (метка); инструкция сразу после перехода.
Блок заканчивается goto/return; перед goto может стоять cond (пара cond+goto — двухстороннее ветвление).
Рёбра: goto → 1 преемник; cond+goto → 2 (true, false); «провал» в следующий блок — тоже ребро
(при построении он становится явным goto).
"""
from __future__ import annotations
from typing import Dict, List
from .ir import Instr, mk_goto, mk_return


class Block:
    def __init__(self, label: str):
        self.label = label
        self.instrs: List[Instr] = []
        self.succs: List[str] = []
        self.preds: List[str] = []

    @property
    def terminated(self):
        return bool(self.instrs) and self.instrs[-1].is_terminator

    def branch(self):
        """cond перед завершающим goto (или None)."""
        if len(self.instrs) >= 2 and self.instrs[-2].op == "cond":
            return self.instrs[-2]
        return None


class CFG:
    def __init__(self, blocks: List[Block]):
        self.blocks = blocks
        self.recompute()

    @property
    def entry(self) -> str:
        return self.blocks[0].label

    def by_label(self) -> Dict[str, Block]:
        return {b.label: b for b in self.blocks}

    def names(self) -> Dict[str, str]:
        return {b.label: f"B{i + 1}" for i, b in enumerate(self.blocks)}

    def recompute(self):
        by = self.by_label()
        for b in self.blocks:
            b.succs, b.preds = [], []
        for b in self.blocks:
            br, t = b.branch(), b.instrs[-1]
            targets = ([br.target] if br else []) + ([t.target] if t.op == "goto" else [])
            for l in targets:
                if l not in by:
                    raise ValueError(f"jump to unknown label {l}")
                if l not in b.succs:
                    b.succs.append(l)
        for b in self.blocks:
            for s in b.succs:
                if b.label not in by[s].preds:
                    by[s].preds.append(b.label)

    @staticmethod
    def build(instrs: List[Instr]) -> "CFG":
        blocks: List[Block] = []
        cur, dead = None, 0
        for ins in instrs:
            if ins.op == "label":
                if cur is not None and not cur.terminated:
                    cur.instrs.append(mk_goto(ins.target))          # провал → явное ребро
                cur = Block(ins.target)
                blocks.append(cur)
                continue
            if cur is None:
                cur = Block("entry")
                blocks.append(cur)
            elif cur.terminated:                                    # код после перехода без метки — недостижим
                cur = Block(f"_dead{dead}")
                dead += 1
                blocks.append(cur)
            cur.instrs.append(ins.copy())
        if cur is None:
            cur = Block("entry")
            blocks.append(cur)
        if not cur.terminated:
            cur.instrs.append(mk_return())
        for b in blocks:
            for k, ins in enumerate(b.instrs):
                if ins.op == "cond" and not (k == len(b.instrs) - 2 and b.instrs[-1].op == "goto"):
                    raise ValueError("cond must be immediately followed by goto")
        return CFG(blocks)

    def to_instrs(self) -> List[Instr]:
        """Линеаризация: безусловный goto на следующий блок убирается; метки остаются у целей переходов."""
        self.recompute()
        bodies = []
        for i, b in enumerate(self.blocks):
            nxt = self.blocks[i + 1].label if i + 1 < len(self.blocks) else None
            body = list(b.instrs)
            if body[-1].op == "goto" and body[-1].target == nxt and not b.branch():
                body = body[:-1]
            bodies.append((b.label, body))
        targets = {ins.target for _, body in bodies for ins in body if ins.op in ("goto", "cond")}
        res = []
        for label, body in bodies:
            if label in targets:
                res.append(Instr("label", target=label))
            res.extend(body)
        return res

    def remove_unreachable(self) -> bool:
        self.recompute()
        by = self.by_label()
        seen, stack = set(), [self.entry]
        while stack:
            l = stack.pop()
            if l in seen:
                continue
            seen.add(l)
            stack.extend(by[l].succs)
        if len(seen) == len(self.blocks):
            return False
        self.blocks = [b for b in self.blocks if b.label in seen]
        self.recompute()
        return True

    def simplify(self) -> bool:
        """cond с одинаковыми целями → goto; сквозные переходы; недостижимые блоки; слияние цепочек."""
        changed = False
        for b in self.blocks:
            br, g = b.branch(), b.instrs[-1]
            if br is not None and g.op == "goto" and br.target == g.target:
                b.instrs = b.instrs[:-2] + [g]
                changed = True
        while True:
            fwd = {b.label: b.instrs[0].target for b in self.blocks
                   if len(b.instrs) == 1 and b.instrs[0].op == "goto"
                   and b.label != self.entry and b.instrs[0].target != b.label}

            def resolve(l):
                seen = set()
                while l in fwd and l not in seen:
                    seen.add(l)
                    l = fwd[l]
                return l
            moved = False
            for b in self.blocks:
                for ins in b.instrs[-2:]:
                    if ins.op in ("goto", "cond"):
                        new = resolve(ins.target)
                        if new != ins.target:
                            ins.target, moved = new, True
            if not moved:
                break
            changed = True
        changed |= self.remove_unreachable()
        while True:
            self.recompute()
            by = self.by_label()
            for b in self.blocks:
                t = b.instrs[-1]
                if t.op == "goto" and not b.branch():
                    s = by[t.target]
                    if s is not b and s.label != self.entry and len(s.preds) == 1:
                        b.instrs = b.instrs[:-1] + s.instrs
                        self.blocks.remove(s)
                        changed = True
                        break
            else:
                break
        self.recompute()
        return changed

    def to_text(self, name="") -> str:
        self.recompute()
        nm = self.names()
        lines = [f"CFG {name}: {len(self.blocks)} block(s)".rstrip()]
        for i, b in enumerate(self.blocks):
            br, t = b.branch(), b.instrs[-1]
            if br is not None:
                edges = f"{nm[br.target]} (true), {nm[t.target]} (false)"
            elif t.op == "goto":
                edges = nm[t.target]
            else:
                edges = "— (exit)"
            tags = []
            if i == 0:
                tags.append("entry")
            if not b.label.startswith(("entry", "_dead")):
                tags.append(b.label)
            lines.append(f"{nm[b.label]}" + (f" [{', '.join(tags)}]" if tags else "") + f"  ->  {edges}")
            for ins in b.instrs:
                lines.append(f"    {ins}")
        return "\n".join(lines)

    def to_dot(self, name="cfg") -> str:
        nm = self.names()
        lines = [f'digraph "{name}" {{', '  node [shape=box, fontname="monospace"];']
        for i, b in enumerate(self.blocks):
            head = nm[b.label] + (" (entry)" if i == 0 else "")
            if not b.label.startswith(("entry", "_dead")):
                head += f" {b.label}:"
            body = "\\l".join(str(x).replace('"', "'") for x in b.instrs) + "\\l"
            lines.append(f'  "{nm[b.label]}" [label="{head}\\l{body}"];')
        for b in self.blocks:
            br, t = b.branch(), b.instrs[-1]
            if br is not None:
                lines.append(f'  "{nm[b.label]}" -> "{nm[br.target]}" [label="true"];')
                lines.append(f'  "{nm[b.label]}" -> "{nm[t.target]}" [label="false"];')
            elif t.op == "goto":
                lines.append(f'  "{nm[b.label]}" -> "{nm[t.target]}";')
        lines.append("}")
        return "\n".join(lines)
