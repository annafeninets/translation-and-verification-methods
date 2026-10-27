#!/usr/bin/env python3
"""
HW5. Темпоральные спецификации и проверка моделей — реализация на чистом Python
(без Spin/NuSMV): явный (explicit-state) model checker.

Модель: взаимное исключение для 2 процессов, три варианта
  peterson   — алгоритм Петерсона (корректный)
  naive      — «проверил — потом поднял флаг» (нарушает взаимное исключение)
  flags_only — «поднял флаг — жду, пока чужой опустится» (взаимная блокировка)

Свойства: LTL (безопасность G φ, живость G(p -> F q) при справедливости)
и CTL (EX/EF/EG/EU/AX/AF/AG/AU, фикспоинты по Клини).

Запуск:  python3 hw5_modelcheck.py [--variant all|peterson|naive|flags_only] [--report report.md]
"""
import argparse, re, sys, time, tracemalloc
from collections import deque

# ============================================================ МОДЕЛЬ
# состояние: (pc0, pc1, flag0, flag1, turn)
# pc: 0 idle, 1 L1, 2 L2, 3 wait, 4 CS.  turn in {0,1}. Начальное: (0,0,0,0,0)
PC = {0: 'idle', 1: 'L1', 2: 'L2', 3: 'wait', 4: 'CS'}
VARIANTS = ('peterson', 'naive', 'flags_only')
INIT = (0, 0, 0, 0, 0)


def step(variant, s, i):
    """Один атомарный шаг процесса i. Ожидание реализовано как self-loop
    (процесс всегда может сделать шаг, взаимных тупиков 'без переходов' нет)."""
    pc = [s[0], s[1]]; f = [s[2], s[3]]; turn = s[4]; j = 1 - i
    p = pc[i]
    if p == 0:
        pc[i] = 1                                   # хочу в КС
    elif p == 1:
        if variant == 'peterson':
            f[i] = 1; pc[i] = 2                     # flag[i] = 1
        elif variant == 'naive':
            if f[j] == 0: pc[i] = 2                 # while flag[j]: spin
        else:                                       # flags_only
            f[i] = 1; pc[i] = 3
    elif p == 2:
        if variant == 'peterson':
            turn = j; pc[i] = 3                     # turn = j
        else:                                       # naive
            f[i] = 1; pc[i] = 4                     # flag[i] = 1; вход в КС
    elif p == 3:
        if variant == 'peterson':
            if f[j] == 0 or turn == i: pc[i] = 4    # while flag[j] and turn==j
        else:                                       # flags_only
            if f[j] == 0: pc[i] = 4
    else:                                           # p == 4: выход из КС
        f[i] = 0; pc[i] = 0
    return (pc[0], pc[1], f[0], f[1], turn)


def atoms(s):
    pc0, pc1, f0, f1, t = s
    return {
        'crit0': pc0 == 4, 'crit1': pc1 == 4,
        'try0': pc0 in (1, 2, 3), 'try1': pc1 in (1, 2, 3),
        'wait0': pc0 == 3, 'wait1': pc1 == 3,
        'idle0': pc0 == 0, 'idle1': pc1 == 0,
        'flag0': f0 == 1, 'flag1': f1 == 1,
        'turn0': t == 0, 'turn1': t == 1,
    }


class Kripke:
    """Достижимая часть структуры Крипке. succ[u] = [(процесс, v)], pred[v] = {u}."""
    def __init__(self, variant, sym=False):
        self.variant = variant
        swap = lambda s: (s[1], s[0], s[3], s[2], 1 - s[4] if variant == 'peterson' else s[4])
        canon = (lambda s: min(s, swap(s))) if sym else (lambda s: s)
        init = canon(INIT)
        idx = {init: 0}; self.states = [init]; self.succ = []
        i = 0
        while i < len(self.states):
            s = self.states[i]; edges = []
            for p in (0, 1):
                t = canon(step(variant, s, p))
                if t not in idx:
                    idx[t] = len(self.states); self.states.append(t)
                edges.append((p, idx[t]))
            self.succ.append(edges); i += 1
        n = len(self.states)
        self.init = 0
        self.all = set(range(n))
        self.pred = [set() for _ in range(n)]
        for u, es in enumerate(self.succ):
            for _, v in es: self.pred[v].add(u)
        self.label = {}
        for u, s in enumerate(self.states):
            for a, val in atoms(s).items():
                self.label.setdefault(a, set())
                if val: self.label[a].add(u)
        self.ntrans = sum(len(e) for e in self.succ)


def fmt(K, s):
    a = K.states[s]
    return f"pc0={PC[a[0]]:<4} pc1={PC[a[1]]:<4} flag=({a[2]},{a[3]}) turn={a[4]}"


def show(K, steps, n0=0):
    out = []
    for k, (p, s) in enumerate(steps):
        tag = 'init' if p is None else f'P{p}'
        out.append(f"    {n0 + k:>2}. {tag:<4} {fmt(K, s)}")
    return out


# ============================================================ ГРАФОВЫЕ УТИЛИТЫ
def bfs(K, srcs, goal, allowed=None):
    """Кратчайший путь [(None,s0),(proc,s1),...] из srcs в goal (внутри allowed)."""
    prev = {}; dq = deque()
    for s in srcs:
        if allowed is not None and s not in allowed: continue
        prev[s] = None; dq.append(s)
    while dq:
        u = dq.popleft()
        if u in goal:
            path = []; cur = u
            while prev[cur] is not None:
                pu, p = prev[cur]; path.append((p, cur)); cur = pu
            path.append((None, cur)); path.reverse(); return path
        for p, v in K.succ[u]:
            if v in prev or (allowed is not None and v not in allowed): continue
            prev[v] = (u, p); dq.append(v)
    return None


def sccs(K, nodes):
    """Итеративный алгоритм Тарьяна на подграфе nodes."""
    index = {}; low = {}; onst = set(); st = []; res = []; c = 0
    for root in nodes:
        if root in index: continue
        index[root] = low[root] = c; c += 1; st.append(root); onst.add(root)
        work = [(root, iter(K.succ[root]))]
        while work:
            u, it = work[-1]; adv = False
            for _, v in it:
                if v not in nodes: continue
                if v not in index:
                    index[v] = low[v] = c; c += 1; st.append(v); onst.add(v)
                    work.append((v, iter(K.succ[v]))); adv = True; break
                elif v in onst:
                    low[u] = min(low[u], index[v])
            if adv: continue
            work.pop()
            if work: low[work[-1][0]] = min(low[work[-1][0]], low[u])
            if low[u] == index[u]:
                comp = set()
                while True:
                    w = st.pop(); onst.discard(w); comp.add(w)
                    if w == u: break
                res.append(comp)
    return res


def fair_sccs(K, nodes, fair):
    """Нетривиальные SCC, где у каждого процесса из fair есть ребро (слабая справедливость)."""
    out = []
    for c in sccs(K, nodes):
        edges = [(u, p, v) for u in c for p, v in K.succ[u] if v in c]
        if edges and all(any(e[1] == k for e in edges) for k in fair):
            out.append((c, edges))
    return out


def build_cycle(K, comp, edges, fair, entry):
    """Цикл внутри SCC из entry в entry, содержащий ребро каждого процесса из fair."""
    targets = [next(e for e in edges if e[1] == k) for k in fair] or [edges[0]]
    cur = entry; steps = []
    for u, p, v in targets:
        steps += bfs(K, [cur], {u}, allowed=comp)[1:]
        steps.append((p, v)); cur = v
    steps += bfs(K, [cur], {entry}, allowed=comp)[1:]
    return steps


def eg_lasso(K, A, start):
    """Лассо из start, целиком лежащее в множестве A (витнес для EG A)."""
    good = set()
    comps = {}
    for c in sccs(K, A):
        edges = [(u, p, v) for u in c for p, v in K.succ[u] if v in c]
        if edges:
            good |= c
            for u in c: comps[u] = (c, edges)
    stem = bfs(K, [start], good, allowed=A)
    if stem is None: return None
    entry = stem[-1][1]; c, edges = comps[entry]
    return stem, build_cycle(K, c, edges, [], entry)


def lasso_lines(K, stem, cycle):
    L = show(K, stem)
    L.append(f"    ↻ цикл (повторяется бесконечно; замыкается на состояние №{len(stem) - 1}):")
    L += show(K, cycle, n0=len(stem))
    return L


# ============================================================ CTL
TOK = re.compile(r"->|[()\[\]!&|]|[A-Za-z_][A-Za-z_0-9]*")
UN = ('EX', 'AX', 'EF', 'AF', 'EG', 'AG')


def parse(text):
    toks = TOK.findall(text); pos = [0]
    def peek(): return toks[pos[0]] if pos[0] < len(toks) else None
    def eat(t=None):
        x = peek()
        if t is not None and x != t: raise SyntaxError(f"ожидалось {t}, получено {x} в «{text}»")
        pos[0] += 1; return x
    def imp():
        a = orr()
        if peek() == '->': eat(); return ('imp', a, imp())
        return a
    def orr():
        a = andd()
        while peek() == '|': eat(); a = ('or', a, andd())
        return a
    def andd():
        a = un()
        while peek() == '&': eat(); a = ('and', a, un())
        return a
    def un():
        t = peek()
        if t == '!': eat(); return ('not', un())
        if t in UN: eat(); return (t, un())
        if t in ('E', 'A'):
            eat(); eat('['); a = imp(); eat('U'); b = imp(); eat(']')
            return ('EU' if t == 'E' else 'AU', a, b)
        if t == '(':
            eat(); a = imp(); eat(')'); return a
        if t in ('true', 'false'): eat(); return (t,)
        return ('ap', eat())
    r = imp()
    if peek() is not None: raise SyntaxError(f"лишние токены в «{text}»")
    return r


def lfp_EU(K, A, B, hist=None):
    Z = set(B)
    if hist is not None: hist.append(len(Z))
    while True:
        new = {u for u in A if u not in Z and any(v in Z for _, v in K.succ[u])}
        if not new: break
        Z |= new
        if hist is not None: hist.append(len(Z))
    return Z


def gfp_EG(K, A, hist=None):
    Z = set(A)
    if hist is not None: hist.append(len(Z))
    while True:
        new = {u for u in Z if any(v in Z for _, v in K.succ[u])}
        if new == Z: break
        Z = new
        if hist is not None: hist.append(len(Z))
    return Z


class Checker:
    def __init__(self, K): self.K = K; self.cache = {}
    def sat(self, f):
        if f in self.cache: return self.cache[f]
        K = self.K; op = f[0]; S = K.all
        if op == 'true': r = set(S)
        elif op == 'false': r = set()
        elif op == 'ap':
            if f[1] not in K.label: raise KeyError(f"неизвестный атом {f[1]}")
            r = K.label[f[1]]
        elif op == 'not': r = S - self.sat(f[1])
        elif op == 'and': r = self.sat(f[1]) & self.sat(f[2])
        elif op == 'or': r = self.sat(f[1]) | self.sat(f[2])
        elif op == 'imp': r = (S - self.sat(f[1])) | self.sat(f[2])
        elif op == 'EX':
            X = self.sat(f[1]); r = {u for u in S if any(v in X for _, v in K.succ[u])}
        elif op == 'EU': r = lfp_EU(K, self.sat(f[1]), self.sat(f[2]))
        elif op == 'EG': r = gfp_EG(K, self.sat(f[1]))
        elif op == 'EF': r = lfp_EU(K, S, self.sat(f[1]))
        elif op == 'AX': r = self.sat(('not', ('EX', ('not', f[1]))))
        elif op == 'AF': r = self.sat(('not', ('EG', ('not', f[1]))))
        elif op == 'AG': r = self.sat(('not', ('EF', ('not', f[1]))))
        elif op == 'AU':
            a, b = f[1], f[2]; nb = ('not', b)
            r = self.sat(('not', ('or', ('EU', nb, ('and', ('not', a), nb)), ('EG', nb))))
        else: raise ValueError(op)
        self.cache[f] = r; return r


def explain_ctl(K, C, f, holds):
    """Свидетельство / контрпример / обоснование отсутствия пути для формулы f."""
    op = f[0]; L = []
    n = len(K.all)
    if op in ('EF', 'EU', 'EG') and holds:
        if op == 'EF': path = bfs(K, [K.init], C.sat(f[1]))
        elif op == 'EU': path = bfs(K, [K.init], C.sat(f[2]), allowed=C.sat(f[1]) | C.sat(f[2]))
        else:
            st, cyc = eg_lasso(K, C.sat(f[1]), K.init)
            L.append("  свидетельство (путь-лассо из init, все состояния удовлетворяют φ):")
            return L + lasso_lines(K, st, cyc)
        L.append("  свидетельство (кратчайший путь из init):"); return L + show(K, path)
    if op in ('EF', 'EU', 'EG') and not holds:
        hist = []
        if op == 'EF': Z = lfp_EU(K, K.all, C.sat(f[1]), hist); nm = 'Z = μZ. φ ∨ EX Z'
        elif op == 'EU': Z = lfp_EU(K, C.sat(f[1]), C.sat(f[2]), hist); nm = 'Z = μZ. ψ ∨ (φ ∧ EX Z)'
        else: Z = gfp_EG(K, C.sat(f[1]), hist); nm = 'Z = νZ. φ ∧ EX Z'
        L.append(f"  нужного пути нет. Вычисление {nm}: |Z| по итерациям = {hist}, "
                 f"финал |Z|={len(Z)} из {n}; init ∉ Z.")
        if op == 'EF':
            L.append(f"  Все состояния ({n}) достижимы из init, и ни одно не удовлетворяет φ "
                     f"(|φ|={hist[0]}) — значит путь к φ-состоянию невозможен.")
        else:
            L.append("  Неподвижная точка не содержит init ⇒ ни один путь из init не обладает свойством "
                     "(один неудачный путь этого не доказывал бы — проверены ВСЕ пути через множество Z).")
        return L
    if op == 'AG' and holds:
        return [f"  φ-подформула истинна во всех {n} достижимых состояниях (S \\ EF¬φ = S)."]
    if op == 'AG' and not holds:
        g = f[1]; bad = K.all - C.sat(g)
        path = bfs(K, [K.init], bad)
        L.append("  контрпример: кратчайший путь из init в состояние, нарушающее подформулу:")
        L += show(K, path)
        s = path[-1][1]
        if g[0] == 'imp' and g[2][0] == 'AF':
            nb = K.all - C.sat(g[2][1])
            r = eg_lasso(K, nb, s)
            L.append("  далее из этого состояния существует бесконечный путь, где ψ не наступает никогда:")
            L += lasso_lines(K, r[0], r[1])
        if g[0] == 'EF':
            reach = {s}; dq = deque([s])
            while dq:
                u = dq.popleft()
                for _, v in K.succ[u]:
                    if v not in reach: reach.add(v); dq.append(v)
            hit = reach & C.sat(g[1])
            L.append(f"  обоснование: из последнего состояния достижимых состояний: {len(reach)}, "
                     f"φ выполняется в {len(hit)} из них ⇒ EF φ ложно.")
        return L
    if op == 'AF' and not holds:
        r = eg_lasso(K, K.all - C.sat(f[1]), K.init)
        return ["  контрпример: путь, на котором φ не наступает никогда:"] + lasso_lines(K, *r)
    return L


# ============================================================ LTL-ФРАГМЕНТ
def check_G(K, C, phi):
    bad = K.all - C.sat(parse(phi))
    path = bfs(K, [K.init], bad)
    return path is None, path


def check_response(K, C, p, q, fair):
    """G(p -> F q) при слабой справедливости fair (процессы, делающие шаги бесконечно часто).
    Нарушение = достижимое p∧¬q состояние, из которого внутри ¬q есть (справедливый) цикл."""
    notq = K.all - C.sat(parse(q)); P = C.sat(parse(p))
    fsc = fair_sccs(K, notq, fair)
    good = set().union(*[c for c, _ in fsc]) if fsc else set()
    can = set(good); dq = deque(good)
    while dq:
        v = dq.popleft()
        for u in K.pred[v]:
            if u in notq and u not in can: can.add(u); dq.append(u)
    bad = P & can
    if not bad: return True, None
    prefix = bfs(K, [K.init], bad)
    s = prefix[-1][1]
    to_scc = bfs(K, [s], good, allowed=notq)
    entry = to_scc[-1][1]
    comp, edges = next((c, e) for c, e in fsc if entry in c)
    stem = prefix + to_scc[1:]
    cyc = build_cycle(K, comp, edges, list(fair), entry)
    return False, (stem, cyc)


# ============================================================ СВОЙСТВА
LTL = [  # id, описание, ("G", φ) | ("R", p, q, fair)
    ('S1', 'Взаимное исключение: никогда обе в КС', ('G', "!(crit0 & crit1)"), "G ¬(crit0 ∧ crit1)"),
    ('S2', 'P0 в КС ⇒ его флаг поднят', ('G', "crit0 -> flag0"), "G (crit0 → flag0)"),
    ('S3', 'P0 в КС, а P1 ждёт ⇒ turn = 0', ('G', "(crit0 & wait1) -> turn0"), "G ((crit0 ∧ wait1) → turn0)"),
    ('L1', 'Нет голодания P0 (при слабой справедливости)', ('R', "try0", "crit0", (0, 1)), "G (try0 → F crit0)  | fair"),
    ('L2', 'Нет голодания P1 (при слабой справедливости)', ('R', "try1", "crit1", (0, 1)), "G (try1 → F crit1)  | fair"),
    ('L1u', 'Нет голодания P0 БЕЗ справедливости', ('R', "try0", "crit0", ()), "G (try0 → F crit0)  | без fair"),
]
CTL = [
    ('C1', 'Взаимное исключение (CTL)', "AG !(crit0 & crit1)", "AG ¬(crit0 ∧ crit1)"),
    ('C2', 'КС достижима для P0 (∃, свидетельство)', "EF crit0", "EF crit0"),
    ('C3', 'Из любого состояния КС P0 остаётся достижимой', "AG EF crit0", "AG EF crit0"),
    ('C4', 'Обе в КС одновременно достижимо (∃, ожидаем ложь)', "EF (crit0 & crit1)", "EF (crit0 ∧ crit1)"),
    ('C5', 'Отклик CTL без справедливости', "AG (try0 -> AF crit0)", "AG (try0 → AF crit0)"),
    ('C6', 'P1 не в КС, пока P0 не войдёт', "E[ !crit1 U crit0 ]", "E[¬crit1 U crit0]"),
]


def measure(fn):
    tracemalloc.start(); t0 = time.perf_counter()
    r = fn()
    dt = time.perf_counter() - t0; peak = tracemalloc.get_traced_memory()[1]
    tracemalloc.stop(); return r, dt, peak


def run_variant(v, out, verbose):
    K = Kripke(v); C = Checker(K)
    out(f"\n## Вариант `{v}`: {len(K.states)} состояний, {K.ntrans} переходов\n")
    res = {}; resources = []
    for pid, desc, spec, ftxt in LTL:
        if spec[0] == 'G':
            (ok, tr), dt, mem = measure(lambda: check_G(K, C, spec[1]))
        else:
            (ok, tr), dt, mem = measure(lambda: check_response(K, C, spec[1], spec[2], spec[3]))
        res[pid] = ok; resources.append((pid, dt, mem))
        out(f"**{pid}** — {desc}\n\n`{ftxt}` → **{'ВЫПОЛНЕНО' if ok else 'НАРУШЕНО'}**")
        if not ok and tr is not None:
            out("```")
            if spec[0] == 'G':
                out("  контрпример (кратчайшая трасса до нарушения):")
                for l in show(K, tr): out(l)
            else:
                out("  контрпример-лассо (префикс до p∧¬q + цикл без q"
                    + (", в цикле шаги обоих процессов" if spec[3] else "") + "):")
                for l in lasso_lines(K, *tr): out(l)
            out("```")
        out("")
    for pid, desc, text, ftxt in CTL:
        f = parse(text)
        ok, dt, mem = measure(lambda: K.init in C.sat(f))
        res[pid] = ok; resources.append((pid, dt, mem))
        out(f"**{pid}** — {desc}\n\n`{ftxt}` → **{'ВЫПОЛНЕНО' if ok else 'НАРУШЕНО'}**")
        ex = explain_ctl(K, C, f, ok)
        if ex and (verbose or not ok or f[0] in ('EF', 'EU', 'EG')):
            out("```"); [out(l) for l in ex]; out("```")
        out("")
    return res, resources, K


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--variant', default='all', choices=('all',) + VARIANTS)
    ap.add_argument('--report', default='report.md')
    ap.add_argument('--verbose', action='store_true')
    a = ap.parse_args()
    lines = []
    def out(s=''): lines.append(s); print(s)

    out("# HW5. Проверка моделей на Python — отчёт\n")
    out("Модель: 2 процесса, состояние `(pc0, pc1, flag0, flag1, turn)`, начальное `(0,0,0,0,0)`; "
        "шаги чередуются (interleaving), ожидание — self-loop. "
        "Справедливость: слабая, каждый процесс делает шаг бесконечно часто "
        "(в цикле контрпримера есть ребро каждого процесса). Инструмент: собственный explicit-state "
        "checker (`hw5_modelcheck.py`): BFS для инвариантов, SCC Тарьяна для лассо, фикспоинты для CTL.\n")
    variants = VARIANTS if a.variant == 'all' else (a.variant,)
    allres = {}; allresources = {}; Ks = {}
    for v in variants:
        allres[v], allresources[v], Ks[v] = run_variant(v, out, a.verbose)

    ids = [p[0] for p in LTL] + [p[0] for p in CTL]
    out("\n## Сводная таблица результатов (✓ выполнено / ✗ нарушено)\n")
    out("| Свойство | " + " | ".join(variants) + " |")
    out("|---|" + "---|" * len(variants))
    for pid in ids:
        out(f"| {pid} | " + " | ".join('✓' if allres[v][pid] else '✗' for v in variants) + " |")

    out("\n## Наблюдения: время и память (peak tracemalloc), вариант peterson\n")
    if 'peterson' in allresources:
        out("| Свойство | время, мс | память, КБ |"); out("|---|---|---|")
        for pid, dt, mem in allresources['peterson']:
            out(f"| {pid} | {dt * 1000:.3f} | {mem / 1024:.1f} |")

    out("\n## Эксперимент: редукция состояний (симметрия P0↔P1)\n")
    out("Для симметричных свойств (S1) состояния канонизируются как `min(s, swap(s))`.\n")
    out("| Вариант | состояний | с симметрией | S1 без / с симметрии |"); out("|---|---|---|---|")
    for v in variants:
        K0, K1 = Ks[v], Kripke(v, sym=True)
        r0 = check_G(K0, Checker(K0), "!(crit0 & crit1)")[0]
        r1 = check_G(K1, Checker(K1), "!(crit0 & crit1)")[0]
        out(f"| {v} | {len(K0.states)} | {len(K1.states)} | {r0} / {r1} |")
    out("\nПримечание: свойства с индексом процесса (L1, L2, S2, S3) несимметричны — "
        "к ним редукция по симметрии неприменима.")
    with open(a.report, 'w', encoding='utf-8') as fh: fh.write("\n".join(lines) + "\n")


if __name__ == '__main__':
    main()
