# HW5. Проверка моделей на Python — отчёт

Модель: 2 процесса, состояние `(pc0, pc1, flag0, flag1, turn)`, начальное `(0,0,0,0,0)`; шаги чередуются (interleaving), ожидание — self-loop. Справедливость: слабая, каждый процесс делает шаг бесконечно часто (в цикле контрпримера есть ребро каждого процесса). Инструмент: собственный explicit-state checker (`hw5_modelcheck.py`): BFS для инвариантов, SCC Тарьяна для лассо, фикспоинты для CTL.


## Вариант `peterson`: 34 состояний, 68 переходов

**S1** — Взаимное исключение: никогда обе в КС

`G ¬(crit0 ∧ crit1)` → **ВЫПОЛНЕНО**

**S2** — P0 в КС ⇒ его флаг поднят

`G (crit0 → flag0)` → **ВЫПОЛНЕНО**

**S3** — P0 в КС, а P1 ждёт ⇒ turn = 0

`G ((crit0 ∧ wait1) → turn0)` → **ВЫПОЛНЕНО**

**L1** — Нет голодания P0 (при слабой справедливости)

`G (try0 → F crit0)  | fair` → **ВЫПОЛНЕНО**

**L2** — Нет голодания P1 (при слабой справедливости)

`G (try1 → F crit1)  | fair` → **ВЫПОЛНЕНО**

**L1u** — Нет голодания P0 БЕЗ справедливости

`G (try0 → F crit0)  | без fair` → **НАРУШЕНО**
```
  контрпример-лассо (префикс до p∧¬q + цикл без q):
     0. init pc0=idle pc1=idle flag=(0,0) turn=0
     1. P0   pc0=L1   pc1=idle flag=(0,0) turn=0
    ↻ цикл (повторяется бесконечно; замыкается на состояние №1):
     2. P1   pc0=L1   pc1=L1   flag=(0,0) turn=0
     3. P1   pc0=L1   pc1=L2   flag=(0,1) turn=0
     4. P1   pc0=L1   pc1=wait flag=(0,1) turn=0
     5. P1   pc0=L1   pc1=CS   flag=(0,1) turn=0
     6. P1   pc0=L1   pc1=idle flag=(0,0) turn=0
```

**C1** — Взаимное исключение (CTL)

`AG ¬(crit0 ∧ crit1)` → **ВЫПОЛНЕНО**

**C2** — КС достижима для P0 (∃, свидетельство)

`EF crit0` → **ВЫПОЛНЕНО**
```
  свидетельство (кратчайший путь из init):
     0. init pc0=idle pc1=idle flag=(0,0) turn=0
     1. P0   pc0=L1   pc1=idle flag=(0,0) turn=0
     2. P0   pc0=L2   pc1=idle flag=(1,0) turn=0
     3. P0   pc0=wait pc1=idle flag=(1,0) turn=1
     4. P0   pc0=CS   pc1=idle flag=(1,0) turn=1
```

**C3** — Из любого состояния КС P0 остаётся достижимой

`AG EF crit0` → **ВЫПОЛНЕНО**

**C4** — Обе в КС одновременно достижимо (∃, ожидаем ложь)

`EF (crit0 ∧ crit1)` → **НАРУШЕНО**
```
  нужного пути нет. Вычисление Z = μZ. φ ∨ EX Z: |Z| по итерациям = [0], финал |Z|=0 из 34; init ∉ Z.
  Все состояния (34) достижимы из init, и ни одно не удовлетворяет φ (|φ|=0) — значит путь к φ-состоянию невозможен.
```

**C5** — Отклик CTL без справедливости

`AG (try0 → AF crit0)` → **НАРУШЕНО**
```
  контрпример: кратчайший путь из init в состояние, нарушающее подформулу:
     0. init pc0=idle pc1=idle flag=(0,0) turn=0
     1. P0   pc0=L1   pc1=idle flag=(0,0) turn=0
  далее из этого состояния существует бесконечный путь, где ψ не наступает никогда:
     0. init pc0=L1   pc1=idle flag=(0,0) turn=0
    ↻ цикл (повторяется бесконечно; замыкается на состояние №0):
     1. P1   pc0=L1   pc1=L1   flag=(0,0) turn=0
     2. P1   pc0=L1   pc1=L2   flag=(0,1) turn=0
     3. P1   pc0=L1   pc1=wait flag=(0,1) turn=0
     4. P1   pc0=L1   pc1=CS   flag=(0,1) turn=0
     5. P1   pc0=L1   pc1=idle flag=(0,0) turn=0
```

**C6** — P1 не в КС, пока P0 не войдёт

`E[¬crit1 U crit0]` → **ВЫПОЛНЕНО**
```
  свидетельство (кратчайший путь из init):
     0. init pc0=idle pc1=idle flag=(0,0) turn=0
     1. P0   pc0=L1   pc1=idle flag=(0,0) turn=0
     2. P0   pc0=L2   pc1=idle flag=(1,0) turn=0
     3. P0   pc0=wait pc1=idle flag=(1,0) turn=1
     4. P0   pc0=CS   pc1=idle flag=(1,0) turn=1
```


## Вариант `naive`: 16 состояний, 32 переходов

**S1** — Взаимное исключение: никогда обе в КС

`G ¬(crit0 ∧ crit1)` → **НАРУШЕНО**
```
  контрпример (кратчайшая трасса до нарушения):
     0. init pc0=idle pc1=idle flag=(0,0) turn=0
     1. P0   pc0=L1   pc1=idle flag=(0,0) turn=0
     2. P0   pc0=L2   pc1=idle flag=(0,0) turn=0
     3. P1   pc0=L2   pc1=L1   flag=(0,0) turn=0
     4. P1   pc0=L2   pc1=L2   flag=(0,0) turn=0
     5. P0   pc0=CS   pc1=L2   flag=(1,0) turn=0
     6. P1   pc0=CS   pc1=CS   flag=(1,1) turn=0
```

**S2** — P0 в КС ⇒ его флаг поднят

`G (crit0 → flag0)` → **ВЫПОЛНЕНО**

**S3** — P0 в КС, а P1 ждёт ⇒ turn = 0

`G ((crit0 ∧ wait1) → turn0)` → **ВЫПОЛНЕНО**

**L1** — Нет голодания P0 (при слабой справедливости)

`G (try0 → F crit0)  | fair` → **НАРУШЕНО**
```
  контрпример-лассо (префикс до p∧¬q + цикл без q, в цикле шаги обоих процессов):
     0. init pc0=idle pc1=idle flag=(0,0) turn=0
     1. P0   pc0=L1   pc1=idle flag=(0,0) turn=0
    ↻ цикл (повторяется бесконечно; замыкается на состояние №1):
     2. P1   pc0=L1   pc1=L1   flag=(0,0) turn=0
     3. P1   pc0=L1   pc1=L2   flag=(0,0) turn=0
     4. P1   pc0=L1   pc1=CS   flag=(0,1) turn=0
     5. P0   pc0=L1   pc1=CS   flag=(0,1) turn=0
     6. P1   pc0=L1   pc1=idle flag=(0,0) turn=0
     7. P1   pc0=L1   pc1=L1   flag=(0,0) turn=0
     8. P1   pc0=L1   pc1=L2   flag=(0,0) turn=0
     9. P1   pc0=L1   pc1=CS   flag=(0,1) turn=0
    10. P1   pc0=L1   pc1=idle flag=(0,0) turn=0
```

**L2** — Нет голодания P1 (при слабой справедливости)

`G (try1 → F crit1)  | fair` → **НАРУШЕНО**
```
  контрпример-лассо (префикс до p∧¬q + цикл без q, в цикле шаги обоих процессов):
     0. init pc0=idle pc1=idle flag=(0,0) turn=0
     1. P1   pc0=idle pc1=L1   flag=(0,0) turn=0
    ↻ цикл (повторяется бесконечно; замыкается на состояние №1):
     2. P0   pc0=L1   pc1=L1   flag=(0,0) turn=0
     3. P0   pc0=L2   pc1=L1   flag=(0,0) turn=0
     4. P0   pc0=CS   pc1=L1   flag=(1,0) turn=0
     5. P1   pc0=CS   pc1=L1   flag=(1,0) turn=0
     6. P0   pc0=idle pc1=L1   flag=(0,0) turn=0
```

**L1u** — Нет голодания P0 БЕЗ справедливости

`G (try0 → F crit0)  | без fair` → **НАРУШЕНО**
```
  контрпример-лассо (префикс до p∧¬q + цикл без q):
     0. init pc0=idle pc1=idle flag=(0,0) turn=0
     1. P0   pc0=L1   pc1=idle flag=(0,0) turn=0
    ↻ цикл (повторяется бесконечно; замыкается на состояние №1):
     2. P1   pc0=L1   pc1=L1   flag=(0,0) turn=0
     3. P1   pc0=L1   pc1=L2   flag=(0,0) turn=0
     4. P1   pc0=L1   pc1=CS   flag=(0,1) turn=0
     5. P1   pc0=L1   pc1=idle flag=(0,0) turn=0
```

**C1** — Взаимное исключение (CTL)

`AG ¬(crit0 ∧ crit1)` → **НАРУШЕНО**
```
  контрпример: кратчайший путь из init в состояние, нарушающее подформулу:
     0. init pc0=idle pc1=idle flag=(0,0) turn=0
     1. P0   pc0=L1   pc1=idle flag=(0,0) turn=0
     2. P0   pc0=L2   pc1=idle flag=(0,0) turn=0
     3. P1   pc0=L2   pc1=L1   flag=(0,0) turn=0
     4. P1   pc0=L2   pc1=L2   flag=(0,0) turn=0
     5. P0   pc0=CS   pc1=L2   flag=(1,0) turn=0
     6. P1   pc0=CS   pc1=CS   flag=(1,1) turn=0
```

**C2** — КС достижима для P0 (∃, свидетельство)

`EF crit0` → **ВЫПОЛНЕНО**
```
  свидетельство (кратчайший путь из init):
     0. init pc0=idle pc1=idle flag=(0,0) turn=0
     1. P0   pc0=L1   pc1=idle flag=(0,0) turn=0
     2. P0   pc0=L2   pc1=idle flag=(0,0) turn=0
     3. P0   pc0=CS   pc1=idle flag=(1,0) turn=0
```

**C3** — Из любого состояния КС P0 остаётся достижимой

`AG EF crit0` → **ВЫПОЛНЕНО**

**C4** — Обе в КС одновременно достижимо (∃, ожидаем ложь)

`EF (crit0 ∧ crit1)` → **ВЫПОЛНЕНО**
```
  свидетельство (кратчайший путь из init):
     0. init pc0=idle pc1=idle flag=(0,0) turn=0
     1. P0   pc0=L1   pc1=idle flag=(0,0) turn=0
     2. P0   pc0=L2   pc1=idle flag=(0,0) turn=0
     3. P1   pc0=L2   pc1=L1   flag=(0,0) turn=0
     4. P1   pc0=L2   pc1=L2   flag=(0,0) turn=0
     5. P0   pc0=CS   pc1=L2   flag=(1,0) turn=0
     6. P1   pc0=CS   pc1=CS   flag=(1,1) turn=0
```

**C5** — Отклик CTL без справедливости

`AG (try0 → AF crit0)` → **НАРУШЕНО**
```
  контрпример: кратчайший путь из init в состояние, нарушающее подформулу:
     0. init pc0=idle pc1=idle flag=(0,0) turn=0
     1. P0   pc0=L1   pc1=idle flag=(0,0) turn=0
  далее из этого состояния существует бесконечный путь, где ψ не наступает никогда:
     0. init pc0=L1   pc1=idle flag=(0,0) turn=0
    ↻ цикл (повторяется бесконечно; замыкается на состояние №0):
     1. P1   pc0=L1   pc1=L1   flag=(0,0) turn=0
     2. P1   pc0=L1   pc1=L2   flag=(0,0) turn=0
     3. P1   pc0=L1   pc1=CS   flag=(0,1) turn=0
     4. P1   pc0=L1   pc1=idle flag=(0,0) turn=0
```

**C6** — P1 не в КС, пока P0 не войдёт

`E[¬crit1 U crit0]` → **ВЫПОЛНЕНО**
```
  свидетельство (кратчайший путь из init):
     0. init pc0=idle pc1=idle flag=(0,0) turn=0
     1. P0   pc0=L1   pc1=idle flag=(0,0) turn=0
     2. P0   pc0=L2   pc1=idle flag=(0,0) turn=0
     3. P0   pc0=CS   pc1=idle flag=(1,0) turn=0
```


## Вариант `flags_only`: 15 состояний, 30 переходов

**S1** — Взаимное исключение: никогда обе в КС

`G ¬(crit0 ∧ crit1)` → **ВЫПОЛНЕНО**

**S2** — P0 в КС ⇒ его флаг поднят

`G (crit0 → flag0)` → **ВЫПОЛНЕНО**

**S3** — P0 в КС, а P1 ждёт ⇒ turn = 0

`G ((crit0 ∧ wait1) → turn0)` → **ВЫПОЛНЕНО**

**L1** — Нет голодания P0 (при слабой справедливости)

`G (try0 → F crit0)  | fair` → **НАРУШЕНО**
```
  контрпример-лассо (префикс до p∧¬q + цикл без q, в цикле шаги обоих процессов):
     0. init pc0=idle pc1=idle flag=(0,0) turn=0
     1. P0   pc0=L1   pc1=idle flag=(0,0) turn=0
     2. P0   pc0=wait pc1=idle flag=(1,0) turn=0
     3. P1   pc0=wait pc1=L1   flag=(1,0) turn=0
     4. P1   pc0=wait pc1=wait flag=(1,1) turn=0
    ↻ цикл (повторяется бесконечно; замыкается на состояние №4):
     5. P0   pc0=wait pc1=wait flag=(1,1) turn=0
     6. P1   pc0=wait pc1=wait flag=(1,1) turn=0
```

**L2** — Нет голодания P1 (при слабой справедливости)

`G (try1 → F crit1)  | fair` → **НАРУШЕНО**
```
  контрпример-лассо (префикс до p∧¬q + цикл без q, в цикле шаги обоих процессов):
     0. init pc0=idle pc1=idle flag=(0,0) turn=0
     1. P1   pc0=idle pc1=L1   flag=(0,0) turn=0
     2. P0   pc0=L1   pc1=L1   flag=(0,0) turn=0
     3. P0   pc0=wait pc1=L1   flag=(1,0) turn=0
     4. P1   pc0=wait pc1=wait flag=(1,1) turn=0
    ↻ цикл (повторяется бесконечно; замыкается на состояние №4):
     5. P0   pc0=wait pc1=wait flag=(1,1) turn=0
     6. P1   pc0=wait pc1=wait flag=(1,1) turn=0
```

**L1u** — Нет голодания P0 БЕЗ справедливости

`G (try0 → F crit0)  | без fair` → **НАРУШЕНО**
```
  контрпример-лассо (префикс до p∧¬q + цикл без q):
     0. init pc0=idle pc1=idle flag=(0,0) turn=0
     1. P0   pc0=L1   pc1=idle flag=(0,0) turn=0
    ↻ цикл (повторяется бесконечно; замыкается на состояние №1):
     2. P1   pc0=L1   pc1=L1   flag=(0,0) turn=0
     3. P1   pc0=L1   pc1=wait flag=(0,1) turn=0
     4. P1   pc0=L1   pc1=CS   flag=(0,1) turn=0
     5. P1   pc0=L1   pc1=idle flag=(0,0) turn=0
```

**C1** — Взаимное исключение (CTL)

`AG ¬(crit0 ∧ crit1)` → **ВЫПОЛНЕНО**

**C2** — КС достижима для P0 (∃, свидетельство)

`EF crit0` → **ВЫПОЛНЕНО**
```
  свидетельство (кратчайший путь из init):
     0. init pc0=idle pc1=idle flag=(0,0) turn=0
     1. P0   pc0=L1   pc1=idle flag=(0,0) turn=0
     2. P0   pc0=wait pc1=idle flag=(1,0) turn=0
     3. P0   pc0=CS   pc1=idle flag=(1,0) turn=0
```

**C3** — Из любого состояния КС P0 остаётся достижимой

`AG EF crit0` → **НАРУШЕНО**
```
  контрпример: кратчайший путь из init в состояние, нарушающее подформулу:
     0. init pc0=idle pc1=idle flag=(0,0) turn=0
     1. P0   pc0=L1   pc1=idle flag=(0,0) turn=0
     2. P0   pc0=wait pc1=idle flag=(1,0) turn=0
     3. P1   pc0=wait pc1=L1   flag=(1,0) turn=0
     4. P1   pc0=wait pc1=wait flag=(1,1) turn=0
  обоснование: из последнего состояния достижимых состояний: 1, φ выполняется в 0 из них ⇒ EF φ ложно.
```

**C4** — Обе в КС одновременно достижимо (∃, ожидаем ложь)

`EF (crit0 ∧ crit1)` → **НАРУШЕНО**
```
  нужного пути нет. Вычисление Z = μZ. φ ∨ EX Z: |Z| по итерациям = [0], финал |Z|=0 из 15; init ∉ Z.
  Все состояния (15) достижимы из init, и ни одно не удовлетворяет φ (|φ|=0) — значит путь к φ-состоянию невозможен.
```

**C5** — Отклик CTL без справедливости

`AG (try0 → AF crit0)` → **НАРУШЕНО**
```
  контрпример: кратчайший путь из init в состояние, нарушающее подформулу:
     0. init pc0=idle pc1=idle flag=(0,0) turn=0
     1. P0   pc0=L1   pc1=idle flag=(0,0) turn=0
  далее из этого состояния существует бесконечный путь, где ψ не наступает никогда:
     0. init pc0=L1   pc1=idle flag=(0,0) turn=0
    ↻ цикл (повторяется бесконечно; замыкается на состояние №0):
     1. P1   pc0=L1   pc1=L1   flag=(0,0) turn=0
     2. P1   pc0=L1   pc1=wait flag=(0,1) turn=0
     3. P1   pc0=L1   pc1=CS   flag=(0,1) turn=0
     4. P1   pc0=L1   pc1=idle flag=(0,0) turn=0
```

**C6** — P1 не в КС, пока P0 не войдёт

`E[¬crit1 U crit0]` → **ВЫПОЛНЕНО**
```
  свидетельство (кратчайший путь из init):
     0. init pc0=idle pc1=idle flag=(0,0) turn=0
     1. P0   pc0=L1   pc1=idle flag=(0,0) turn=0
     2. P0   pc0=wait pc1=idle flag=(1,0) turn=0
     3. P0   pc0=CS   pc1=idle flag=(1,0) turn=0
```


## Сводная таблица результатов (✓ выполнено / ✗ нарушено)

| Свойство | peterson | naive | flags_only |
|---|---|---|---|
| S1 | ✓ | ✗ | ✓ |
| S2 | ✓ | ✓ | ✓ |
| S3 | ✓ | ✓ | ✓ |
| L1 | ✓ | ✗ | ✗ |
| L2 | ✓ | ✗ | ✗ |
| L1u | ✗ | ✗ | ✗ |
| C1 | ✓ | ✗ | ✓ |
| C2 | ✓ | ✓ | ✓ |
| C3 | ✓ | ✓ | ✗ |
| C4 | ✗ | ✓ | ✗ |
| C5 | ✗ | ✗ | ✗ |
| C6 | ✓ | ✓ | ✓ |

## Наблюдения: время и память (peak tracemalloc), вариант peterson

| Свойство | время, мс | память, КБ |
|---|---|---|
| S1 | 0.938 | 8.7 |
| S2 | 0.560 | 7.3 |
| S3 | 0.580 | 7.3 |
| L1 | 2.084 | 13.4 |
| L2 | 1.958 | 15.3 |
| L1u | 2.079 | 16.6 |
| C1 | 0.337 | 2.8 |
| C2 | 1.046 | 3.7 |
| C3 | 0.378 | 2.8 |
| C4 | 0.469 | 1.4 |
| C5 | 0.736 | 10.1 |
| C6 | 0.737 | 5.4 |

## Эксперимент: редукция состояний (симметрия P0↔P1)

Для симметричных свойств (S1) состояния канонизируются как `min(s, swap(s))`.

| Вариант | состояний | с симметрией | S1 без / с симметрии |
|---|---|---|---|
| peterson | 34 | 17 | True / True |
| naive | 16 | 10 | False / False |
| flags_only | 15 | 9 | True / True |

Примечание: свойства с индексом процесса (L1, L2, S2, S3) несимметричны — к ним редукция по симметрии неприменима.
