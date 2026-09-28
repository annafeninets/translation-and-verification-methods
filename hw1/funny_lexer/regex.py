"""Разбор регулярных выражений и построение НКА (Томпсон).

Синтаксис: литералы, `|`, `*`, `+`, `?`, группы `( )`, классы `[a-z_]`, `[^\\r\\n]`,
экранирование `\\x` (`\\n \\r \\t` — управляющие символы, остальное — сам символ).
Алфавит — ASCII (0..127); отрицание класса берётся относительно ASCII.
"""
from __future__ import annotations

from .automata import ALPHABET_SIZE, NFA

_ESC = {"n": "\n", "r": "\r", "t": "\t"}


class RegexError(ValueError):
    pass


class _Parser:
    def __init__(self, nfa: NFA, pattern: str) -> None:
        self.nfa = nfa
        self.pat = pattern
        self.i = 0

    def error(self, msg: str) -> RegexError:
        return RegexError(f"{msg} (позиция {self.i} в {self.pat!r})")

    def peek(self):
        return self.pat[self.i] if self.i < len(self.pat) else None

    def parse(self):
        frag = self.alt()
        if self.peek() is not None:
            raise self.error(f"неожиданный символ {self.peek()!r}")
        return frag

    def alt(self):
        f = self.concat()
        while self.peek() == "|":
            self.i += 1
            f = self.nfa.alt(f, self.concat())
        return f

    def concat(self):
        f = None
        while self.peek() not in (None, "|", ")"):
            g = self.repeat()
            f = g if f is None else self.nfa.concat(f, g)
        return f if f is not None else self.nfa.empty()

    def repeat(self):
        f = self.atom()
        while self.peek() in ("*", "+", "?"):
            op = self.pat[self.i]
            self.i += 1
            f = {"*": self.nfa.star, "+": self.nfa.plus, "?": self.nfa.opt}[op](f)
        return f

    def atom(self):
        c = self.peek()
        if c == "(":
            self.i += 1
            f = self.alt()
            if self.peek() != ")":
                raise self.error("ожидалась ')'")
            self.i += 1
            return f
        if c == "[":
            return self.nfa.charset(self.char_class())
        if c == "\\":
            return self.nfa.charset({self.escape()})
        if c in ("*", "+", "?"):
            raise self.error("нечего повторять")
        self.i += 1
        return self.nfa.charset({self.ascii(c)})

    def ascii(self, ch: str) -> int:
        if ord(ch) >= ALPHABET_SIZE:
            raise self.error(f"символ {ch!r} вне ASCII")
        return ord(ch)

    def escape(self) -> int:
        self.i += 1  # '\'
        if self.peek() is None:
            raise self.error("висящий '\\'")
        ch = self.pat[self.i]
        self.i += 1
        return self.ascii(_ESC.get(ch, ch))

    def class_char(self) -> int:
        if self.peek() == "\\":
            return self.escape()
        ch = self.pat[self.i]
        self.i += 1
        return self.ascii(ch)

    def char_class(self) -> set[int]:
        self.i += 1  # '['
        negate = self.peek() == "^"
        if negate:
            self.i += 1
        codes: set[int] = set()
        while self.peek() != "]":
            if self.peek() is None:
                raise self.error("не закрыт класс '['")
            lo = self.class_char()
            if self.peek() == "-" and self.i + 1 < len(self.pat) and self.pat[self.i + 1] != "]":
                self.i += 1
                hi = self.class_char()
                if hi < lo:
                    raise self.error("диапазон задан в обратном порядке")
                codes.update(range(lo, hi + 1))
            else:
                codes.add(lo)
        self.i += 1  # ']'
        if negate:
            codes = set(range(ALPHABET_SIZE)) - codes
        if not codes:
            raise self.error("пустой класс символов")
        return codes


def compile_regex(nfa: NFA, pattern: str) -> tuple[int, int]:
    """Добавляет в nfa фрагмент Томпсона для pattern, возвращает (вход, выход)."""
    return _Parser(nfa, pattern).parse()


def build_nfa(tokens) -> NFA:
    """Единый НКА: новый старт с ε-переходами в фрагменты всех токенов."""
    nfa = NFA()
    nfa.start = nfa.new_state()
    for priority, tok in enumerate(tokens):
        s, e = compile_regex(nfa, tok.regex)
        nfa.eps[nfa.start].append(s)
        nfa.accept[e] = (priority, tok.name)
    return nfa
