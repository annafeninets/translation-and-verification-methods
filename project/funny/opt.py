"""Локальные оптимизации (в пределах базового блока) и опциональное упрощение CFG.

Флаги (--opt=const,algebraic,dce или all; по умолчанию все выключены):
  const      константная свёртка и распространение констант; cond по константе → goto
  algebraic  a*1, a+0, 0+a, a*0, a-a, a*2 → a+a, a==a, …
  copy       распространение копий (b = a; c = b + x → c = a + x)
  dce        локальный DCE: удаление присваиваний, значение которых не читается (по живости на выходе блока)
  cse        (опц.) общие подвыражения в блоке
  cfg        упрощение CFG: слияние блоков, сквозные переходы, недостижимые блоки
"""
from __future__ import annotations
from dataclasses import dataclass
from .ir import (BINOPS, COMMUTATIVE, Const, Instr, Function, is_reg, eval_binop, eval_unop,
                 mk_copy, mk_goto)
from .cfg import CFG
from .analysis import liveness

OPT_NAMES = ("const", "algebraic", "copy", "dce", "cse", "cfg")


@dataclass
class OptConfig:
    const: bool = False
    algebraic: bool = False
    copy: bool = False
    dce: bool = False
    cse: bool = False
    cfg: bool = False
    max_iter: int = 20

    @staticmethod
    def parse(spec):
        if spec is None or spec.strip() in ("", "none"):
            return OptConfig()
        names = [s.strip() for s in spec.split(",") if s.strip()]
        if names == ["all"]:
            names = list(OPT_NAMES)
        bad = [n for n in names if n not in OPT_NAMES]
        if bad:
            raise ValueError(f"unknown optimization(s): {', '.join(bad)}; available: {', '.join(OPT_NAMES)}, all, none")
        return OptConfig(**{n: True for n in names})

    def enabled(self):
        return [n for n in OPT_NAMES if getattr(self, n)]

    def __str__(self):
        return ",".join(self.enabled()) or "none"


def _const(a, v):
    return isinstance(a, Const) and not isinstance(a.value, bool) and a.value == v


def fold(ins: Instr, conf: OptConfig):
    """Упрощение одной вычислительной инструкции; None — инструкция удаляется."""
    op = ins.op
    if op == "copy":
        if conf.algebraic and ins.args[0] == ins.dst:
            return None
        return ins
    if op == "unop" and conf.const and isinstance(ins.args[0], Const):
        return mk_copy(ins.dst, Const(eval_unop(ins.operator, ins.args[0].value)))
    if op != "binop":
        return ins
    a, b = ins.args
    d, o = ins.dst, ins.operator
    if conf.const and isinstance(a, Const) and isinstance(b, Const):
        try:
            return mk_copy(d, Const(eval_binop(o, a.value, b.value)))
        except ZeroDivisionError:
            return ins                       # исключение должно случиться во время выполнения
    if conf.algebraic:
        if o == "+":
            if _const(b, 0): return mk_copy(d, a)
            if _const(a, 0): return mk_copy(d, b)
        elif o == "-":
            if _const(b, 0): return mk_copy(d, a)
            if a == b and is_reg(a): return mk_copy(d, Const(0))
        elif o == "*":
            if _const(b, 1): return mk_copy(d, a)
            if _const(a, 1): return mk_copy(d, b)
            if _const(a, 0) or _const(b, 0): return mk_copy(d, Const(0))
            if _const(b, 2): return Instr("binop", d, "+", [a, a])
            if _const(a, 2): return Instr("binop", d, "+", [b, b])
        elif o == "/":
            if _const(b, 1): return mk_copy(d, a)
        elif o == "%":
            if _const(b, 1): return mk_copy(d, Const(0))
        if o in ("==", "<=", ">=") and a == b and is_reg(a): return mk_copy(d, Const(True))
        if o in ("!=", "<", ">") and a == b and is_reg(a): return mk_copy(d, Const(False))
    return ins


def cond_value(ins: Instr, conf: OptConfig):
    """True/False, если условие известно при компиляции, иначе None."""
    a = ins.args
    if conf.const and all(isinstance(x, Const) for x in a):
        return eval_binop(ins.operator, a[0].value, a[1].value) if len(a) == 2 else bool(a[0].value)
    if conf.algebraic and len(a) == 2 and a[0] == a[1] and is_reg(a[0]):
        if ins.operator in ("==", "<=", ">="): return True
        if ins.operator in ("!=", "<", ">"): return False
    return None


def local_forward(block, conf: OptConfig) -> bool:
    """Один проход вперёд по блоку: подстановка известных значений, свёртка, упрощения."""
    env = {}                                  # регистр -> Const | регистр (известное значение / копия)

    def kill(d):
        env.pop(d, None)
        for k in [k for k, v in env.items() if v == d]:
            del env[k]
    src, out, i = block.instrs, [], 0
    while i < len(src):
        ins = src[i].copy()
        i += 1
        if env:
            ins.args = [env.get(a, a) if is_reg(a) else a for a in ins.args]
        if ins.op == "cond":
            v = cond_value(ins, conf)
            if v is True:                     # пара cond+goto → безусловный переход на цель cond
                i += 1
                out.append(mk_goto(ins.target))
            elif v is False:                  # cond выбрасывается, остаётся goto на ложную ветку
                pass
            else:
                out.append(ins)
            continue
        new = fold(ins, conf)
        if new is None:
            continue
        if new.dst is not None:
            kill(new.dst)
            if new.op == "copy":
                s = new.args[0]
                if isinstance(s, Const) and conf.const:
                    env[new.dst] = s
                elif is_reg(s) and conf.copy and s != new.dst:
                    env[new.dst] = s
        out.append(new)
    changed = [str(x) for x in out] != [str(x) for x in block.instrs]
    block.instrs = out
    return changed


def _okey(o):
    if isinstance(o, Const):
        return ("c", isinstance(o.value, bool), o.value)
    return (type(o).__name__, str(o))


def local_cse(block) -> bool:
    table = {}                                # ключ выражения -> регистр, хранящий значение
    changed = False
    out = []
    for ins in block.instrs:
        new, key = ins, None
        if ins.op in ("binop", "unop") and ins.dst is not None:
            ks = sorted(map(_okey, ins.args), key=str) if ins.operator in COMMUTATIVE else [_okey(a) for a in ins.args]
            key = (ins.op, ins.operator) + tuple(ks)
            if key in table:
                new = mk_copy(ins.dst, table[key])
                changed = True
        if new.dst is not None:
            dk = _okey(new.dst)
            for k in [k for k, h in table.items() if h == new.dst or dk in k[2:]]:
                del table[k]
            if key is not None and new is ins and new.dst not in ins.args:
                table[key] = new.dst
        out.append(new)
    block.instrs = out
    return changed


def is_pure(ins: Instr) -> bool:
    if ins.op in ("copy", "unop"):
        return True
    if ins.op == "binop":
        if ins.operator in ("/", "%"):        # может бросить исключение — удаляем только при ненулевой константе
            return isinstance(ins.args[1], Const) and ins.args[1].value != 0
        return True
    return False


def dce(cfg: CFG) -> bool:
    _, live_out = liveness(cfg)
    changed = False
    for b in cfg.blocks:
        live = set(live_out[b.label])
        kept = []
        for ins in reversed(b.instrs):
            if ins.dst is not None and ins.dst not in live and is_pure(ins):
                changed = True
                continue
            live -= set(ins.defs())
            live |= set(ins.uses())
            kept.append(ins)
        b.instrs = kept[::-1]
    return changed


def optimize_cfg(cfg: CFG, conf: OptConfig) -> CFG:
    local = conf.const or conf.algebraic or conf.copy
    for _ in range(conf.max_iter):
        changed = False
        if conf.cfg:
            changed |= cfg.simplify()
        for b in cfg.blocks:
            if local:
                changed |= local_forward(b, conf)
            if conf.cse:
                changed |= local_cse(b)
        cfg.recompute()
        if conf.dce:
            changed |= dce(cfg)
        if not changed:
            break
    if conf.cfg:
        cfg.simplify()
    return cfg


def normalize(func: Function) -> Function:
    """Без оптимизаций: только нормализация блоков (база для сравнения «до»)."""
    return func.with_body(CFG.build(func.body).to_instrs())


def optimize(func: Function, conf: OptConfig) -> Function:
    cfg = optimize_cfg(CFG.build(func.body), conf)
    return func.with_body(cfg.to_instrs())
