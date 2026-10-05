"""НКА (конструкция Томпсона), ДКА (subset construction), минимизация (Хопкрофт)."""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass

ALPHABET_SIZE = 128  # алфавит фиксирован: ASCII, коды 0..127


class NFA:
    """НКА с ε-переходами. Рёбра помечены множествами кодов символов."""

    def __init__(self) -> None:
        self.eps: list[list[int]] = []
        self.edges: list[list[tuple[frozenset[int], int]]] = []
        self.start = 0
        # принимающее состояние -> (приоритет, имя токена); меньше число = выше приоритет
        self.accept: dict[int, tuple[int, str]] = {}

    def __len__(self) -> int:
        return len(self.eps)

    def new_state(self) -> int:
        self.eps.append([])
        self.edges.append([])
        return len(self.eps) - 1

    # --- фрагменты Томпсона: пара (вход, выход) ---
    def charset(self, codes) -> tuple[int, int]:
        s, e = self.new_state(), self.new_state()
        self.edges[s].append((frozenset(codes), e))
        return s, e

    def empty(self) -> tuple[int, int]:
        s, e = self.new_state(), self.new_state()
        self.eps[s].append(e)
        return s, e

    def concat(self, a, b) -> tuple[int, int]:
        self.eps[a[1]].append(b[0])
        return a[0], b[1]

    def alt(self, a, b) -> tuple[int, int]:
        s, e = self.new_state(), self.new_state()
        self.eps[s] += [a[0], b[0]]
        self.eps[a[1]].append(e)
        self.eps[b[1]].append(e)
        return s, e

    def star(self, a) -> tuple[int, int]:
        s, e = self.new_state(), self.new_state()
        self.eps[s] += [a[0], e]
        self.eps[a[1]] += [a[0], e]
        return s, e

    def plus(self, a) -> tuple[int, int]:
        s, e = self.new_state(), self.new_state()
        self.eps[s].append(a[0])
        self.eps[a[1]] += [a[0], e]
        return s, e

    def opt(self, a) -> tuple[int, int]:
        s, e = self.new_state(), self.new_state()
        self.eps[s] += [a[0], e]
        self.eps[a[1]].append(e)
        return s, e


@dataclass
class DFA:
    """Полный ДКА над ASCII (в том числе с явной ловушкой)."""

    trans: list[list[int]]   # trans[состояние][код символа] -> состояние
    labels: list[str | None]  # имя токена для принимающих состояний, иначе None
    start: int = 0

    def __len__(self) -> int:
        return len(self.trans)

    @property
    def trap(self) -> int | None:
        """Ловушка: непринимающее состояние, из которого все переходы ведут в него же."""
        for s, row in enumerate(self.trans):
            if self.labels[s] is None and all(t == s for t in row):
                return s
        return None


def eps_closure(nfa: NFA, states) -> frozenset[int]:
    seen = set(states)
    stack = list(seen)
    while stack:
        s = stack.pop()
        for t in nfa.eps[s]:
            if t not in seen:
                seen.add(t)
                stack.append(t)
    return frozenset(seen)


def nfa_to_dfa(nfa: NFA) -> DFA:
    """Subset construction. Пустое множество — это и есть ловушка (ДКА получается полным)."""
    start = eps_closure(nfa, {nfa.start})
    ids: dict[frozenset[int], int] = {start: 0}
    order = [start]
    trans: list[list[int]] = []
    i = 0
    while i < len(order):
        subset = order[i]
        move: dict[int, set[int]] = defaultdict(set)
        for s in subset:
            for codes, t in nfa.edges[s]:
                for c in codes:
                    move[c].add(t)
        row = []
        for c in range(ALPHABET_SIZE):
            target = eps_closure(nfa, move[c]) if c in move else frozenset()
            if target not in ids:
                ids[target] = len(order)
                order.append(target)
            row.append(ids[target])
        trans.append(row)
        i += 1

    labels: list[str | None] = []
    for subset in order:
        cands = [nfa.accept[s] for s in subset if s in nfa.accept]
        labels.append(min(cands)[1] if cands else None)  # побеждает токен с наименьшим приоритетом
    return DFA(trans, labels, 0)


def minimize(dfa: DFA) -> DFA:
    """Алгоритм Хопкрофта. Начальное разбиение — по имени токена (None = непринимающие)."""
    n = len(dfa)
    inv = [defaultdict(list) for _ in range(ALPHABET_SIZE)]
    for s in range(n):
        for c in range(ALPHABET_SIZE):
            inv[c][dfa.trans[s][c]].append(s)

    by_label: dict[str | None, set[int]] = defaultdict(set)
    for s in range(n):
        by_label[dfa.labels[s]].add(s)
    partition = [set(g) for g in by_label.values()]
    work = [set(g) for g in partition]

    while work:
        splitter = work.pop()
        for c in range(ALPHABET_SIZE):
            pre: set[int] = set()
            for t in splitter:
                pre.update(inv[c][t])
            if not pre:
                continue
            new_partition = []
            for block in partition:
                inter = block & pre
                if inter and len(inter) != len(block):
                    diff = block - pre
                    new_partition += [inter, diff]
                    if block in work:
                        work.remove(block)
                        work += [inter, diff]
                    else:
                        work.append(min(inter, diff, key=len))
                else:
                    new_partition.append(block)
            partition = new_partition

    block_of = {s: b for b, blk in enumerate(partition) for s in blk}
    rep = [next(iter(blk)) for blk in partition]

    # детерминированная нумерация: BFS от старта
    first = block_of[dfa.start]
    new_id = {first: 0}
    order = [first]
    i = 0
    while i < len(order):
        b = order[i]
        i += 1
        for c in range(ALPHABET_SIZE):
            nb = block_of[dfa.trans[rep[b]][c]]
            if nb not in new_id:
                new_id[nb] = len(order)
                order.append(nb)
    trans = [[new_id[block_of[dfa.trans[rep[b]][c]]] for c in range(ALPHABET_SIZE)] for b in order]
    labels = [dfa.labels[rep[b]] for b in order]
    return DFA(trans, labels, 0)
