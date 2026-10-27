# HW2_Parser — LL(1)-парсер Funny

Ветка: **LL(1), рекурсивный спуск** (P03). Python 3.9+, без внешних
зависимостей. Грамматика, AST-узлы, набор тестов и формат ошибок взяты
дословно из материалов курса (слайды P03/P04 "HW2. Синтаксический анализ
Funny"); все расхождения с ними перечислены в `grammar.txt`.

## Структура (по слайду 16 "Формат сдачи")

```
HW2_Parser/
├── README.md          — этот файл
├── grammar.txt         — финальная грамматика, приоритеты, FOLLOW для паники, отклонения
├── REPORT.md            — метрики, найденные баги, выводы
├── lexer.py             — токенизация (ДКА — конвейер HW1) + интерфейс Lexer.next_token()/peek()
├── parser.py            — LL(1) рекурсивный спуск + режим паники
├── ast.py                — узлы AST (слайд 9) + сериализация в JSON/S-выражение
├── main.py                — CLI: parse / test
├── checks.py               — тесты (13 примеров слайда 15 + регрессионные)
├── _automata.py, _regex.py — конвейер regex→НКА→ДКА→min-ДКА из HW1 (без изменений)
└── tests/
    ├── pos_01.funny … pos_07.funny   — 7 позитивных примеров слайда 15
    ├── neg_01.funny … neg_06.funny   — 6 негативных примеров слайда 15
    └── expected/
        ├── pos_0X.json   — эталонный AST (snapshot)
        └── neg_0X.txt     — эталонная диагностика (snapshot)
```

## Запуск

```bash
cd HW2_Parser
python main.py test              # сводка по категориям, 38/38
python main.py test -v           # ВСЕ тесты построчно — видны все 13 примеров слайда 15
python main.py parse tests/pos_04.funny --ast json
python main.py parse tests/neg_03.funny --ast none   # только диагностика, в stderr
```

Код возврата `parse`: `0` без ошибок, `1` — если есть хотя бы одна
диагностика (AST при этом всё равно печатается — он восстановлен
насколько возможно режимом паники).

## Почему LL(1) (а не LR/SLR)

Грамматика Funny (`grammar.txt`) уже дана в курсе в форме без левой
рекурсии и без общих префиксов (устранение сделано авторами материала в
самой формулировке правил `or_expr/and_expr/.../primary`), поэтому
рекурсивный спуск строится напрямую по продукциям без построения таблиц.
Это даёт прямой контроль над режимом паники и над позициями токенов в
сообщениях об ошибках — оба требования жёстко заданы заданием HW2, а
LR-генератор (bison/yacc) добавил бы внешнюю зависимость.

## Тесты — все 13 примеров слайда 15 видны поимённо

`python main.py test -v` печатает для каждого теста: имя (как в слайде),
вход, что ожидалось, что получено. Разбивка по категориям:

| Категория | Тестов | Что это |
|---|---|---|
| `slide15/positive` | 7 | ровно позитивные примеры слайда 15 — 0 ошибок, AST сверяется с эталонным снапшотом в `tests/expected/*.json` |
| `slide15/negative` | 6 | ровно негативные примеры слайда 15 — ≥1 диагностика с позицией, сверяется с `tests/expected/*.txt` |
| `expr-shape` | 10 | приоритет/ассоциативность `or/and/not/==/+/-/*//`, унарный минус, `true/false`, скобки |
| `ast-nodes` | 1 | `a[i] = e` даёт `Assign(target=ArrayIndex(...), value=...)` |
| `recovery` | 3 | ошибка в одной функции не мешает корректному разбору следующей |
| `no-infinite-loop` | 11 | парсер завершается на "мусорном" вводе за конечное число шагов (счётчик продвижений токена) |

**Итого: 38/38.**

Тринадцать обязательных примеров со слайда дословно:

Позитивные: `function f() returns r { }`; `function f(x) returns r { r
= x; }`; `function f(x, y) returns r { r = x + y; }`; `function f(x)
returns r { if (x > 0) { r = x; } else { r = 0; } }`; `function f()
returns r { while (true) { r = 1; } }`; `function f(a) returns r { r =
a[0]; a[1] = r; }`; `function f(x) returns r requires x > 0 { r = x; }`.

Негативные (с диагностикой из `tests/expected/*.txt`):
- `function f( returns r { }` (незакрытая `(`) → `error: expected ')' but got 'returns' at 1:13`
- `function f() returns { }` (нет имени возврата) → `error: expected identifier but got '{' at 1:22`
- `function f() returns r { r = ; }` (нет выражения) → `error: unexpected ';' at 1:30`
- `function f() returns r { if x > 0 { } }` (нет `(`) → 2 диагностики (каскад после первой ошибки — см. REPORT.md)
- `` (пустой ввод) → `error: unexpected end of input (empty program: expected at least one function) at 1:1`
- `function f() returns r { } extra` (лишние токены) → `error: expected 'function' but got 'extra' at 1:28`

## Интеграция с лексером (P02/HW1)

`lexer.py` переиспользует конвейер HW1 (`_automata.py`/`_regex.py` —
regex → НКА (Томпсон) → ДКА (subset construction) → min-ДКА (Хопкрофт),
код не менялся) и оборачивает его в интерфейс, заданный слайдом
"Интеграция с лексером":

```
class Lexer:
    def next_token(self) -> Token   # {kind, lexeme, line, col}
    def peek(self) -> Token         # смотрит без продвижения
```

Спецификация токенов (`lexer.py:TOKENS`) под новую грамматику: ключевые
слова `function/returns/requires/ensures/if/else/while/assert/assume/
true/false/or/and/not`, `IDENT`, `INT`, скобки/индексация/арифметика/
сравнения, плюс `WS`/`COMMENT` как skip-токены (комментарии — расширение
сверх грамматики курса, см. `grammar.txt`, п. 5).

## AST

Узлы — ровно по слайду 9 (`ast.py`): `Program, Function, Block, Assign,
If, While, Assert, Assume, ArrayIndex, BinaryOp, UnaryOp, Call, Ident,
Int, Bool`. Вывод — JSON (для snapshot-тестов) или S-выражение, как
предписано тем же слайдом:

```bash
python main.py parse tests/pos_04.funny --ast json
python main.py parse tests/pos_04.funny --ast sexp
```

`Call` определён в AST, но парсер его не порождает — в текущей грамматике
курса нет продукции вызова функции (см. `grammar.txt`, "Отклонения", п. 2).
