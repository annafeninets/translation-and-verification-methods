# HW4. Промежуточное представление и базовые оптимизации (Python 3.9+, без зависимостей)

## Структура
```
hw4/ast_nodes.py     аннотированный AST (вход) + from_dict для JSON-AST
hw4/irgen.py         AST -> IR (трёхадресный код, ленивые && и ||, затенение имён)
hw4/ir.py            формат IR, текст/JSON, единая семантика операций
hw4/cfg.py           базовые блоки, CFG, упрощение CFG, DOT
hw4/analysis.py      живость переменных (итеративный анализ)
hw4/opt.py           оптимизации: const_prop, simplify, dce, cse, cfg_simplify
hw4/regalloc.py      граф конфликтов + жадная раскраска, DOT/текст
hw4/interp.py        интерпретатор IR (проверка «до == после», динамический счётчик)
hw4/mini_frontend.py демо-парсер (замена HW2+HW3 для примеров и тестов)
hw4/main.py          CLI
examples/*.fn        входы;  examples_out/*  — готовые выходы (IR, JSON, DOT, метрики)
tests/test_hw4.py    21 тест
REPORT.md            краткий отчёт
```

## Запуск
```
python -m hw4.main examples/loops.fn --cse --out out --run sum_to --args 10
python -m unittest discover -s tests -t .
```
| флаг | действие |
|---|---|
| `--no-opt` | выключить все оптимизации |
| `--no-const-prop` | без распространения констант/копий, свёртки и `br const -> jmp` |
| `--no-simplify` | без алгебраических упрощений |
| `--no-dce` | без удаления мёртвого кода |
| `--no-cfg-simplify` | без слияния блоков/удаления недостижимых |
| `--cse` | включить локальный CSE (по умолчанию выключен — опционально по заданию) |
| `--color-vars` | красить и переменные (по умолчанию — только temp) |
| `--color-order degree\|appearance` | порядок жадной раскраски |
| `--format text\|json` | формат вывода в stdout |
| `--ast-json` | вход — JSON-AST (см. `ast_nodes.from_dict`) |
| `--run F --args ...` | выполнить F до/после и сравнить результаты |

В `--out` пишутся: `ir_before/after.{txt,json}`, `cfg_<f>_{before,after}.dot`,
`interference_<f>_{before,after}.{dot,txt}`, `metrics.{txt,json}`.

## Формат IR
Функция = список инструкций; операнды: `5`, `true` (Const), `x` (Var), `%t3` (Temp).
Типы операндов (`int`/`bool`) лежат в `Function.types` (ключ — `str(операнд)`), это нужно для
выбора `iload/istore` и т.п. при генерации JVM-байткода.

| инструкция | смысл |
|---|---|
| `d = mov a` | копирование |
| `d = add/sub/mul/div/mod a, b` | int, 32 бита с переполнением; `div`/`mod` — усечение к нулю (как `idiv`/`irem`) |
| `d = lt/le/gt/ge/eq/ne a, b` | сравнение -> bool |
| `d = neg a`, `d = not a` | унарные |
| `L:` | метка |
| `jmp L` | безусловный переход |
| `br c, Lt, Lf` | условный переход |
| `[d =] call f(a1, ..., an)` | вызов (без `d` для `void`) |
| `ret [a]` | возврат |

JSON-вид инструкции: `{"op": "add", "dst": "%t1", "args": ["x", "5"]}`,
`{"op": "br", "args": ["%t0"], "labels": ["L1", "L2"]}`, `{"op":"call","dst":"%t2","callee":"f","args":["x"]}`.
Инварианты: после `CFG.build` каждый блок оканчивается `jmp`/`br`/`ret`; `&&`/`||` в IR нет —
они уже раскрыты в переходы; переменные при затенении получают уникальные имена (`y`, `y_1`).

## API для кодогенерации
```python
from hw4.irgen import generate; from hw4.opt import OptConfig, optimize
from hw4.cfg import CFG; from hw4.regalloc import color_function
prog = generate(ast)                       # ir.Program
f = optimize(prog.funcs["main"], OptConfig(cse=True))   # ir.Function (f.body, f.params, f.types)
cfg = CFG.build(f.body)                    # блоки, succs/preds
col = color_function(f, include_vars=True) # col.colors: operand -> номер цвета (≈ номер локальной JVM-переменной)
```

## Подключение вашего AST из HW3
`irgen` работает с классами из `hw4/ast_nodes.py` (поле `type` у выражений, если заполнено,
используется как есть). Для своих классов проще всего написать функцию-конвертер
«ваш AST → ast_nodes» или выгрузить AST в JSON и подать через `--ast-json`.
