import contextlib, io, itertools, json, os, tempfile, unittest
from hw4 import ast_nodes as A
from hw4.cfg import CFG
from hw4.diagnostics import CompileError
from hw4.frontend import compile_source
from hw4.interp import Interp
from hw4.ir import (Const, Program, Temp, Var, eval_binop, mk_binop, mk_call, mk_cond, mk_copy,
                    mk_goto, mk_label, mk_return, mk_unop)
from hw4.irgen import generate
from hw4.main import main
from hw4.opt import OPT_NAMES, OptConfig, normalize, optimize
from hw4.pipeline import build_pipeline
from hw4.regalloc import color_function
from tests import vlog

ROOT = os.path.join(os.path.dirname(__file__), "..")
EX = os.path.join(ROOT, "examples")


def read(path):
    with open(path, encoding="utf-8") as fh:
        return fh.read()


def load(name):
    return compile_source(read(os.path.join(EX, name)))


def lines(f):
    return [str(i) for i in f.body]


def one(src, spec, fn="f"):
    """Компилирует src, применяет оптимизации spec к функции fn и протоколирует вход/IR до/IR после."""
    conf = OptConfig.parse(spec)
    vlog.block("исходный код", src)
    vlog.say(f"флаги оптимизаций: {conf}")
    raw = generate(compile_source(src))
    b, a = normalize(raw.funcs[fn]), optimize(raw.funcs[fn], conf)
    vlog.ir("IR до оптимизаций", b)
    vlog.ir("IR после оптимизаций", a)
    return b, a


def run_main(argv):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = main(argv)
    return code, out.getvalue(), err.getvalue()


CASES = [  # (файл, функция, список входов)
    ("arith.src", "compute", [(0, 0), (3, 4), (-5, 7), (100, -3)]),
    ("arith.src", "divmod", [(7, 2), (-7, 2), (7, -2), (-7, -2), (5, 5)]),
    ("branches.src", "classify", [(n,) for n in (-20, -5, -1, 0, 1, 2, 50)]),
    ("branches.src", "abs", [(-3,), (0,), (9,)]),
    ("branches.src", "between", [(1, 2), (3, 20), (0, 0), (5, 1)]),
    ("branches.src", "always", [(0,), (41,)]),
    ("loops.src", "sum_to", [(0,), (1,), (10,), (50,)]),
    ("loops.src", "gcd", [(48, 18), (17, 5), (7, 0)]),
    ("loops.src", "fact", [(0,), (1,), (6,), (10,)]),
    ("loops.src", "collatz", [(1,), (6,), (27,)]),
    ("calls.src", "fib", [(0,), (1,), (10,)]),
    ("calls.src", "main", [(0,), (7,)]),
    ("f.src", "f", [(5,), (0,), (-3,), (100,)]),
]
FILES = ("f.src", "arith.src", "branches.src", "loops.src", "calls.src")


class SlideExample(unittest.TestCase):
    """Сквозной пример f(x) из презентации: 7 → 3 инструкции, 4 → 2 темпа, 2 цвета, CFG из 3 блоков."""

    def setUp(self):
        self.src = read(os.path.join(EX, "f.src"))
        self.before, self.after, self.m = build_pipeline(load("f.src"), OptConfig.parse("const,algebraic,dce"))

    def test_ir_before(self):
        """ЧТО ДЕЛАЕТ: компилирует examples/f.src в IR без оптимизаций (чистый IR).
ПРОВЕРЯЕТ: IR до оптимизаций совпадает с таблицей из презентации — каждое выражение разложено в
  трёхадресные инструкции с темпами t1..t4, условие даёт пару `if … goto L1` / `goto L2`.
ВХОД: исходник f.src (ниже)."""
        vlog.block("исходный код f.src", self.src)
        vlog.ir("полученный IR", self.before)
        vlog.check(self, "построчное содержимое IR до оптимизаций", lines(self.before.funcs["f"]), [
            "t1 = 2 * 3", "a = t1", "t2 = a * 1", "b = t2", "t3 = x + a", "t4 = t3 + b", "r = t4",
            "if x > 0 goto L1", "goto L2", "L1:", "return r", "L2:", "return 0"])

    def test_ir_after(self):
        """ЧТО ДЕЛАЕТ: применяет оптимизации const, algebraic, dce к f(x).
ПРОВЕРЯЕТ: 2*3 свернулось в 6, a*1 упростилось, константы подставились (x + 6, t3 + 6), мёртвые t1, a, t2, b
  удалены; остались 3 вычислительные инструкции вместо 7.
ВХОД: тот же f.src, флаги const,algebraic,dce."""
        vlog.ir("IR до", self.before.funcs["f"])
        vlog.ir("IR после", self.after.funcs["f"])
        vlog.check(self, "построчное содержимое IR после оптимизаций", lines(self.after.funcs["f"]), [
            "t3 = x + 6", "t4 = t3 + 6", "r = t4", "if x > 0 goto L1", "goto L2", "L1:", "return r", "L2:", "return 0"])

    def test_metrics(self):
        """ЧТО ДЕЛАЕТ: считает метрики до/после для f(x).
ПРОВЕРЯЕТ: инструкций (copy/binop/unop/call) 7 → 3; временных 4 → 2; цветов после — 2.
ВХОД: результат конвейера с флагами const,algebraic,dce."""
        m = self.m["f"]
        vlog.block("все метрики", json.dumps(m, indent=2))
        vlog.check(self, "инструкции до → после", (m["instrs_before"], m["instrs_after"]), (7, 3))
        vlog.check(self, "темпы до → после", (m["temps_before"], m["temps_after"]), (4, 2))
        vlog.check(self, "цветов после раскраски", m["colors_after"], 2)

    def test_cfg_three_blocks(self):
        """ЧТО ДЕЛАЕТ: строит CFG по оптимизированному IR.
ПРОВЕРЯЕТ: 3 базовых блока (B1 — вычисления и ветвление, B2 — `return r`, B3 — `return 0`);
  из B1 два ребра (L1 — true, L2 — false); из блоков с return рёбер нет.
ВХОД: IR f(x) после оптимизаций."""
        cfg = CFG.build(self.after.funcs["f"].body)
        vlog.block("CFG текстом", cfg.to_text("f"))
        vlog.check(self, "число блоков", len(cfg.blocks), 3)
        vlog.check(self, "преемники B1 (true, false)", cfg.blocks[0].succs, ["L1", "L2"])
        vlog.check(self, "преемники B2 (return)", cfg.blocks[1].succs, [])
        vlog.check(self, "преемники B3 (return)", cfg.blocks[2].succs, [])

    def test_star_graph(self):
        """ЧТО ДЕЛАЕТ: строит граф конфликтов по живости и раскрашивает его жадно.
ПРОВЕРЯЕТ: граф — «звезда» вокруг x: рёбра x–t3, x–t4, x–r (x жив во всём блоке); t3, t4, r между собой
  не конфликтуют (их времена жизни не пересекаются, r = t4 — копия); x получает цвет c1, остальные — один общий c2.
ВХОД: IR f(x) после оптимизаций."""
        col = color_function(self.after.funcs["f"])
        vlog.block("граф конфликтов", col.to_text("f"))
        x = Var("x")
        nbrs = {str(b) for a, b in col.edges() if a == x} | {str(a) for a, b in col.edges() if b == x}
        vlog.check(self, "соседи x", sorted(nbrs), ["r", "t3", "t4"])
        vlog.check(self, "всего рёбер", col.num_edges, 3)
        vlog.check(self, "цвет x (самая высокая степень) — c1", col.colors[x] + 1, 1)
        vlog.check(self, "цвета остальных вершин (одно значение)", sorted({col.colors[n] + 1 for n in col.nodes if n != x}), [2])

    def test_semantics(self):
        """ЧТО ДЕЛАЕТ: выполняет IR до и после оптимизаций интерпретатором на нескольких x.
ПРОВЕРЯЕТ: f(x) = x + 12 при x > 0 и 0 иначе — и до, и после оптимизаций (безопасность оптимизаций).
ВХОД: x = -5, 0, 1, 40."""
        for x in (-5, 0, 1, 40):
            exp = x + 12 if x > 0 else 0
            b, a = Interp(self.before).call("f", [x]), Interp(self.after).call("f", [x])
            vlog.say(f"f({x:>3}):  до={b:>3}  после={a:>3}  ожидалось={exp:>3}")
            self.assertEqual(b, exp)
            self.assertEqual(a, exp)
        vlog.say("✔ все значения совпали с формулой")


class IRFormat(unittest.TestCase):
    """Формат IR (контракт с кодогеном): 8 классов инструкций, JSON, уникальность имён, структура блоков."""

    def test_eight_classes_text(self):
        """ЧТО ДЕЛАЕТ: создаёт по одной инструкции каждого из 8 классов IR и печатает их.
ПРОВЕРЯЕТ: текстовое представление строго по контракту: copy, binop, unop (- и not), cond (с оператором и
  без), goto, label, call (`call f, n, args…`), return (со значением и без).
ВХОД: объекты инструкций, созданные конструкторами mk_*."""
        t1, x = Temp("t1"), Var("x")
        cases = [
            (mk_copy(Var("b"), Var("a")), "b = a"),
            (mk_binop(t1, "+", Var("a"), Var("b")), "t1 = a + b"),
            (mk_unop(Temp("t2"), "-", Var("a")), "t2 = -a"),
            (mk_unop(Temp("t2"), "not", Var("c")), "t2 = not c"),
            (mk_cond(">", [x, Const(0)], "L1"), "if x > 0 goto L1"),
            (mk_cond(None, [x], "L1"), "if x goto L1"),
            (mk_goto("L2"), "goto L2"),
            (mk_label("L1"), "L1:"),
            (mk_call(Temp("t3"), "f", [Const(1), x]), "t3 = call f, 2, 1, x"),
            (mk_return(Var("r")), "return r"),
            (mk_return(), "return"),
        ]
        for ins, exp in cases:
            vlog.check(self, f"класс `{ins.op}`", str(ins), exp)

    def test_json_roundtrip(self):
        """ЧТО ДЕЛАЕТ: сериализует IR всех примеров (до и после всех оптимизаций) в JSON и читает обратно.
ПРОВЕРЯЕТ: после цикла IR → JSON → IR текст и словарь идентичны исходным (формат пригоден для передачи кодогену).
ВХОД: 5 примеров × (IR до, IR после), флаги all."""
        n = 0
        for fname in FILES:
            before, after, _ = build_pipeline(load(fname), OptConfig.parse("all"))
            for tag, prog in (("до", before), ("после", after)):
                again = Program.from_dict(json.loads(json.dumps(prog.to_dict())))
                self.assertEqual(str(again), str(prog))
                self.assertEqual(again.to_dict(), prog.to_dict())
                n += 1
                vlog.say(f"{fname:<13} IR {tag:<6}: {len(prog.funcs)} функц., round-trip ✔")
        vlog.check(self, "число проверенных программ", n, 10)

    def test_json_shape(self):
        """ЧТО ДЕЛАЕТ: переводит две инструкции в JSON.
ПРОВЕРЯЕТ: точная форма контракта — операнды как {"temp"|"var"|"const": …}, у binop поля operator/dst/left/right,
  у cond поле target.
ВХОД: `t1 = x + 5` и `if x > 0 goto L1`."""
        d = mk_binop(Temp("t1"), "+", Var("x"), Const(5)).to_dict()
        vlog.block("JSON binop", json.dumps(d, indent=2))
        vlog.check(self, "словарь binop", d, {"op": "binop", "operator": "+", "dst": {"temp": "t1"},
                                              "left": {"var": "x"}, "right": {"const": 5}})
        c = mk_cond(">", [Var("x"), Const(0)], "L1").to_dict()
        vlog.block("JSON cond", json.dumps(c, indent=2))
        vlog.check(self, "поле target у cond", c["target"], "L1")

    def test_labels_globally_unique_temps_per_function(self):
        """ЧТО ДЕЛАЕТ: генерирует IR для branches.src (7 функций).
ПРОВЕРЯЕТ: метки L1, L2… уникальны во всей программе (требование презентации); темпы нумеруются в каждой функции
  заново, начиная с t1.
ВХОД: examples/branches.src."""
        raw = generate(load("branches.src"))
        seen = []
        for f in raw.funcs.values():
            labs = [i.target for i in f.body if i.op == "label"]
            temps = sorted(int(str(t)[1:]) for t in f.temps())
            vlog.say(f"{f.name:<10} метки={labs}  темпы={['t%d' % t for t in temps]}")
            seen += labs
            self.assertEqual(temps[:1] or [1], [1])
        vlog.check(self, "все метки программы различны (всего %d)" % len(seen), len(seen), len(set(seen)))

    def test_shadowed_and_temp_like_names(self):
        """ЧТО ДЕЛАЕТ: компилирует функцию с затенением переменной (`y` во вложенном блоке) и пользовательской
  переменной `t1`, похожей на имя темпа.
ПРОВЕРЯЕТ: генератор даёт уникальные имена (y, y_1, t1_1), значения не путаются: f(10) = 18 и до, и после оптимизаций.
ВХОД: x=10."""
        src = "function f(x: int) returns int { let y = 1; { let y = 2; x = x + y; } let t1 = 5; return x + y + t1; }"
        vlog.block("исходный код", src)
        before, after, _ = build_pipeline(compile_source(src), OptConfig.parse("all"))
        vlog.ir("IR до", before)
        vlog.check(self, "f(10) до оптимизаций  (10+2 = 12, 12+1+5)", Interp(before).call("f", [10]), 18)
        vlog.check(self, "f(10) после оптимизаций", Interp(after).call("f", [10]), 18)

    def test_blocks_end_with_terminators_and_cond_goto_pair(self):
        """ЧТО ДЕЛАЕТ: строит CFG для всех функций loops.src.
ПРОВЕРЯЕТ: каждый базовый блок заканчивается goto или return; каждая инструкция cond сразу сопровождается goto
  (пара cond+goto — двухстороннее ветвление).
ВХОД: examples/loops.src."""
        raw = generate(load("loops.src"))
        for f in raw.funcs.values():
            cfg = CFG.build(f.body)
            for b in cfg.blocks:
                self.assertTrue(b.instrs[-1].is_terminator)
                for k, ins in enumerate(b.instrs):
                    if ins.op == "cond":
                        self.assertEqual(b.instrs[k + 1].op, "goto")
            vlog.say(f"{f.name:<8}: {len(cfg.blocks)} блоков, концы блоков: {[b.instrs[-1].op for b in cfg.blocks]} ✔")

    def test_while_back_edge(self):
        """ЧТО ДЕЛАЕТ: строит CFG функции sum_to (цикл while).
ПРОВЕРЯЕТ: в графе есть обратное ребро (из блока тела в заголовок цикла) — признак цикла.
ВХОД: sum_to из examples/loops.src."""
        cfg = CFG.build(generate(load("loops.src")).funcs["sum_to"].body)
        vlog.block("CFG", cfg.to_text("sum_to"))
        idx = {b.label: i for i, b in enumerate(cfg.blocks)}
        back = [(b.label, s) for b in cfg.blocks for s in b.succs if idx[s] <= idx[b.label]]
        vlog.say(f"обратные рёбра (блок → цель): {back}")
        vlog.ok(self, "есть хотя бы одно обратное ребро", bool(back))


class Equivalence(unittest.TestCase):
    """Главный инвариант HW4: оптимизации не меняют результат программы."""

    def test_all_flag_combinations(self):
        """ЧТО ДЕЛАЕТ: выполняет 13 функций из 5 примеров на наборах входов интерпретатором IR — до и после
  оптимизаций — для КАЖДОЙ из 64 комбинаций флагов {const, algebraic, copy, dce, cse, cfg}.
ПРОВЕРЯЕТ: результат до == результат после во всех случаях (корректность оптимизаций).
ВХОД: таблица ниже показывает прогон для флагов `all`; остальные 63 комбинации проверяются так же."""
        vlog.say("прогон с флагами all (до → после):")
        shown = 0
        for fname in FILES:
            before, after, _ = build_pipeline(load(fname), OptConfig.parse("all"))
            for f, fn, inputs in CASES:
                if f != fname:
                    continue
                for args in inputs:
                    r1, r2 = Interp(before).call(fn, list(args)), Interp(after).call(fn, list(args))
                    vlog.say(f"  {fn}{args}: {r1!r:>8} → {r2!r:<8} {'✔' if r1 == r2 else '✘'}")
                    shown += 1
        total = 0
        for bits in itertools.product([False, True], repeat=len(OPT_NAMES)):
            conf = OptConfig(**dict(zip(OPT_NAMES, bits)))
            for fname in FILES:
                before, after, _ = build_pipeline(load(fname), conf)
                for f, fn, inputs in CASES:
                    if f != fname:
                        continue
                    for args in inputs:
                        with self.subTest(conf=str(conf), fn=fn, args=args):
                            self.assertEqual(Interp(before).call(fn, list(args)), Interp(after).call(fn, list(args)))
                        total += 1
        vlog.say(f"итого: {total} сравнений (64 комбинации флагов × {shown} входов) — расхождений нет")

    def test_semantics_like_jvm(self):
        """ЧТО ДЕЛАЕТ: проверяет семантику арифметики и несколько известных значений.
ПРОВЕРЯЕТ: деление и остаток — с усечением к нулю (как idiv/irem в JVM: -7/2 = -3, -7%2 = -1);
  sum_to(10) = 440, gcd(48, 18) = 6.
ВХОД: IR из loops.src без оптимизаций."""
        before, _, _ = build_pipeline(load("loops.src"), OptConfig())
        vlog.check(self, "sum_to(10) = 8·(0+1+…+10)", Interp(before).call("sum_to", [10]), 440)
        vlog.check(self, "gcd(48, 18)", Interp(before).call("gcd", [48, 18]), 6)
        vlog.check(self, "-7 / 2 (усечение к нулю)", eval_binop("/", -7, 2), -3)
        vlog.check(self, "-7 % 2", eval_binop("%", -7, 2), -1)


class Optimizations(unittest.TestCase):
    """Отдельные оптимизации: что делают, когда должны срабатывать и когда обязаны НЕ срабатывать."""

    def test_default_is_clean_ir(self):
        """ЧТО ДЕЛАЕТ: запускает конвейер без флагов оптимизаций (как `./compile file` без --opt).
ПРОВЕРЯЕТ: IR «до» и «после» идентичны (чистый IR для сравнения), метрики не меняются.
ВХОД: examples/arith.src, флаги none."""
        before, after, m = build_pipeline(load("arith.src"), OptConfig.parse(None))
        vlog.ir("IR compute до", before.funcs["compute"])
        vlog.ir("IR compute после", after.funcs["compute"])
        vlog.ok(self, "тексты IR до и после совпадают", str(before) == str(after))
        vlog.check(self, "инструкций до == после", m["compute"]["instrs_before"], m["compute"]["instrs_after"])

    def test_const(self):
        """ЧТО ДЕЛАЕТ: проверяет свёртку и распространение констант на трёх входах.
ПРОВЕРЯЕТ: (1) `2 + 3*4` целиком сворачивается в `return 14`; (2) известное a=6 подставляется:
  `x + (a+1)` → `x + 7`; (3) без флага const свёртки нет — остаются 2 операции binop."""
        _, a = one("function f() returns int { return 2 + 3 * 4; }", "const,copy,dce")
        vlog.check(self, "(1) результат", lines(a), ["return 14"])
        _, a = one("function f(x: int) returns int { let a = 6; let b = a + 1; return x + b; }", "const,dce")
        vlog.check(self, "(2) результат", lines(a), ["t2 = x + 7", "return t2"])
        _, a = one("function f() returns int { return 2 + 3 * 4; }", "none")
        vlog.check(self, "(3) число binop без оптимизаций", sum(1 for i in a.body if i.op == "binop"), 2)

    def test_algebraic_only(self):
        """ЧТО ДЕЛАЕТ: проверяет алгебраические упрощения на четырёх входах.
ПРОВЕРЯЕТ: `x*1+0` → `x`; `x-x` → `0` (при const) или `t1 = 0` (без const, только algebraic);
  `x*2` → `x + x` (замена умножения сложением); `x*1` без флага algebraic остаётся умножением."""
        _, a = one("function f(x: int) returns int { return x * 1 + 0; }", "algebraic,copy,dce")
        vlog.check(self, "x*1 + 0", lines(a), ["return x"])
        _, a = one("function f(x: int) returns int { return x - x; }", "const,algebraic,copy,dce")
        vlog.check(self, "x - x (с const)", lines(a), ["return 0"])
        _, a = one("function f(x: int) returns int { return x - x; }", "algebraic,dce")
        vlog.check(self, "x - x (без const)", lines(a), ["t1 = 0", "return t1"])
        _, a = one("function f(x: int) returns int { return x * 2; }", "algebraic")
        vlog.contains(self, "x * 2 заменено сложением", "t1 = x + x", lines(a))
        _, a = one("function f(x: int) returns int { return x * 1; }", "const,dce")
        vlog.contains(self, "без algebraic умножение на 1 остаётся", "t1 = x * 1", lines(a))

    def test_flags_independent(self):
        """ЧТО ДЕЛАЕТ: запускает одну программу с разными флагами.
ПРОВЕРЯЕТ: флаги независимы — без dce неиспользуемое `x * 100` остаётся; с dce удаляется.
ВХОД: `let d = x * 100; return x;`."""
        src = "function f(x: int) returns int { let d = x * 100; return x; }"
        _, off = one(src, "const,algebraic,copy")
        _, on = one(src, "dce")
        vlog.contains(self, "без dce мёртвое умножение осталось", "* 100", " ".join(lines(off)))
        vlog.ok(self, "с dce умножения нет", "* 100" not in " ".join(lines(on)))

    def test_copy_propagation(self):
        """ЧТО ДЕЛАЕТ: проверяет распространение копий (`b = x` → везде вместо b использовать x).
ПРОВЕРЯЕТ: с флагом copy выражение становится `x + y`; без флага остаётся `b + y`.
ВХОД: `let b = x; let c = b + y; return c;`."""
        src = "function f(x: int, y: int) returns int { let b = x; let c = b + y; return c; }"
        _, a = one(src, "copy,dce")
        vlog.contains(self, "с copy", "t1 = x + y", lines(a))
        _, a = one(src, "dce")
        vlog.contains(self, "без copy", "t1 = b + y", lines(a))

    def test_dce_keeps_calls_and_division(self):
        """ЧТО ДЕЛАЕТ: подаёт код с неиспользуемыми `a = g()` и `b = 5 / x` и запускает ВСЕ оптимизации.
ПРОВЕРЯЕТ: DCE НЕ удаляет вызов (побочный эффект) и деление на переменную (может бросить исключение при x=0)."""
        src = "function g() returns int { return 1; } function f(x: int) returns int { let a = g(); let b = 5 / x; return x; }"
        _, a = one(src, "all")
        text = " ".join(lines(a))
        vlog.contains(self, "вызов сохранён", "call g", text)
        vlog.contains(self, "деление сохранено", "5 / x", text)

    def test_constant_branch_and_cfg(self):
        """ЧТО ДЕЛАЕТ: оптимизирует `if (1 < 2) {…} else {…}`.
ПРОВЕРЯЕТ: условие известно при компиляции → cond удалён, мёртвая ветка вырезана, CFG схлопнулся в один блок."""
        src = "function f(n: int) returns int { if (1 < 2) { return n + 1; } else { return n - 1; } }"
        _, a = one(src, "const,cfg,dce")
        vlog.check(self, "число блоков CFG после", len(CFG.build(a.body).blocks), 1)
        vlog.ok(self, "инструкции cond нет", "cond" not in [i.op for i in a.body])

    def test_copy_not_propagated_over_redefinition(self):
        """ЧТО ДЕЛАЕТ: оптимизирует `let x = a; a = a + 1; return x + a;` (копия x = a устаревает после a = a + 1).
ПРОВЕРЯЕТ: распространение копий не подставляет старое значение a: результат до и после совпадает для a = 0, 5, -3."""
        src = "function f(a: int) returns int { let x = a; a = a + 1; return x + a; }"
        b, a = one(src, "all")
        for v in (0, 5, -3):
            r1, r2 = Interp(Program({"f": b})).call("f", [v]), Interp(Program({"f": a})).call("f", [v])
            vlog.say(f"f({v:>2}): до={r1}  после={r2}  ожидалось={2 * v + 1}")
            self.assertEqual(r1, r2)
            self.assertEqual(r1, 2 * v + 1)

    def test_cse(self):
        """ЧТО ДЕЛАЕТ: оптимизирует `(a + b) * (a + b)` без cse и с cse.
ПРОВЕРЯЕТ: без cse сложение вычисляется дважды, с cse — один раз (второе заменено копией)."""
        src = "function f(a: int, b: int) returns int { return (a + b) * (a + b); }"
        count = lambda f: sum(1 for i in f.body if i.op == "binop" and i.operator == "+")
        _, off = one(src, "none")
        _, on = one(src, "cse")
        vlog.check(self, "число `+` без cse / с cse", (count(off), count(on)), (2, 1))

    def test_cse_invalidated(self):
        """ЧТО ДЕЛАЕТ: оптимизирует `x = a + b; a = a + 1; y = a + b` с cse (операнд изменился между вычислениями).
ПРОВЕРЯЕТ: cse НЕ считает второе `a + b` повтором первого; результаты до/после равны для (1,2) и (-4,9)."""
        src = "function f(a: int, b: int) returns int { let x = a + b; a = a + 1; let y = a + b; return x * y; }"
        b, a = one(src, "cse")
        for args in [(1, 2), (-4, 9)]:
            r1, r2 = Interp(Program({"f": b})).call("f", list(args)), Interp(Program({"f": a})).call("f", list(args))
            vlog.say(f"f{args}: до={r1}  после={r2}")
            self.assertEqual(r1, r2)

    def test_metrics_decrease(self):
        """ЧТО ДЕЛАЕТ: прогоняет compute (arith.src) со всеми оптимизациями.
ПРОВЕРЯЕТ: инструкций и темпов стало строго меньше (оптимизации дают эффект)."""
        _, _, m = build_pipeline(load("arith.src"), OptConfig.parse("all"))
        mm = m["compute"]
        vlog.say(f"инструкций {mm['instrs_before']} → {mm['instrs_after']};  темпов {mm['temps_before']} → {mm['temps_after']}")
        vlog.ok(self, "инструкций стало меньше", mm["instrs_after"] < mm["instrs_before"])
        vlog.ok(self, "темпов стало меньше", mm["temps_after"] < mm["temps_before"])

    def test_parse_errors(self):
        """ЧТО ДЕЛАЕТ: разбирает строку флагов --opt.
ПРОВЕРЯЕТ: неизвестное имя (`magic`) → ValueError; `all` включает все 6 оптимизаций."""
        with self.assertRaises(ValueError) as cm:
            OptConfig.parse("const,magic")
        vlog.say(f"OptConfig.parse('const,magic') → ValueError: {cm.exception}")
        vlog.check(self, "OptConfig.parse('all').enabled()", OptConfig.parse("all").enabled(), list(OPT_NAMES))


class Coloring(unittest.TestCase):
    """Граф конфликтов и жадная раскраска."""

    def test_valid_everywhere(self):
        """ЧТО ДЕЛАЕТ: раскрашивает графы конфликтов всех функций всех примеров, до и после оптимизаций,
  в двух режимах (только темпы / темпы и переменные) и двух порядках (по степени / по появлению).
ПРОВЕРЯЕТ: у любых двух соседних вершин разные цвета."""
        n = 0
        for fname in FILES:
            before, after, _ = build_pipeline(load(fname), OptConfig.parse("all"))
            for prog in (before, after):
                for f in prog.funcs.values():
                    for iv in (False, True):
                        for order in ("degree", "appearance"):
                            self.assertTrue(color_function(f, iv, order).is_valid())
                            n += 1
        vlog.say(f"проверено раскрасок: {n}, нарушений нет ✔")

    def test_simultaneously_live_differ(self):
        """ЧТО ДЕЛАЕТ: строит граф для `(a+b)*(c+d)`: t1 = a+b и t2 = c+d живы одновременно (оба нужны для умножения).
ПРОВЕРЯЕТ: между t1 и t2 есть конфликт, поэтому у них разные цвета."""
        raw = generate(compile_source("function f(a: int, b: int, c: int, d: int) returns int { return (a + b) * (c + d); }"))
        vlog.ir("IR", raw.funcs["f"])
        col = color_function(raw.funcs["f"], include_vars=False)
        vlog.block("граф", col.to_text("f"))
        vlog.ok(self, "цвет t1 ≠ цвет t2", col.colors[Temp("t1")] != col.colors[Temp("t2")],
                f"t1=c{col.colors[Temp('t1')] + 1}, t2=c{col.colors[Temp('t2')] + 1}")

    def test_sequential_temps_share_color(self):
        """ЧТО ДЕЛАЕТ: красит только темпы функции `let x = a + 1; let y = x + 2; return y;` (темпы живут по очереди).
ПРОВЕРЯЕТ: хватает одного цвета — значения, не живущие одновременно, делят один регистр."""
        raw = generate(compile_source("function f(a: int) returns int { let x = a + 1; let y = x + 2; return y; }"))
        f = normalize(raw.funcs["f"])
        vlog.ir("IR", f)
        col = color_function(f, include_vars=False)
        vlog.block("граф", col.to_text("f"))
        vlog.check(self, "число цветов", col.num_colors, 1)


class Diagnostics(unittest.TestCase):
    """Ошибки HW3 останавливают генерацию IR с диагностикой `error: … at L:C`."""

    def check(self, src, msg, line, col):
        vlog.block("исходный код", src)
        with self.assertRaises(CompileError) as cm:
            compile_source(src)
        d = cm.exception.diagnostics[0]
        vlog.say(f"диагностика: {d}")
        vlog.contains(self, "текст сообщения", msg, d.message)
        vlog.check(self, "позиция (строка, столбец)", (d.line, d.col), (line, col))
        self.assertRegex(str(d), r"^error: .+ at \d+:\d+$")

    def test_semantic_errors(self):
        """ЧТО ДЕЛАЕТ: подаёт 6 программ с семантическими ошибками.
ПРОВЕРЯЕТ: для каждой — правильное сообщение и позиция: неопределённая переменная, несовпадение типа
  инициализатора, не-bool условие, неверный тип return, отсутствие return на пути, неопределённая функция."""
        self.check("function f(x: int) returns int {\n    return y;\n}", "undefined variable 'y'", 2, 12)
        self.check("function f() returns int {\n    let a: int = true;\n    return a;\n}", "cannot initialize", 2, 9)
        self.check("function f(x: int) returns int {\n    if (x + 1) { return 1; }\n    return 0;\n}", "must be bool", 2, 11)
        self.check("function f(x: int) returns bool {\n    return x + 1;\n}", "return type mismatch", 2, 5)
        self.check("function f(x: int) returns int {\n    if (x > 0) { return 1; }\n}", "may end without return", 1, 1)
        self.check("function f() returns int { return g(1); }", "undefined function 'g'", 1, 35)

    def test_syntax_error(self):
        """ЧТО ДЕЛАЕТ: подаёт программу без `;` после `let a = 1`.
ПРОВЕРЯЕТ: ошибка «expected ';'» с позицией 3:5 (где найден `return`)."""
        self.check("function f(x: int) returns int {\n    let a = 1\n    return a;\n}", "expected ';'", 3, 5)

    def test_error_nodes_do_not_reach_ir(self):
        """ЧТО ДЕЛАЕТ: берёт корректный AST и вручную помечает узел типом "error" (как будто HW3 нашёл ошибку).
ПРОВЕРЯЕТ: generate() отказывается строить IR и бросает CompileError."""
        ast = compile_source("function f(x: int) returns int { return x; }")
        ast.funcs[0].body.stmts[0].value.type = "error"
        vlog.say("узел `x` в `return x` помечен type='error'")
        with self.assertRaises(CompileError) as cm:
            generate(ast)
        vlog.say(f"CompileError: {cm.exception}")
        vlog.ok(self, "IR не сгенерирован, получена диагностика", True)

    def test_json_ast_with_errors_stops(self):
        """ЧТО ДЕЛАЕТ: запускает CLI на JSON-AST со списком errors от HW3 (`type mismatch` в позиции 3:7).
ПРОВЕРЯЕТ: код возврата 1, stdout пуст (IR не напечатан), в stderr — `error: type mismatch at 3:7`."""
        d = {"kind": "Program", "errors": [{"message": "type mismatch", "pos": [3, 7]}], "funcs": []}
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "bad.json")
            with open(path, "w") as fh:
                json.dump(d, fh)
            vlog.block("входной JSON", json.dumps(d, ensure_ascii=False))
            code, out, err = run_main([path, "--ast-json"])
        vlog.check(self, "код возврата", code, 1)
        vlog.check(self, "stdout", out, "")
        vlog.block("stderr", err)
        vlog.contains(self, "диагностика в stderr", "error: type mismatch at 3:7", err)

    def test_cli_negative_examples(self):
        """ЧТО ДЕЛАЕТ: запускает CLI на всех файлах examples/negative/*.src.
ПРОВЕРЯЕТ: на каждом — код возврата 1, пустой stdout, диагностика вида `error: … at L:C` и строка
  `IR not generated` (генерация остановлена)."""
        neg = os.path.join(EX, "negative")
        files = sorted(os.listdir(neg))
        vlog.check(self, "число негативных примеров ≥ 8", len(files) >= 8, True)
        for fn in files:
            code, out, err = run_main([os.path.join(neg, fn)])
            first = err.strip().split("\n")[0]
            vlog.say(f"{fn:<24} код={code}  stdout={'пуст' if not out else 'НЕ ПУСТ'}  → {first}")
            self.assertEqual(code, 1, fn)
            self.assertEqual(out, "", fn)
            self.assertRegex(err, r"error: .+ at \d+:\d+", fn)
            self.assertIn("IR not generated", err)


class AstJson(unittest.TestCase):
    def test_ast_json_input(self):
        """ЧТО ДЕЛАЕТ: строит аннотированный AST функции `f(x) = x + 0` из JSON (формат для интеграции с HW3).
ПРОВЕРЯЕТ: JSON → AST → IR работает; оптимизации сводят код к `return x`; f(9) = 9."""
        d = {"kind": "Program", "funcs": [{"kind": "FuncDecl", "name": "f", "ret_type": "int",
             "params": [{"kind": "Param", "name": "x", "type": "int"}],
             "body": {"kind": "Block", "stmts": [{"kind": "Return", "value": {
                 "kind": "BinOp", "op": "+", "type": "int",
                 "left": {"kind": "Name", "name": "x", "type": "int"},
                 "right": {"kind": "Num", "value": 0, "type": "int"}}}]}}]}
        vlog.block("входной JSON-AST", json.dumps(d, indent=1, ensure_ascii=False))
        _, after, _ = build_pipeline(A.from_dict(d), OptConfig.parse("algebraic,copy,dce"))
        vlog.ir("IR после", after)
        vlog.check(self, "f(9)", Interp(after).call("f", [9]), 9)
        vlog.check(self, "IR функции", lines(after.funcs["f"]), ["return x"])


class Cli(unittest.TestCase):
    """Интерфейс командной строки."""

    def test_example_run_from_slide(self):
        """ЧТО ДЕЛАЕТ: запускает CLI как на слайде: --dump-ir --dump-ir-opt --opt=const,algebraic,dce --cfg-dot --igraph-dot
  --dump-cfg --dump-igraph --metrics.
ПРОВЕРЯЕТ: код 0; создаются DOT-файлы CFG и графа конфликтов; в выводе метрики `7 → 3`, `4 → 2` и текстовый CFG
  `B1 [entry]  ->  B2 (true), B3 (false)`."""
        with tempfile.TemporaryDirectory() as tmp:
            cfg, ig = os.path.join(tmp, "cfg.dot"), os.path.join(tmp, "igraph.dot")
            argv = [os.path.join(EX, "f.src"), "--dump-ir", "--dump-ir-opt", "--opt=const,algebraic,dce",
                    "--cfg-dot", cfg, "--igraph-dot", ig, "--dump-cfg", "--dump-igraph", "--metrics"]
            vlog.say("аргументы: " + " ".join(os.path.basename(x) if os.sep in x else x for x in argv))
            code, out, _ = run_main(argv)
            vlog.check(self, "код возврата", code, 0)
            vlog.ok(self, "cfg.dot начинается с `digraph`", read(cfg).startswith("digraph"))
            vlog.ok(self, "igraph.dot начинается с `graph`", read(ig).startswith("graph"))
        vlog.block("stdout CLI", out)
        for needle in ("7 → 3", "4 → 2", "B1 [entry]  ->  B2 (true), B3 (false)"):
            vlog.contains(self, "в выводе CLI", needle, out)

    def test_default_without_opt_gives_clean_ir(self):
        """ЧТО ДЕЛАЕТ: запускает CLI без --opt, печатает IR до и IR после.
ПРОВЕРЯЕТ: оба IR одинаковы (по умолчанию оптимизации выключены), заголовок `opt=none`."""
        code, out, _ = run_main([os.path.join(EX, "f.src"), "--dump-ir", "--dump-ir-opt"])
        parts = out.split("=== IR после оптимизаций (opt=none) ===")
        vlog.block("stdout CLI", out)
        vlog.check(self, "IR до == IR после", parts[0].split("\n", 1)[1].strip(), parts[1].strip())

    def test_run_compare_and_out_dir(self):
        """ЧТО ДЕЛАЕТ: запускает CLI с --opt=all --run sum_to --args 10 --out <каталог>.
ПРОВЕРЯЕТ: код 0; интерпретатор выполнил функцию до и после (440 и 440); в каталоге созданы файлы
  IR (txt/json), метрик, DOT и текстовые описания CFG и графа конфликтов."""
        with tempfile.TemporaryDirectory() as tmp:
            code, out, _ = run_main([os.path.join(EX, "loops.src"), "--opt=all", "--run", "sum_to", "--args", "10", "--out", tmp])
            vlog.block("stdout CLI (хвост)", "\n".join(out.strip().split("\n")[-2:]))
            vlog.check(self, "код возврата", code, 0)
            vlog.contains(self, "результат до", "до=440", out)
            vlog.contains(self, "результат после", "после=440", out)
            for name in ("ir_before.txt", "ir_after.json", "metrics.txt", "cfg_gcd_after.dot", "igraph_gcd_after.txt"):
                vlog.ok(self, f"создан файл {name}", os.path.exists(os.path.join(tmp, name)))

    def test_json_dump(self):
        """ЧТО ДЕЛАЕТ: запускает CLI с --dump-ir --format json.
ПРОВЕРЯЕТ: вывод — корректный JSON, содержит функцию `f` (формат для кодогенератора)."""
        code, out, _ = run_main([os.path.join(EX, "f.src"), "--dump-ir", "--format", "json"])
        data = json.loads(out.split("\n", 1)[1])
        vlog.block("начало JSON", "\n".join(json.dumps(data, indent=1).split("\n")[:12]) + "\n…")
        vlog.check(self, "имя первой функции", data["functions"][0]["name"], "f")

    def test_bad_opt_flag(self):
        """ЧТО ДЕЛАЕТ: запускает CLI с несуществующей оптимизацией --opt=bogus.
ПРОВЕРЯЕТ: argparse завершает работу с ошибкой (SystemExit), а не молча игнорирует флаг."""
        with self.assertRaises(SystemExit) as cm:
            run_main([os.path.join(EX, "f.src"), "--opt=bogus"])
        vlog.say(f"SystemExit, код {cm.exception.code}")
        vlog.ok(self, "программа остановилась с ошибкой", cm.exception.code != 0)


if __name__ == "__main__":
    unittest.main()
