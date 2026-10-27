# HW5. Темпоральные спецификации и проверка моделей

## Цели

- Сформулировать свойства безопасности и живости в LTL/CTL.
- Проверить их на модели алгоритма Петерсона с помощью **Spin** и **NuSMV**.
- Дополнительно: собственный explicit-state checker на Python (перекрёстная проверка).
- Разобрать контрпримеры и зафиксировать выводы.

## Модель

Алгоритм взаимного исключения Петерсона (2 процесса).  
Источник: классический протокол из P08/P09.  

Ограничения (делают пространство конечным):

- `pc ∈ {0=idle, 1=L1, 2=L2, 3=wait, 4=CS}`
- `flag ∈ {0,1}`, `turn ∈ {0,1}`
- interleaving-семантика + self-loop при ожидании

Три варианта:

| Вариант | Файл | Описание |
|---------|------|----------|
| **peterson** | `peterson.pml` / `peterson.smv` | Корректный алгоритм |
| **naive** | `naive.pml` | Проверка чужого флага **до** поднятия своего → нарушает mutex |
| **flags_only** | `flags_only.pml` | Только флаги, без `turn` → starvation / livelock |

## Свойства (4–6 обязательных)

### Безопасность (G …)

1. **S1** Взаимное исключение  
   `[] !(crit0 && crit1)` / `AG !(crit0 & crit1)`

2. **S2** В критической секции флаг поднят  
   `[] (crit0 → flag0)`

3. **S3** Корректность переменной turn  
   `[] ((crit0 && wait1) → turn0)`

### Живость (F / response)

4. **L1** Отсутствие голодания P0  
   `[] (try0 → <> crit0)`

5. **L2** Отсутствие голодания P1  
   `[] (try1 → <> crit1)`

### CTL (обязательны при работе в NuSMV)

6. `AG !(crit0 & crit1)`  
7. `EF crit0`  
8. `AG EF crit0`  
9. `EF (crit0 & crit1)` (ожидаем false)  
10. `AG (try0 → AF crit0)`  
11. `E [ !crit1 U crit0 ]`

## Файлы

```
hw5_spin_nusmv/
├── README.md              ← этот файл
├── peterson.pml           ← Spin (корректный)
├── naive.pml              ← Spin (мутант)
├── flags_only.pml         ← Spin (мутант)
├── peterson.smv           ← NuSMV (корректный + CTL)
├── hw5_modelcheck.py      ← собственный checker (доп.)
└── report.md              ← полный отчёт Python-версии
```

## Команды запуска (воспроизводимость)

### Spin

```bash
# Сборка и проверка safety
spin -a peterson.pml && gcc -o pan pan.c
./pan -a -N mutex          # S1 → expected: TRUE
./pan -a -N inv_flag0      # S2
./pan -a -N inv_turn       # S3

# Liveness (acceptance cycles)
./pan -a -N no_starve0     # L1
./pan -a -N no_starve1     # L2

# Одной строкой (Spin ≥ 6)
spin -run -a -N mutex peterson.pml

# Мутанты
spin -run -a -N mutex naive.pml          # → FALSE + counterexample
spin -run -a -N no_starve0 flags_only.pml # → FALSE

# Полезные опции (фиксируем)
#   POR включён по умолчанию; отключить: -DNOREDUCE
#   bitstate hashing: -DBITSTATE
#   weak fairness: -f
#   контрпример: ./pan -r  или  spin -t -p -g model.pml
```

### NuSMV

```bash
NuSMV peterson.smv                    # все SPEC
NuSMV -dynamic peterson.smv           # BDD + dynamic reordering
NuSMV -int peterson.smv               # интерактивно
# внутри:
#   go
#   check_ltlspec
#   check_ctlspec
#   show_traces
```

### Python-checker (дополнительно)

```bash
python3 hw5_modelcheck.py --report report.md
python3 hw5_modelcheck.py --variant peterson --verbose
```

## Ожидаемые результаты

| Свойство              | peterson | naive | flags_only |
|-----------------------|----------|-------|------------|
| mutex (S1)            | ✓        | ✗     | ✓          |
| inv_flag / inv_turn   | ✓        | ✓     | ✓          |
| no_starve (L1/L2)     | ✓*       | ✗     | ✗          |
| EF crit0              | ✓        | ✓     | ✓          |
| EF (crit0 ∧ crit1)    | ✗        | ✓     | ✗          |
| AG (try → AF crit)    | ✗**      | ✗     | ✗          |

\* при weak fairness  
\*\* без fairness планировщик может «забывать» один процесс

## A/B-сравнение (Spin ↔ NuSMV)

- Одинаковые LTL-формулы в обоих инструментах.
- CTL — только в NuSMV.
- Фиксировать: время, память, наличие/длину/читаемость контрпримера.
- Опции: POR / bitstate (Spin) vs BDD / -dynamic / SAT-BMC (NuSMV).

## Что сдавать

1. Файлы моделей (`*.pml`, `*.smv`).
2. Этот README с командами.
3. Логи запусков (или краткий пересказ в отчёте).
4. `report.md` (результаты Python-версии + таблица).
5. При желании — короткий текстовый отчёт с разбором одного-двух контрпримеров.

---

**Версии инструментов** (указать фактические при сдаче):  
`spin -v`, `NuSMV` (обычно 2.6.x).
