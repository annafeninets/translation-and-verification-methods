"""Сборка конвейера и генерация артефактов (JSON/CSV/Python-таблица, отчёты)."""
from __future__ import annotations

import os
from collections import defaultdict
from dataclasses import dataclass

from .automata import ALPHABET_SIZE, DFA, NFA, minimize, nfa_to_dfa
from .export import char_classes, dumps_json, to_csv, to_dict, to_python
from .regex import build_nfa
from .spec import TokenSpec


@dataclass
class Build:
    tokens: list[TokenSpec]
    nfa: NFA
    dfa_raw: DFA   # после subset construction
    dfa_min: DFA   # после Хопкрофта

    @property
    def skip(self) -> frozenset[str]:
        return frozenset(t.name for t in self.tokens if t.skip)


def build(tokens: list[TokenSpec]) -> Build:
    nfa = build_nfa(tokens)
    raw = nfa_to_dfa(nfa)
    return Build(tokens, nfa, raw, minimize(raw))


def _md(s: str) -> str:
    return s.replace("|", "\\|")


def _short(x, n: int = 70) -> str:
    s = repr(x)
    return s if len(s) <= n else s[: n - 3] + "..."


def make_tests_report(checks) -> str:
    ok = sum(c.ok for c in checks)
    lines = [
        "# Результаты тестов HW1",
        "",
        f"Всего: **{len(checks)}**, пройдено: **{ok}**, провалено: **{len(checks) - ok}**.",
        "",
        "Ожидание для токенизации — список `(токен, лексема)` или `Err(pos)` (ошибка в позиции pos); "
        "для full-match — имя токена или `None` (строка не является одним токеном).",
        "",
        "| # | Категория | Тест | Вход | Ожидалось | Получено | Статус |",
        "|---|-----------|------|------|-----------|----------|--------|",
    ]
    for i, c in enumerate(checks, 1):
        lines.append(
            f"| {i} | {c.category} | {_md(c.name)} | `{_md(_short(c.inp, 40))}` | "
            f"`{_md(_short(c.expected))}` | `{_md(_short(c.actual))}` | {'PASS' if c.ok else '**FAIL**'} |"
        )
    return "\n".join(lines) + "\n"


def make_report(b: Build, checks) -> str:
    d = to_dict(b.dfa_min, b.skip)
    trap = b.dfa_min.trap
    raw_trap = b.dfa_raw.trap
    n_raw, n_min = len(b.dfa_raw), len(b.dfa_min)
    to_trap = [c for c in range(ALPHABET_SIZE) if b.dfa_min.trans[0][c] == trap]
    printable = " ".join(chr(c) for c in to_trap if 32 < c < 127)
    n_ctl = sum(1 for c in to_trap if c < 32 or c == 127)
    accepting: dict[str, list[int]] = defaultdict(list)
    for s, lab in enumerate(b.dfa_min.labels):
        if lab is not None:
            accepting[lab].append(s)
    ok = sum(c.ok for c in checks)

    L = [
        "# HW1. Отчёт: лексер Funny (регэксп → НКА → ДКА → минимальный ДКА)",
        "",
        "## 1. Регулярные выражения",
        "",
        "Порядок = приоритет при совпадении одной строки с несколькими токенами "
        "(ключевые слова раньше IDENT). Между разными длинами работает правило максимального совпадения.",
        "",
        "| Приоритет | Токен | Регулярное выражение | Режим |",
        "|-----------|-------|----------------------|-------|",
    ]
    for i, t in enumerate(b.tokens):
        L.append(f"| {i} | {t.name} | `{_md(t.regex)}` | {'skip' if t.skip else 'принимающий'} |")
    L += [
        "",
        "Синтаксис: литералы, `|`, `*`, `+`, `?`, `( )`, классы `[a-z]` / `[^...]`, экранирование `\\x`. "
        "Алфавит — ASCII (0..127); `[^\\r\\n]` означает «любой ASCII-символ, кроме CR и LF».",
        "",
        "## 2. Размеры автоматов",
        "",
        "| Автомат | Состояний | Из них ловушка |",
        "|---------|-----------|----------------|",
        f"| НКА (Томпсон) | {len(b.nfa)} | — |",
        f"| ДКА (subset construction) | {n_raw} | {'1' if raw_trap is not None else '0'} (пустое множество) |",
        f"| Минимизированный ДКА (Хопкрофт) | {n_min} | {'1' if trap is not None else '0'} |",
        "",
        f"Без ловушки: {n_raw - (raw_trap is not None)} → {n_min - (trap is not None)} состояний. "
        f"Минимизация уменьшила число состояний на {n_raw - n_min} "
        f"(начальное разбиение — по имени токена, поэтому состояния разных токенов не склеиваются).",
        "",
        "## 3. Ловушка",
        "",
        f"- Явное непринимающее состояние **{trap}**, все переходы из него ведут в него же; "
        "ДКА полный: каждому из 128 ASCII-символов в каждом состоянии соответствует переход.",
        f"- Из стартового состояния сразу в ловушку ведут {len(to_trap)} из {ALPHABET_SIZE} ASCII-символов "
        f"(с них не начинается ни один токен): печатные `{_md(printable)}` и {n_ctl} управляющих "
        "(кроме TAB/LF/CR). Символ `!` в ловушку сразу не ведёт: это префикс `!=`, ошибка возникает на следующем символе.",
        "- Символы вне ASCII (код ≥ 128) в таблицу не входят: по спецификации они сразу отправляют автомат "
        "в ловушку (в таблице — правило `код ≥ 128 → TRAP`, реализовано в `scan`/`match_full`).",
        "- Незавершённый префикс токена (например, одиночный `!`) тоже заканчивается ошибкой: "
        "лексер откатывается к последнему принимающему состоянию, а если его не было — `LexError`.",
        "",
        "## 4. Таблица переходов",
        "",
        f"- Столбцов после сжатия эквивалентных символов в классы: **{d['num_classes']}** (вместо 128).",
        "- Форматы экспорта (каталог `out/`): `dfa.json`, `dfa_table.csv` + `dfa_classes.csv`, "
        "`lexer_table.py` (готовый модуль со сканером для контрольной точки T0).",
        f"- Стартовое состояние: {b.dfa_min.start}. Принимающие состояния:",
        "",
        "| Токен | Состояния |",
        "|-------|-----------|",
    ]
    for lab in [t.name for t in b.tokens]:
        if lab in accepting:
            sts = accepting[lab]
            txt = ", ".join(map(str, sts)) if len(sts) <= 8 else f"{len(sts)} состояний: " + ", ".join(map(str, sts))
            L.append(f"| {lab} | {txt} |")
    L += [
        "",
        "## 5. Тесты",
        "",
        f"Пройдено {ok} из {len(checks)}. Полный список с входами, ожиданиями и статусами — "
        "`tests_report.md`. Категории: токенизация (пустая строка, WS/CRLF, `0/00/01`, идентификаторы с `_`, "
        "все ключевые слова, все операторы и разделители, комментарии, не-ASCII), полное совпадение, "
        "покрытие всех 128 ASCII-символов, ловушка для не-ASCII, дифференциальный fuzz против `re`, "
        "минимальность (Хопкрофт против Мура), проверка экспортированных таблиц.",
        "",
    ]
    bad = [c for c in checks if not c.ok]
    if bad:
        L.append("Проваленные тесты: " + ", ".join(f"`{_md(c.name)}`" for c in bad))
        L.append("")
    return "\n".join(L)


def write_outputs(b: Build, checks, outdir: str) -> list[str]:
    os.makedirs(outdir, exist_ok=True)
    table_csv, classes_csv = to_csv(b.dfa_min)
    files = {
        "dfa.json": dumps_json(to_dict(b.dfa_min, b.skip)),
        "dfa_table.csv": table_csv,
        "dfa_classes.csv": classes_csv,
        "lexer_table.py": to_python(b.dfa_min, b.skip),
        "REPORT.md": make_report(b, checks),
        "tests_report.md": make_tests_report(checks),
    }
    for name, text in files.items():
        with open(os.path.join(outdir, name), "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
    return list(files)
