# HW3. Семантические проверки и типы (язык Funny, Python 3.10+)

## Запуск
```bash
python -m funny.cli prog.fn                  # аннотированный AST (JSON) + ошибки в stderr
python -m funny.cli prog.fn --format tree    # текстовое дерево с типами
python -m funny.cli prog.fn --no-ast         # только ошибки
python -m unittest discover -s tests -t .    # тесты
```
Код возврата 1, если есть ошибки. Из Python: `from funny import analyze; r = analyze(src)`
→ `r.program` (аннотированный AST), `r.diagnostics` (список `Diagnostic(line, col, msg, phase)`).

## Структура
`lexer.py`, `parser.py`, `nodes.py` (AST) - вход (в упрощённом виде, см. ниже); `ty.py` - типы и унификация;
`checker.py` - таблицы символов и типизация; `annotate.py` - сериализация аннотированного AST;
`diagnostics.py`; `cli.py`. Тесты: `tests/cases/*.fn` (pos_* - без ошибок, neg_* - ошибки помечены
комментарием `// error: текст` на той строке, где ожидаются), `tests/test_api.py` (позиции, типы в AST).

## Поддерживаемые конструкции
```
decl   := 'func' ID '(' (ID ':' type)* ')' ['->' type] {'requires' expr | 'ensures' expr} block | 'var' ID [':' type] ['=' expr] ';'
stmt   := var-decl | ID '=' expr ';' | ID '[' expr ']' '=' expr ';' | expr ';' | 'if' '(' expr ')' block ['else' (if|block)]
        | 'while' '(' expr ')' block | 'return' [expr] ';' | block
type   := int | bool | string | void | 'array' '<' type '>' | 'func' '(' types ')' ['->' type]
expr   := || && == != < <= > >= + - * / % унарные - ! вызовы f(x), индексация a[i], литералы, идентификаторы, ( )
```
Встроенные: `print(any)`, `len(string)->int`, `to_string(int)->string`.

## Запуск тестов в PyCharm (Windows)

Откройте как проект папку `HW3_Semantic` (именно ту, где лежат `funny/`, `tests/` и `run_tests.py`).
Для конфигурации Unittests укажите `tests` как Target, а рабочей директорией выберите корень `HW3_Semantic`.
В `test_api.py` и `test_cases.py` также добавлено автоматическое включение корня проекта в `sys.path`:
это предотвращает импорт одноимённого стороннего пакета `funny` из `.venv/site-packages`.

Команда, эквивалентная запуску PyCharm:
```bash
python -m unittest discover -s tests -t tests -v
```

## Подключение к вашему AST из HW2
`checker.py` обращается к узлам только через `isinstance` и поля из `nodes.py`
(`pos`, `name`, `left/right`, `args`, ...). Чтобы использовать свой AST, достаточно либо переименовать поля
в `nodes.py`, либо подправить `isinstance`-ветки в `Checker` (около 15 мест); добавить в узлы выражений
поле `ty`, в `FuncDecl` - `sig`, в `VarDecl/Ident` - `sym`.


## Тесты из презентации (полный видимый список)

Запустить:
```bash
python run_tests.py
```
Скрипт печатает каждый тест отдельно, диагностики с позициями и итог PASS/FAIL. Проверяются 10 исходных позитивных, 12 исходных негативных и три дополнительных теста: цепочка `r=y+1+z`, корректное булево условие `if (x == 1)` и синтаксически неверное `if(x=1)`. Всего 25 тестов (11 позитивных и 14 негативных). Подробная таблица соответствия и ответы на вопросы защиты — `DEFENSE.md`.

Также доступны unit-тесты API:
```bash
python -m unittest discover -s tests -t . -v
```

**Синтаксическое отличие:** сохранён диалект исходного архива (`func`, `->`, `&&`, `||`), а не дословные ключевые слова из примеров слайдов (`function`, `returns`, `and`, `or`). Семантические правила для массивов, индексации и `requires/ensures` добавлены.
