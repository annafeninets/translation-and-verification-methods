"""Запуск ДКА: максимальное совпадение (maximal munch) и полное совпадение строки."""
from __future__ import annotations

from typing import NamedTuple

from .automata import ALPHABET_SIZE, DFA


class Token(NamedTuple):
    name: str
    lexeme: str
    pos: int  # смещение в строке (позиции строка/столбец — HW2)


class LexError(Exception):
    def __init__(self, pos: int, char: str) -> None:
        super().__init__(f"недопустимый символ {char!r} в позиции {pos}")
        self.pos = pos
        self.char = char


def scan(dfa: DFA, text: str, pos: int = 0):
    """Самое длинное принимаемое слово, начинающееся в pos: (имя токена, конец) или None."""
    trap = dfa.trap
    s, last, j = dfa.start, None, pos
    while j < len(text):
        c = ord(text[j])
        if c >= ALPHABET_SIZE:  # вне алфавита -> ловушка
            break
        s = dfa.trans[s][c]
        if s == trap:
            break
        j += 1
        if dfa.labels[s] is not None:
            last = (dfa.labels[s], j)
    return last


def tokenize(dfa: DFA, text: str, skip=frozenset()) -> list[Token]:
    """Разбивает text на токены. Имена из skip не выдаются. Ошибка -> LexError."""
    out: list[Token] = []
    i = 0
    while i < len(text):
        m = scan(dfa, text, i)
        if m is None:
            raise LexError(i, text[i])
        name, j = m
        if name not in skip:
            out.append(Token(name, text[i:j], i))
        i = j
    return out


def match_full(dfa: DFA, text: str) -> str | None:
    """Имя токена, если ВСЯ строка — один токен; иначе None (в т.ч. для пустой строки)."""
    s = dfa.start
    for ch in text:
        c = ord(ch)
        if c >= ALPHABET_SIZE:
            return None
        s = dfa.trans[s][c]
    return dfa.labels[s]
