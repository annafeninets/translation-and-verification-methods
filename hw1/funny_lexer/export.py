"""Экспорт ДКА: JSON, CSV, Python-модуль (с готовым сканером для лексера проекта)."""
from __future__ import annotations

import csv
import io
import json

from .automata import ALPHABET_SIZE, DFA


def char_classes(dfa: DFA):
    """Сжатие алфавита: символы с одинаковыми столбцами переходов -> один класс.

    Возвращает (class_of[код], table[состояние][класс], представители классов).
    """
    seen: dict[tuple, int] = {}
    class_of: list[int] = []
    reps: list[int] = []
    for c in range(ALPHABET_SIZE):
        col = tuple(row[c] for row in dfa.trans)
        if col not in seen:
            seen[col] = len(seen)
            reps.append(c)
        class_of.append(seen[col])
    table = [[row[c] for c in reps] for row in dfa.trans]
    return class_of, table, reps


def to_dict(dfa: DFA, skip) -> dict:
    class_of, table, _ = char_classes(dfa)
    return {
        "format": "funny-dfa/1",
        "alphabet": "ASCII 0..127; символ с кодом >= 128 ведёт в ловушку",
        "start": dfa.start,
        "trap": dfa.trap,
        "num_states": len(dfa),
        "num_classes": len(table[0]),
        "class_of": class_of,
        "table": table,
        "accepting": {str(s): lab for s, lab in enumerate(dfa.labels) if lab is not None},
        "skip": sorted(skip),
    }


def dfa_from_dict(d: dict) -> DFA:
    trans = [[row[d["class_of"][c]] for c in range(ALPHABET_SIZE)] for row in d["table"]]
    labels = [d["accepting"].get(str(s)) for s in range(d["num_states"])]
    return DFA(trans, labels, d["start"])


def dumps_json(d: dict) -> str:
    items = []
    for k, v in d.items():
        if k == "table":
            rows = ",\n".join("  " + json.dumps(r) for r in v)
            items.append(' "table": [\n' + rows + "\n ]")
        else:
            items.append(f" {json.dumps(k)}: {json.dumps(v, ensure_ascii=False)}")
    return "{\n" + ",\n".join(items) + "\n}\n"


def to_csv(dfa: DFA) -> tuple[str, str]:
    class_of, table, _ = char_classes(dfa)
    t = io.StringIO()
    w = csv.writer(t, lineterminator="\n")
    w.writerow(["state", "accept"] + [f"class{k}" for k in range(len(table[0]))])
    for s, row in enumerate(table):
        w.writerow([s, dfa.labels[s] or ""] + row)
    c = io.StringIO()
    w = csv.writer(c, lineterminator="\n")
    w.writerow(["code", "char", "class"])
    for code, k in enumerate(class_of):
        w.writerow([code, repr(chr(code))[1:-1], k])
    return t.getvalue(), c.getvalue()


_PY_TEMPLATE = '''\
"""Таблица переходов ДКА лексера Funny (HW1). Сгенерировано funny_lexer — не править вручную.

Алфавит: ASCII. Символ с кодом >= 128 сразу ведёт в ловушку TRAP.
Использование: tokenize("x = 1;") -> [(имя, лексема, позиция), ...]
"""

START = @START@
TRAP = @TRAP@
NUM_CLASSES = @NUM_CLASSES@
# CLASS_OF[код символа] -> номер класса символов (столбец TABLE)
CLASS_OF = @CLASS_OF@
# TABLE[состояние][класс] -> следующее состояние
TABLE = @TABLE@
# ACCEPT[состояние] -> имя токена (только принимающие состояния)
ACCEPT = @ACCEPT@
SKIP = frozenset(@SKIP@)


class LexError(Exception):
    def __init__(self, pos, char):
        super().__init__("недопустимый символ %r в позиции %d" % (char, pos))
        self.pos = pos
        self.char = char


def scan(text, pos=0):
    """Максимальное совпадение, начиная с pos: (имя токена, конец) или None."""
    s, last, j, n = START, None, pos, len(text)
    while j < n:
        c = ord(text[j])
        if c >= 128:
            break
        s = TABLE[s][CLASS_OF[c]]
        if s == TRAP:
            break
        j += 1
        name = ACCEPT.get(s)
        if name is not None:
            last = (name, j)
    return last


def tokenize(text, keep_skip=False):
    out = []
    i, n = 0, len(text)
    while i < n:
        m = scan(text, i)
        if m is None:
            raise LexError(i, text[i])
        name, j = m
        if keep_skip or name not in SKIP:
            out.append((name, text[i:j], i))
        i = j
    return out
'''


def to_python(dfa: DFA, skip) -> str:
    class_of, table, _ = char_classes(dfa)
    rows = "[\n" + "".join(f"    {r},\n" for r in table) + "]"
    accept = {s: lab for s, lab in enumerate(dfa.labels) if lab is not None}
    repl = {
        "@START@": str(dfa.start),
        "@TRAP@": str(dfa.trap),
        "@NUM_CLASSES@": str(len(table[0])),
        "@CLASS_OF@": repr(class_of),
        "@TABLE@": rows,
        "@ACCEPT@": repr(accept),
        "@SKIP@": repr(sorted(skip)),
    }
    text = _PY_TEMPLATE
    for k, v in repl.items():
        text = text.replace(k, v)
    return text
