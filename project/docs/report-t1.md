# Отчёт T1 — семантика, IR, прототип кодогенерации

## 1. Что реализовано

- **Семантика**: проверки имён и типов (через фронтенд HW4 / ast_nodes), запрет записи в параметры (частично — через правила IR).
- **IR (TAC) + CFG**: полный формат из HW4 (copy, binop, unop, cond, goto, label, call, return).
- **Оптимизации**: const-prop / algebraic / copy / DCE / CSE / cfg-simplify (флаг `--opt`).
- **Маппинг типов**: int → JVM int; заготовка под ImmutableIntArray.
- **Прототип кодогенерации**: выражения, присваивания, if/while → валидный Jasmin (`.j`), который собирается в `.class`.
- **Тесты**: интерпретатор IR (до/после), метрики, запуск примеров.

## 2. Архитектура

```
source → frontend (tokenize+parse+types) → AST
       → irgen → IR (Program / Function / Instr)
       → opt (const_prop, dce, cse, …) → IR'
       → codegen (JasminEmitter) → .j → (jasmin) → .class
```

IR-контракт сохранён из HW4: каждая инструкция прямо отображается в 1–2 стековых операции JVM.

## 3. Как собрать и запустить

```bash
cd funny-compiler
python -m funny.main examples/loops.src --opt all --jasmin out/Main.j --class-name Main
# далее: jasmin out/Main.j && java -cp out Main  (или через CLI будущего финала)
python -m funny.main examples/loops.src --opt all --run sum_to --args 10
```

## 4. Ограничения

- Массивы и ImmutableIntArray пока не генерируются (заготовка в codegen).
- Многозначный возврат — только один int (расширение в финале).
- Нет полного CLI «.funny → .class → run» (будет в финале).
- Диалект фронтенда — `function … returns` (как в .src); .fn с `func` требует адаптации парсера.

## 5. Бонусы

На T1 не реализованы. Планируются: runtime-assert, модель стека из HW5.
