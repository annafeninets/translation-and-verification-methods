"""Лексер Funny: ДКА, построенный из спецификации токенов (конвейер HW1 —
regex -> НКА (Томпсон) -> ДКА (subset construction) -> min-ДКА (Хопкрофт),
код в _automata.py/_regex.py — не изменялся с HW1).

Интерфейс — ровно тот, что задан слайдом P03/P04 "Интеграция с лексером":

    class Lexer:
        def next_token(self) -> Token   # {kind, lexeme, line, col}
        def peek(self) -> Token         # смотрит без продвижения

Грамматика Funny (grammar.txt) требует ключевые слова function/returns/
requires/ensures/if/else/while/assert/assume/true/false/or/and/not,
идентификаторы, целые числа, скобки/индексацию/арифметику/сравнения и
логические связки. Комментарии `//...` поддержаны как расширение лексера
(в грамматике слайдов не описаны, но не мешают разбору — см. REPORT.md).
"""
from __future__ import annotations

from dataclasses import dataclass

from _automata import ALPHABET_SIZE, DFA, minimize, nfa_to_dfa
from _regex import build_nfa


@dataclass(frozen=True)
class TokenSpec:
    name: str
    regex: str
    skip: bool = False


KEYWORDS = ["function", "returns", "requires", "ensures", "if", "else", "while",
            "assert", "assume", "true", "false", "or", "and", "not"]

TOKENS: list[TokenSpec] = [
    *[TokenSpec(k.upper(), k) for k in KEYWORDS],
    TokenSpec("IDENT", r"[a-zA-Z_][a-zA-Z0-9_]*"),
    TokenSpec("INT", r"0|[1-9][0-9]*"),
    TokenSpec("WS", r"[ \t\r\n]+", skip=True),
    TokenSpec("COMMENT", r"//[^\r\n]*", skip=True),
    TokenSpec("LPAREN", r"\("),
    TokenSpec("RPAREN", r"\)"),
    TokenSpec("LBRACKET", r"\["),
    TokenSpec("RBRACKET", r"\]"),
    TokenSpec("LBRACE", r"\{"),
    TokenSpec("RBRACE", r"\}"),
    TokenSpec("COMMA", r","),
    TokenSpec("SEMI", r";"),
    TokenSpec("PLUS", r"\+"),
    TokenSpec("MINUS", r"-"),
    TokenSpec("STAR", r"\*"),
    TokenSpec("SLASH", r"/"),
    TokenSpec("EQ", r"=="),
    TokenSpec("NE", r"!="),
    TokenSpec("LE", r"<="),
    TokenSpec("GE", r">="),
    TokenSpec("LT", r"<"),
    TokenSpec("GT", r">"),
    TokenSpec("ASSIGN", r"="),
]

SKIP = frozenset(t.name for t in TOKENS if t.skip)


def build_dfa() -> DFA:
    return minimize(nfa_to_dfa(build_nfa(TOKENS)))


_DFA = build_dfa()  # строится один раз при импорте модуля


@dataclass(frozen=True)
class Token:
    kind: str
    lexeme: str
    line: int
    col: int

    def __repr__(self) -> str:
        return f"{self.kind}({self.lexeme!r}@{self.line}:{self.col})"


class LexError(Exception):
    def __init__(self, line: int, col: int, char: str) -> None:
        super().__init__(f"недопустимый символ {char!r} в позиции {line}:{col}")
        self.line, self.col, self.char = line, col, char


def _line_col(text: str, pos: int) -> tuple[int, int]:
    line = text.count("\n", 0, pos) + 1
    col = pos - text.rfind("\n", 0, pos)
    return line, col


def _scan_one(dfa: DFA, text: str, pos: int):
    trap = dfa.trap
    s, last, j = dfa.start, None, pos
    while j < len(text):
        c = ord(text[j])
        if c >= ALPHABET_SIZE:
            break
        s = dfa.trans[s][c]
        if s == trap:
            break
        j += 1
        if dfa.labels[s] is not None:
            last = (dfa.labels[s], j)
    return last


def tokenize(text: str, dfa: DFA = _DFA, skip=SKIP) -> list[Token]:
    """Полная токенизация text (без EOF-токена). Бросает LexError на первом
    непокрытом символе — восстановление после лексической ошибки не входит
    в объём HW2 (см. REPORT.md, раздел "Отклонения")."""
    out: list[Token] = []
    i = 0
    while i < len(text):
        m = _scan_one(dfa, text, i)
        if m is None:
            line, col = _line_col(text, i)
            raise LexError(line, col, text[i])
        name, j = m
        if name not in skip:
            line, col = _line_col(text, i)
            out.append(Token(name, text[i:j], line, col))
        i = j
    return out


class Lexer:
    """Интерфейс next_token()/peek(), как задано в материалах курса (P03/P04,
    слайд "Интеграция с лексером"). Токенизирует весь вход один раз в
    конструкторе (текст программ в HW2 мал) и отдаёт токены по очереди;
    после последнего токена next_token()/peek() бесконечно возвращают
    синтетический EOF с позицией конца текста."""

    def __init__(self, text: str) -> None:
        self._tokens = tokenize(text)
        self._i = 0
        self._eof = self._make_eof(text)

    @staticmethod
    def _make_eof(text: str) -> Token:
        if not text:
            return Token("EOF", "", 1, 1)
        line = text.count("\n") + 1
        col = len(text) - text.rfind("\n")
        return Token("EOF", "", line, col)

    def peek(self) -> Token:
        return self._tokens[self._i] if self._i < len(self._tokens) else self._eof

    def next_token(self) -> Token:
        t = self.peek()
        if self._i < len(self._tokens):
            self._i += 1
        return t
