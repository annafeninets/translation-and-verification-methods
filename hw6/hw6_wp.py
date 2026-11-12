"""HW6. Логика Хоара и слабые предусловия.

Мини-генератор VC для императивного языка в стиле Funny:
  skip | x := e | S1; S2 | if c then S1 else S2 | while c [inv I] [var V] do S
Считает wp (подстановкой), собирает условия верификации (VC) для циклов,
проверяет их ограниченным перебором (не замена доказательству!) и
тестирует программы интерпретатором (проверка P/Q/инварианта на входах).
Запуск: python hw6_wp.py  -> печатает результат и пишет HW6_report.md
"""
import ast, itertools, random, os

# ---------- выражения / формулы (синтаксис Python: and, or, not, //, %) ----------
def expr(s): return ast.parse(s, mode="eval").body
def norm(s): return ast.unparse(expr(s))

def sub(f, v, e):
    """f[v := e] — подстановка выражения e вместо переменной v."""
    class T(ast.NodeTransformer):
        def visit_Name(self, n): return expr(e) if n.id == v else n
    return ast.unparse(T().visit(expr(f)))

def fv(*fs):
    return sorted({n.id for f in fs for n in ast.walk(expr(f)) if isinstance(n, ast.Name)})

def funny(s):  # вывод в стиле Funny
    class T(ast.NodeTransformer):
        def visit_UnaryOp(self, n):
            self.generic_visit(n)
            if isinstance(n.op, ast.Not):
                return ast.Call(ast.Name("!", ast.Load()), [n.operand], [])
            return n
    t = ast.unparse(T().visit(expr(s)))
    return (t.replace(" and ", " && ").replace(" or ", " || ")
            .replace("//", "/").replace("True", "true"))

# ---------- AST программ ----------
class Skip: pass
class Assign:
    def __init__(s, v, e): s.v, s.e = v, e
class Seq:
    def __init__(s, *ss): s.ss = list(ss)
class If:
    def __init__(s, c, t, e=None): s.c, s.t, s.e = c, t, e or Skip()
class While:
    def __init__(s, c, inv, body, var): s.c, s.inv, s.body, s.var = c, inv, body, var

def pp(s, i=0):
    p = "  " * i
    if isinstance(s, Skip): return p + "skip;"
    if isinstance(s, Assign): return f"{p}{s.v} := {funny(s.e)};"
    if isinstance(s, Seq): return "\n".join(pp(x, i) for x in s.ss)
    if isinstance(s, If):
        r = f"{p}if ({funny(s.c)}) {{\n{pp(s.t, i+1)}\n{p}}}"
        if not isinstance(s.e, Skip): r += f" else {{\n{pp(s.e, i+1)}\n{p}}}"
        return r
    if isinstance(s, While):
        return (f"{p}while ({funny(s.c)})\n{p}  invariant {funny(s.inv)}\n"
                f"{p}  variant {funny(s.var)}\n{p}{{\n{pp(s.body, i+1)}\n{p}}}")

# ---------- wp и генерация VC ----------
def wp(s, Q, vcs):
    if isinstance(s, Skip): return Q
    if isinstance(s, Assign): return sub(Q, s.v, s.e)                      # аксиома присваивания
    if isinstance(s, Seq):                                                  # правило композиции
        for x in reversed(s.ss): Q = wp(x, Q, vcs)
        return Q
    if isinstance(s, If):                                                   # правило ветвления
        a, b = wp(s.t, Q, vcs), wp(s.e, Q, vcs)
        return norm(f"(not ({s.c}) or ({a})) and (({s.c}) or ({b}))")
    if isinstance(s, While):                                                # правило цикла
        I, c = s.inv, s.c
        vcs.append(("инвариант ∧ ¬cond ⇒ Q", f"({I}) and not ({c})", Q))
        vcs.append(("инвариант сохраняется: I ∧ cond ⇒ wp(body, I)", f"({I}) and ({c})", wp(s.body, I, vcs)))
        vcs.append(("ограниченность: I ∧ cond ⇒ V > 0", f"({I}) and ({c})", f"({s.var}) > 0"))
        vcs.append(("убывание: I ∧ cond ∧ v0=V ⇒ wp(body, V < v0)",
                    f"({I}) and ({c}) and v0_ == ({s.var})", wp(s.body, f"({s.var}) < v0_", [])))
        return norm(I)

def trace(s, Q):
    """wp после каждого оператора верхнего уровня (идём с конца)."""
    ss = s.ss if isinstance(s, Seq) else [s]
    rows = []
    for x in reversed(ss):
        W = wp(x, Q, [])
        rows.append((x, Q, W)); Q = W
    return list(reversed(rows)), Q

# ---------- ограниченная проверка импликации ----------
def implies(prem, concl):
    names = fv(prem, concl)
    m = max(5, min(12, int(300000 ** (1 / max(1, len(names))))))
    vals = range(-2, -2 + m)
    cp, cc = compile(prem, "p", "eval"), compile(concl, "c", "eval")
    hits = 0
    for t in itertools.product(vals, repeat=len(names)):
        env = dict(zip(names, t))
        try:
            if not eval(cp, {}, env): continue
            hits += 1
            if not eval(cc, {}, env): return False, hits, env
        except ZeroDivisionError:
            continue
    return True, hits, None

# ---------- интерпретатор (для бонусных тестов) ----------
def run(s, env, spec):
    if isinstance(s, Skip): return
    if isinstance(s, Assign): env[s.v] = eval(s.e, {}, env)
    elif isinstance(s, Seq):
        for x in s.ss: run(x, env, spec)
    elif isinstance(s, If): run(s.t if eval(s.c, {}, env) else s.e, env, spec)
    elif isinstance(s, While):
        while True:
            assert eval(s.inv, {}, env), f"инвариант нарушен: {env}"
            if not eval(s.c, {}, env): break
            v0 = eval(s.var, {}, env)
            run(s.body, env, spec)
            assert 0 <= eval(s.var, {}, env) < v0, f"variant не убывает: {env}"

# ---------- программы ----------
W = While
PROGS = [
  dict(name="max2", params="x, y", ret="m",
       P="True", Q="m >= x and m >= y and (m == x or m == y)",
       body=If("x >= y", Assign("m", "x"), Assign("m", "y")),
       gen=lambda: dict(x=random.randint(-20, 20), y=random.randint(-20, 20))),
  dict(name="sum_to_n", params="n", ret="s",
       P="n >= 0", Q="2*s == n*(n+1)",
       body=Seq(Assign("s", "0"), Assign("i", "0"),
                W("i < n", "0 <= i and i <= n and 2*s == i*(i+1)",
                  Seq(Assign("i", "i + 1"), Assign("s", "s + i")), "n - i")),
       gen=lambda: dict(n=random.randint(0, 30))),
  dict(name="divmod", params="x, y", ret="q, r",
       P="x >= 0 and y > 0", Q="x == q*y + r and 0 <= r and r < y",
       body=Seq(Assign("q", "0"), Assign("r", "x"),
                W("r >= y", "y > 0 and r >= 0 and x == q*y + r",
                  Seq(Assign("r", "r - y"), Assign("q", "q + 1")), "r")),
       gen=lambda: dict(x=random.randint(0, 100), y=random.randint(1, 15))),
  dict(name="power", params="x, n", ret="res",
       P="n >= 0", Q="res == x**n",
       body=Seq(Assign("res", "1"), Assign("p", "x"), Assign("k", "n"),
                W("k > 0", "n >= 0 and k >= 0 and res * p**k == x**n",
                  If("k % 2 == 1",
                     Seq(Assign("res", "res * p"), Assign("k", "k - 1")),
                     Seq(Assign("p", "p * p"), Assign("k", "k // 2"))), "k")),
       gen=lambda: dict(x=random.randint(-5, 5), n=random.randint(0, 12))),
]

def main():
    random.seed(1)
    out = ["# HW6. Логика Хоара и слабые предусловия\n",
           "Язык фрагментов — Funny (лаконичный вариант: `:=`, `if/else`, `while` с `invariant`/`variant`). "
           "Вычисление wp и VC выполнено автоматически скриптом `hw6_wp.py` "
           "(подстановка + правила ниже), затем проверено ограниченным перебором и тестами.\n",
           "## Используемые правила\n",
           "- `wp(x := e, Q) = Q[x := e]`\n- `wp(S1; S2, Q) = wp(S1, wp(S2, Q))`\n"
           "- `wp(if c then S1 else S2, Q) = (c ⇒ wp(S1,Q)) ∧ (¬c ⇒ wp(S2,Q))`\n"
           "- `wp(while c inv I, Q) = I`, при условиях: `I ∧ ¬c ⇒ Q`, `I ∧ c ⇒ wp(body, I)`, "
           "`I ∧ c ⇒ V > 0`, `I ∧ c ∧ v0 = V ⇒ wp(body, V < v0)` (завершение)\n"]
    allok = True
    for n, pr in enumerate(PROGS, 1):
        vcs = []
        rows, Wtot = trace(pr["body"], pr["Q"])
        # VC циклов собираем отдельным проходом
        wp(pr["body"], pr["Q"], vcs)
        vcs.append(("предусловие ⇒ wp(программа, Q)", pr["P"], Wtot))
        out.append(f"## {n}. `{pr['name']}`\n")
        out.append("```\n" + f"fun {pr['name']}({pr['params']}) returns ({pr['ret']})\n"
                   f"  requires {funny(pr['P'])}\n  ensures {funny(pr['Q'])}\n{{\n"
                   + pp(pr["body"], 1) + "\n}\n```\n")
        out.append("**Вычисление wp (с конца к началу):**\n")
        out.append("| оператор | Q после | wp до |\n|---|---|---|")
        for s, Q, Wp in rows:
            first = pp(s).splitlines()[0].strip().replace("|", "\\|")
            q_ = funny(Q).replace("|", "\\|"); w_ = funny(Wp).replace("|", "\\|")
            out.append(f"| `{first}` | `{q_}` | `{w_}` |")
        out.append("\n**Условия верификации:**\n")
        for name, prem, concl in vcs:
            ok, hits, ce = implies(norm(prem), norm(concl))
            allok &= ok
            out.append(f"- {name}: **{'выполнено' if ok else 'НАРУШЕНО '+str(ce)}** "
                       f"(проверено на {hits} состояниях)\n  - `{funny(prem)}`  ⇒  `{funny(concl)}`")
        # тесты
        bad = 0
        for _ in range(500):
            env = pr["gen"](); assert eval(pr["P"], {}, env)
            try:
                run(pr["body"], env, None)
                assert eval(pr["Q"], {}, env)
            except AssertionError as ex:
                bad += 1
        allok &= bad == 0
        out.append(f"\n**Тесты (бонус):** 500 случайных входов с P, проверены инвариант на каждой итерации, "
                   f"убывание variant и Q: нарушений {bad}.\n")
    out.append("""## Ручное доказательство (эскиз для сдачи)

1. **max2.** Ветвление: в ветке `x >= y` после `m := x` имеем `m >= x`, `m >= y`, `m == x`; симметрично во второй ветке (`y > x`). Значит `P = true ⇒ wp`.
2. **sum_to_n.** Инициализация даёт `s=0, i=0`: `0 ≤ 0 ≤ n` (из `n ≥ 0`), `2·0 = 0·1`. Шаг: после `i := i+1; s := s+i` верно `2(s+i+1) = (i+1)(i+2)` при `2s = i(i+1)`. Выход: `i ≤ n ∧ ¬(i<n) ⇒ i=n`, откуда Q. Завершение: `n−i` целое, убывает на 1, при входе в тело `> 0`.
3. **divmod.** Инвариант `x = q·y + r ∧ r ≥ 0 ∧ y > 0`. Шаг: `x = (q+1)·y + (r−y)`, `r−y ≥ 0` из `r ≥ y`. Выход: `r < y` из `¬(r ≥ y)`. Завершение: `r` убывает на `y ≥ 1`, `r > 0` в теле.
4. **power.** Инвариант `res·p^k = x^n`. Нечётное `k`: `(res·p)·p^(k−1) = res·p^k`; чётное: `res·(p²)^(k/2) = res·p^k`. Выход `k = 0 ⇒ res = x^n`. Завершение: `k` строго убывает (`k−1` или `k÷2` при `k>0`), `k ≥ 0`.

## Сложности

- Инварианты: нужно добавлять «неизменяемые» факты (`y > 0`, `n ≥ 0`), иначе не доказывается убывание variant и сохранение инварианта.
- Ветвление внутри цикла (power): wp тела разрастается, удобна нормализация формул/упрощение.
- Перебор на ограниченной области — только sanity-check, не доказательство.

## Связь с проектом (VC-генератор)

- `wp(x := e, Q)` → подстановка в AST формулы (функция `sub`); `;` → свёртка тела справа налево; `if` → конъюнкция двух импликаций.
- `while` → генератор выдаёт 4 VC (вход/выход, сохранение, ограниченность, убывание) и возвращает `I` как wp; именно такие тройки передаются SMT-решателю (вместо перебора).
- Вызовы функций: подстановка `requires/ensures` вызываемой функции (modular verification), здесь не использовались.
""")
    out.append(f"\n**Итог автоматической проверки: {'все VC выполнены' if allok else 'ЕСТЬ НАРУШЕНИЯ'}.**\n")
    text = "\n".join(out)
    here = os.path.dirname(os.path.abspath(__file__))
    open(os.path.join(here, "HW6_report.md"), "w", encoding="utf-8").write(text)
    print(text)

if __name__ == "__main__":
    main()
