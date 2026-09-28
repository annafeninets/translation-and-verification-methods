"""Тесты HW1: данные, проверки, дифференциальный fuzz с re-оракулом, проверка экспорта.

Ожидаемые токены заданы для встроенного набора токенов (spec.DEFAULT_TOKENS).
"""
from __future__ import annotations

import json
import random
import re
import string
from typing import Any, NamedTuple

from .automata import ALPHABET_SIZE, DFA, minimize, nfa_to_dfa
from .build import Build
from .export import dfa_from_dict, to_dict, to_python
from .lexer import LexError, match_full, tokenize
from .regex import build_nfa
from .spec import KEYWORDS, TokenSpec


class Err(NamedTuple):
    """Ожидаемая лексическая ошибка в позиции pos."""
    pos: int


class Check(NamedTuple):
    category: str
    name: str
    inp: Any
    expected: Any
    actual: Any
    ok: bool


def toks(s: str) -> list[tuple[str, str]]:
    """'IDENT:a PLUS:+' -> [('IDENT','a'), ('PLUS','+')]"""
    return [tuple(p.split(":", 1)) for p in s.split()]


PROG1 = "function max(a, b) returns m\n{ if (a >= b) m = a; else m = b; }"
PROG1_TOKS = toks(
    "FUNCTION:function IDENT:max LPAREN:( IDENT:a COMMA:, IDENT:b RPAREN:) RETURNS:returns IDENT:m "
    "LBRACE:{ IF:if LPAREN:( IDENT:a GE:>= IDENT:b RPAREN:) IDENT:m ASSIGN:= IDENT:a SEMI:; "
    "ELSE:else IDENT:m ASSIGN:= IDENT:b SEMI:; RBRACE:}"
)
PROG2 = (
    "function sum(a[], n) returns s\n{\n  // accumulate\n  assume n >= 0;\n  s = 0;\n  i = 0;\n"
    "  while (i < n)\n    invariant i <= n;\n  {\n    s = s + a[i];\n    i = i + 1;\n  }\n"
    "  assert s == s;\n}\n"
)
PROG2_TOKS = toks(
    "FUNCTION:function IDENT:sum LPAREN:( IDENT:a LBRACKET:[ RBRACKET:] COMMA:, IDENT:n RPAREN:) "
    "RETURNS:returns IDENT:s LBRACE:{ ASSUME:assume IDENT:n GE:>= INT:0 SEMI:; IDENT:s ASSIGN:= INT:0 SEMI:; "
    "IDENT:i ASSIGN:= INT:0 SEMI:; WHILE:while LPAREN:( IDENT:i LT:< IDENT:n RPAREN:) "
    "INVARIANT:invariant IDENT:i LE:<= IDENT:n SEMI:; LBRACE:{ IDENT:s ASSIGN:= IDENT:s PLUS:+ "
    "IDENT:a LBRACKET:[ IDENT:i RBRACKET:] SEMI:; IDENT:i ASSIGN:= IDENT:i PLUS:+ INT:1 SEMI:; RBRACE:} "
    "ASSERT:assert IDENT:s EQ:== IDENT:s SEMI:; RBRACE:}"
)
PRINTABLE_COMMENT = "//" + "".join(chr(c) for c in range(32, 127))
CTL_COMMENT = "//" + "\x00\t\x0b\x0c\x7f"

# (имя, вход, ожидание, keep_skip): keep_skip=True -> WS/COMMENT тоже выдаются
TOKENIZE: list[tuple[str, str, Any, bool]] = [
    # --- пустая строка, пробельные символы, CRLF ---
    ("empty", "", [], False),
    ("empty/keep", "", [], True),
    ("spaces/skipped", "   ", [], False),
    ("spaces/keep", "   ", [("WS", "   ")], True),
    ("tab/keep", "\t", [("WS", "\t")], True),
    ("lf/keep", "\n", [("WS", "\n")], True),
    ("cr-alone/keep", "\r", [("WS", "\r")], True),
    ("crlf/keep", "\r\n", [("WS", "\r\n")], True),
    ("ws-mix/keep", " \t\r\n\n \t", [("WS", " \t\r\n\n \t")], True),
    ("ws-mix/skipped", " \t\r\n\r\n ", [], False),
    ("ws/separates", "a \t\r\n b", toks("IDENT:a IDENT:b"), False),
    # --- INT ---
    ("int/0", "0", toks("INT:0"), False),
    ("int/00 (два токена)", "00", toks("INT:0 INT:0"), False),
    ("int/01 (два токена)", "01", toks("INT:0 INT:1"), False),
    ("int/007", "007", toks("INT:0 INT:0 INT:7"), False),
    ("int/10", "10", toks("INT:10"), False),
    ("int/1234567890", "1234567890", toks("INT:1234567890"), False),
    ("int/minus-is-op", "-1", toks("MINUS:- INT:1"), False),
    ("int/1a", "1a", toks("INT:1 IDENT:a"), False),
    ("int/1_0", "1_0", toks("INT:1 IDENT:_0"), False),
    ("int/0x1", "0x1", toks("INT:0 IDENT:x1"), False),
    # --- идентификаторы ---
    ("id/_", "_", toks("IDENT:_"), False),
    ("id/__", "__", toks("IDENT:__"), False),
    ("id/_a1", "_a1", toks("IDENT:_a1"), False),
    ("id/a_b_c", "a_b_c", toks("IDENT:a_b_c"), False),
    ("id/x1", "x1", toks("IDENT:x1"), False),
    ("id/CamelCase", "CamelCase", toks("IDENT:CamelCase"), False),
    ("id/регистр", "Function IF", toks("IDENT:Function IDENT:IF"), False),
    ("id/return-не-ключевое", "return", toks("IDENT:return"), False),
    ("id/префиксы-ключевых", "functions function1 _if if_ iff functio",
     toks("IDENT:functions IDENT:function1 IDENT:_if IDENT:if_ IDENT:iff IDENT:functio"), False),
    # --- ключевые слова ---
    ("kw/все", " ".join(KEYWORDS),
     toks("FUNCTION:function RETURNS:returns WHILE:while IF:if ELSE:else ASSERT:assert "
          "ASSUME:assume INVARIANT:invariant LENGTH:length"), False),
    ("kw/if(x)", "if(x)", toks("IF:if LPAREN:( IDENT:x RPAREN:)"), False),
    ("kw/length(a)", "length(a)", toks("LENGTH:length LPAREN:( IDENT:a RPAREN:)"), False),
    ("kw/перед-комментарием", "else// c\nx", toks("ELSE:else IDENT:x"), False),
    # --- разделители и операторы ---
    ("op/разделители", "()[]{},;",
     toks("LPAREN:( RPAREN:) LBRACKET:[ RBRACKET:] LBRACE:{ RBRACE:} COMMA:, SEMI:;"), False),
    ("op/арифметика", "+ - * /", toks("PLUS:+ MINUS:- STAR:* SLASH:/"), False),
    ("op/арифметика-слитно", "+-*/", toks("PLUS:+ MINUS:- STAR:* SLASH:/"), False),
    ("op/сравнения", "== != <= >= < > =", toks("EQ:== NE:!= LE:<= GE:>= LT:< GT:> ASSIGN:="), False),
    ("op/===", "===", toks("EQ:== ASSIGN:="), False),
    ("op/<==", "<==", toks("LE:<= ASSIGN:="), False),
    ("op/=<", "=<", toks("ASSIGN:= LT:<"), False),
    ("op/<>", "<>", toks("LT:< GT:>"), False),
    ("op/!==", "!==", toks("NE:!= ASSIGN:="), False),
    ("op/=!=", "=!=", toks("ASSIGN:= NE:!="), False),
    ("op/одиночный !", "!", Err(0), False),
    ("op/a!b", "a!b", Err(1), False),
    ("op/'! ='", "! =", Err(0), False),
    ("op/a==b", "a==b", toks("IDENT:a EQ:== IDENT:b"), False),
    ("op/a=-1", "a=-1", toks("IDENT:a ASSIGN:= MINUS:- INT:1"), False),
    # --- комментарии ---
    ("cm/простой/skip", "// hi", [], False),
    ("cm/простой/keep", "// hi", [("COMMENT", "// hi")], True),
    ("cm/пустой", "//", [("COMMENT", "//")], True),
    ("cm////", "///", [("COMMENT", "///")], True),
    ("cm/до-конца-строки", "// x\ny", toks("IDENT:y"), False),
    ("cm/CRLF", "// x\r\ny", toks("IDENT:y"), False),
    ("cm/CRLF/keep", "// x\r\ny", [("COMMENT", "// x"), ("WS", "\r\n"), ("IDENT", "y")], True),
    ("cm/после-кода", "a // b\nc", toks("IDENT:a IDENT:c"), False),
    ("cm/EOF-без-перевода-строки", "x // end", toks("IDENT:x"), False),
    ("cm/деление", "a/b", toks("IDENT:a SLASH:/ IDENT:b"), False),
    ("cm/'/ /'", "/ /", toks("SLASH:/ SLASH:/"), False),
    ("cm/блочных-нет", "/* x */", toks("SLASH:/ STAR:* IDENT:x STAR:* SLASH:/"), False),
    ("cm/код-внутри", "// while (x) { }", [], False),
    ("cm/несколько", "// a\n// b\n", [], False),
    ("cm/весь-печатный-ASCII", PRINTABLE_COMMENT, [("COMMENT", PRINTABLE_COMMENT)], True),
    ("cm/управляющие-внутри", CTL_COMMENT, [("COMMENT", CTL_COMMENT)], True),
    # --- выход за алфавит (ловушка) ---
    ("na/é", "é", Err(0), False),
    ("na/после-пробела", "x é", Err(2), False),
    ("na/в-конце-идентификатора", "ident_ñ", Err(6), False),
    ("na/кириллица", "имя", Err(0), False),
    ("na/в-комментарии", "// привет", Err(3), False),
    ("na/эмодзи", "\U0001F600", Err(0), False),
    ("na/nbsp", "\u00a0", Err(0), False),
    ("na/BOM", "\ufeffx", Err(0), False),
    ("na/полноширинная-цифра", "\uff11", Err(0), False),
    # --- ASCII, не входящие ни в один токен ---
    ("ctl/NUL", "\x00", Err(0), False),
    ("ctl/VT", "\x0b", Err(0), False),
    ("ctl/FF", "\x0c", Err(0), False),
    ("ctl/DEL", "\x7f", Err(0), False),
    ("ascii/#", "x = 1 # c", Err(6), False),
    ("ascii/@", "@", Err(0), False),
    ("ascii/кавычки", "\"a\"", Err(0), False),
    # --- программы ---
    ("prog/max", PROG1, PROG1_TOKS, False),
    ("prog/sum (LF)", PROG2, PROG2_TOKS, False),
    ("prog/sum (CRLF)", PROG2.replace("\n", "\r\n"), PROG2_TOKS, False),
]

# (строка, имя токена, если вся строка — один токен, иначе None)
FULL: list[tuple[str, str | None]] = [
    ("", None), ("0", "INT"), ("00", None), ("01", None), ("10", "INT"), ("-1", None),
    ("_", "IDENT"), ("a1", "IDENT"), ("1a", None),
    *[(k, k.upper()) for k in KEYWORDS],
    ("functions", "IDENT"), ("Function", "IDENT"),
    (" ", "WS"), ("\t", "WS"), ("\r\n", "WS"), (" \t\r\n", "WS"),
    ("//", "COMMENT"), ("// x", "COMMENT"), ("// x\n", None), ("//\r", None),
    ("==", "EQ"), ("=", "ASSIGN"), ("===", None), ("!", None), ("!=", "NE"),
    ("<=", "LE"), (">=", "GE"), ("<", "LT"), (">", "GT"), ("()", None),
    ("é", None), ("aé", None), ("//é", None), ("\x00", None),
]

SINGLE_OPS = {"(": "LPAREN", ")": "RPAREN", "[": "LBRACKET", "]": "RBRACKET", "{": "LBRACE",
              "}": "RBRACE", ",": "COMMA", ";": "SEMI", "+": "PLUS", "-": "MINUS", "*": "STAR",
              "/": "SLASH", "<": "LT", ">": "GT", "=": "ASSIGN"}


def expected_single(code: int) -> str | None:
    """Независимое от спецификации ожидание для строки из одного ASCII-символа."""
    ch = chr(code)
    if ch in SINGLE_OPS:
        return SINGLE_OPS[ch]
    if ch in string.digits:
        return "INT"
    if ch in " \t\r\n":
        return "WS"
    if ch in string.ascii_letters + "_":
        return "IDENT"
    return None


def run_tokenize(dfa: DFA, text: str, skip):
    try:
        return [(t.name, t.lexeme) for t in tokenize(dfa, text, skip)]
    except LexError as e:
        return Err(e.pos)


# ---------- оракул на re (независимая реализация семантики спецификации) ----------
def make_oracle(tokens):
    compiled = [(t.name, re.compile(t.regex)) for t in tokens]

    def match(text: str):
        if not text.isascii():
            return None
        for name, rx in compiled:
            if rx.fullmatch(text):
                return name
        return None

    def tokenize_(text: str, skip):
        out, i = [], 0
        while i < len(text):
            for j in range(len(text), i, -1):
                name = match(text[i:j])
                if name is not None:
                    break
            else:
                return Err(i)
            if name not in skip:
                out.append((name, text[i:j]))
            i = j
        return out

    return match, tokenize_


FUZZ_PIECES = ["function", "if", "else", "while", "length", "x", "_", "0", "1", "9", " ", "\t", "\r\n", "\n",
               "//", "/", "=", "==", "!", "!=", "<", ">", "<=", "+", "-", "*", "(", ")", "[", "]", "{", "}",
               ",", ";", "#", "\x00", "é", "a", "Z"]


def dfa_equivalent(d1: DFA, d2: DFA):
    """Точная проверка эквивалентности языков двух полных ДКА (product construction).

    BFS по парам состояний (s1, s2); языки равны, если ни для одной достижимой
    пары "принимает"-флаг не расходится. При расхождении возвращает
    (False, кратчайшая_строка-свидетель), иначе (True, None).
    """
    start = (d1.start, d2.start)
    seen = {start}
    queue = [(start, "")]
    i = 0
    while i < len(queue):
        (s1, s2), path = queue[i]
        i += 1
        if (d1.labels[s1] is not None) != (d2.labels[s2] is not None):
            return False, path
        for c in range(ALPHABET_SIZE):
            nxt = (d1.trans[s1][c], d2.trans[s2][c])
            if nxt not in seen:
                seen.add(nxt)
                queue.append((nxt, path + chr(c)))
    return True, None


def build_single(regex: str) -> DFA:
    """Строит минимизированный ДКА для одного изолированного регулярного выражения."""
    nfa = build_nfa([TokenSpec("X", regex)])
    return minimize(nfa_to_dfa(nfa))


# Пары (RE1, RE2, ожидание_эквивалентности, комментарий) — учебные примеры из методички.
REGEX_LAB = [
    ("(ab)*", "(ab)(ab)*|", True,
     "классический пример: разные RE, один язык (второй вариант дополнен пустой альтернативой для ε)"),
    ("0|[1-9][0-9]*", "0|[1-9][0-9]*|00*", False,
     "00* = '0' + '0*' — это одна или более идущих подряд нулей ('0','00','000',...), "
     "а не то же самое, что просто '0'; альтернатива расширяет язык, а не дублирует его"),
    ("0|[1-9][0-9]*", "0|[1-9][0-9]*|0", True,
     "буквальный дубликат альтернативы '0' — синтаксически лишняя, но язык не меняется"),
]


def moore_state_count(dfa: DFA) -> int:
    """Независимая проверка минимальности: уточнение разбиения по Муру."""
    ids: dict = {}
    part = [ids.setdefault(lab, len(ids)) for lab in dfa.labels]
    while True:
        sigs: dict = {}
        new = [sigs.setdefault((part[s], tuple(part[t] for t in dfa.trans[s])), len(sigs))
               for s in range(len(dfa))]
        if len(sigs) == len(set(part)):
            return len(sigs)
        part = new


def all_checks(b: Build, fuzz_n: int = 1500, seed: int = 12345) -> list[Check]:
    dfa, skip = b.dfa_min, b.skip
    checks: list[Check] = []

    for name, text, exp, keep in TOKENIZE:
        act = run_tokenize(dfa, text, frozenset() if keep else skip)
        checks.append(Check("tokenize", name, text, exp, act, act == exp))

    for text, exp in FULL:
        act = match_full(dfa, text)
        checks.append(Check("full-match", repr(text)[:30], text, exp, act, act == exp))

    for code in range(ALPHABET_SIZE):
        exp, act = expected_single(code), match_full(dfa, chr(code))
        checks.append(Check("ascii-coverage", f"код {code} ({code:#04x})", chr(code), exp, act, exp == act))

    for code in (128, 160, 255, 0x416, 0x20AC, 0x1F600):
        act = match_full(dfa, chr(code))
        checks.append(Check("non-ascii-trap", f"U+{code:04X}", chr(code), None, act, act is None))

    trap = dfa.trap
    checks.append(Check("trap", "ловушка есть, непринимающая, замкнута", "-", "номер состояния", trap,
                        trap is not None))

    # --- дифференциальный fuzz: ДКА до/после минимизации против оракула на re ---
    oracle_match, oracle_tok = make_oracle(b.tokens)
    rng = random.Random(seed)
    bad = []
    for _ in range(fuzz_n):
        s = "".join(rng.choice(FUZZ_PIECES) for _ in range(rng.randint(1, 4)))
        exp_full = oracle_match(s)
        for label, d in (("min", b.dfa_min), ("raw", b.dfa_raw)):
            if match_full(d, s) != exp_full:
                bad.append((label, "full", s))
            for sk in (frozenset(), skip):
                if run_tokenize(d, s, sk) != oracle_tok(s, sk):
                    bad.append((label, "tokenize", s))
    checks.append(Check("fuzz", f"{fuzz_n} случайных строк: ДКА (до и после минимизации) == оракул re",
                        f"seed={seed}", "0 расхождений", f"{len(bad)} расхождений" + (f", напр. {bad[0]}" if bad else ""),
                        not bad))

    # --- лабораторные примеры эквивалентности регулярных выражений ---
    for re1, re2, expected_equiv, note in REGEX_LAB:
        d1, d2 = build_single(re1), build_single(re2)
        actual_equiv, witness = dfa_equivalent(d1, d2)
        name = f"{re1!r} vs {re2!r}"
        checks.append(Check("regex-lab", name, note,
                            f"эквивалентны: {expected_equiv}", f"эквивалентны: {actual_equiv}"
                            + (f", witness={witness!r}" if witness else ""),
                            actual_equiv == expected_equiv))

    # --- минимальность ---
    m_min, m_raw = moore_state_count(b.dfa_min), moore_state_count(b.dfa_raw)
    checks.append(Check("minimality", "Мур(мин. ДКА) == размер мин. ДКА (нет эквивалентных состояний)",
                        "-", len(b.dfa_min), m_min, m_min == len(b.dfa_min)))
    checks.append(Check("minimality", "Мур(исходный ДКА) == размер после Хопкрофта",
                        "-", len(b.dfa_min), m_raw, m_raw == len(b.dfa_min)))

    # --- экспорт ---
    back = dfa_from_dict(json.loads(json.dumps(to_dict(dfa, skip))))
    same = back.trans == dfa.trans and back.labels == dfa.labels and back.start == dfa.start
    checks.append(Check("export", "JSON -> ДКА совпадает с исходным", "dfa.json", True, same, same))

    ns: dict = {}
    exec(to_python(dfa, skip), ns)
    mism = []
    for name, text, exp, keep in TOKENIZE:
        try:
            act: Any = [(n, lx) for n, lx, _ in ns["tokenize"](text, keep)]
        except ns["LexError"] as e:
            act = Err(e.pos)
        if act != exp:
            mism.append(name)
    checks.append(Check("export", "сгенерированный lexer_table.py проходит все tokenize-тесты",
                        "lexer_table.py", "0 несовпадений", f"{len(mism)} несовпадений", not mism))
    return checks
