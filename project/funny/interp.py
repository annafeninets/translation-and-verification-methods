"""Интерпретатор IR: проверка эквивалентности до/после оптимизаций, подсчёт динамических инструкций."""
from .ir import Const, Program, eval_binop, eval_unop


class IRError(Exception):
    pass


class Interp:
    def __init__(self, prog: Program, step_limit=5_000_000):
        self.prog, self.steps, self.limit = prog, 0, step_limit

    def call(self, name, args):
        f = self.prog.funcs[name]
        if len(args) != len(f.params):
            raise IRError(f"{name}: expected {len(f.params)} args")
        env = {str(p): a for p, a in zip(f.params, args)}
        labels = {i.target: k for k, i in enumerate(f.body) if i.op == "label"}

        def val(o):
            if isinstance(o, Const):
                return o.value
            if str(o) not in env:
                raise IRError(f"{name}: read of undefined {o}")
            return env[str(o)]
        pc = 0
        while pc < len(f.body):
            ins = f.body[pc]
            pc += 1
            if ins.op == "label":
                continue
            self.steps += 1
            if self.steps > self.limit:
                raise IRError("step limit exceeded")
            o = ins.op
            if o == "copy":
                env[str(ins.dst)] = val(ins.args[0])
            elif o == "binop":
                try:
                    env[str(ins.dst)] = eval_binop(ins.operator, val(ins.args[0]), val(ins.args[1]))
                except ZeroDivisionError:
                    raise IRError(f"division by zero, function {name}")
            elif o == "unop":
                env[str(ins.dst)] = eval_unop(ins.operator, val(ins.args[0]))
            elif o == "cond":
                a = [val(x) for x in ins.args]
                ok = eval_binop(ins.operator, a[0], a[1]) if len(a) == 2 else bool(a[0])
                if ok:
                    pc = labels[ins.target]
            elif o == "goto":
                pc = labels[ins.target]
            elif o == "call":
                r = self.call(ins.callee, [val(a) for a in ins.args])
                if ins.dst is not None:
                    env[str(ins.dst)] = r
            elif o == "return":
                return val(ins.args[0]) if ins.args else None
            else:
                raise IRError(f"unknown op {o}")
        return None
