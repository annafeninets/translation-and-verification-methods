# Отчёт T0 — лексер, парсер, AST, типы локальных

**Контрольная точка T0 (20 баллов)**

## 1. Что реализовано

- **Лексер**: ДКА-сканер (на базе HW1), максимальное совпадение, позиции, skip WS/COMMENT. Ключевые слова, идентификаторы, числа, операторы, разделители.
- **Парсер**: рекурсивный спуск (LL(1)) по грамматике Funny (function / returns / requires / ensures / if / while / assign / expr с приоритетами). Режим восстановления после ошибок (паника по FOLLOW).
- **AST**: узлы для функций, блоков, присваиваний, if/while, выражений (бинарные/унарные, вызовы, индексация — базовая поддержка).
- **Вывод типов локальных**: тип по первому присваиванию; параметры и возвраты — явные (int/bool).
- **Обессахаривание массивов**: `a[i] = v` → функциональное обновление (в плане IR/codegen; синтаксис поддерживается частично).
- **Тесты**: позитивные эталонные AST, негативные синтаксические с позициями ошибок.

**База**: HW1 (лексер/автоматы), HW2 (парсер/грамматика), HW3 (AST + типы).

## 2. Архитектура

```
source
  → lexer (tokenize) → tokens
  → parser (LL(1) recursive descent + panic recovery) → raw AST
  → type inference / checker (локальные по первому assign) → annotated AST
```

Форматы: токены (имя, лексема, pos), AST (dataclass / JSON), диагностики с line:col.

## 3. Как собрать и запустить

```bash
cd funny-compiler
python -m pip install -e .
python -m funny.main examples/loops.src --dump-ir   # косвенно показывает парсинг
# Для явного AST (через --ast-json или расширение CLI):
python -c "
from funny.frontend import compile_source
import json
ast = compile_source(open('examples/loops.src').read())
print(ast)
"
```

Тесты: `python -m unittest discover -s tests -v` (или pytest при наличии).

## 4. Ограничения

- Диалект фронтенда близок к HW4 (`function … returns`, `let`); полный синтаксис памятки (`uses`, `invariant`, `=>` для предикатов) поддерживается частично или через расширения.
- Полное обессахаривание `a[i]=v` и работа с `ImmutableIntArray` — в T1/Финал.
- Некоторые негативные сценарии из HW2/HW3 переносятся как regression.

## 5. Бонусы

На T0 не требуются.
# T0 delivered
