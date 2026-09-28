"""Спецификация токенов Funny: встроенный список и загрузка из файла."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class TokenSpec:
    name: str
    regex: str
    skip: bool = False  # WS/COMMENT: распознаются, но не выдаются


class SpecError(ValueError):
    pass


KEYWORDS = ["function", "returns", "while", "if", "else", "assert", "assume", "invariant", "length"]

# Порядок = приоритет: если строка подходит нескольким токенам, выигрывает тот, что раньше
# (ключевые слова стоят раньше IDENT). Между разными длинами работает «максимальное совпадение».
DEFAULT_TOKENS: list[TokenSpec] = [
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


def load_spec(path: str) -> list[TokenSpec]:
    """Формат: `ИМЯ РЕГЭКСП` в строке; `%skip ИМЯ...`; строки с `#` — комментарии."""
    tokens: list[TokenSpec] = []
    skip: set[str] = set()
    with open(path, encoding="utf-8") as f:
        for n, line in enumerate(f, 1):
            line = line.rstrip("\r\n")
            if not line.strip() or line.lstrip().startswith("#"):
                continue
            if line.startswith("%skip"):
                skip.update(line.split()[1:])
                continue
            parts = line.split(None, 1)
            if len(parts) != 2:
                raise SpecError(f"{path}:{n}: ожидается 'ИМЯ РЕГЭКСП'")
            tokens.append(TokenSpec(parts[0], parts[1].rstrip()))
    names = [t.name for t in tokens]
    if len(set(names)) != len(names):
        raise SpecError("имена токенов должны быть уникальны")
    unknown = skip - set(names)
    if unknown:
        raise SpecError(f"%skip: неизвестные токены {sorted(unknown)}")
    return [TokenSpec(t.name, t.regex, t.name in skip) for t in tokens]
