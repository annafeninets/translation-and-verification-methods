# HW5 — Полная сдача (Spin + NuSMV + Python)

## Структура архива

```
hw5_complete/
├── README.md                          ← этот файл
├── TESTPLAN.md                        ← полный план тестов и мутаций
├── spin_nusmv/                        ← основная часть (требования курса)
│   ├── README.md                      ← команды Spin / NuSMV
│   ├── peterson.pml                   ← корректный Петерсон
│   ├── naive.pml                      ← мутант (нарушает mutex)
│   ├── flags_only.pml                 ← мутант (starvation)
│   └── peterson.smv                   ← NuSMV + CTL
├── python_checker/                    ← собственный explicit-state checker
│   ├── hw5_modelcheck.py
│   └── report.md                      ← полный отчёт с контрпримерами
└── answers/
    └── HW5_otvety_na_voprosy_zashchity.md   ← ответы на все 25 вопросов защиты
```

## Быстрый старт

### Spin
```bash
cd spin_nusmv
spin -run -a -N mutex peterson.pml          # TRUE
spin -run -a -N mutex naive.pml             # FALSE + counterexample
spin -run -a -N no_starve0 flags_only.pml   # FALSE
```

### NuSMV
```bash
cd spin_nusmv
NuSMV peterson.smv
```

### Python-checker
```bash
cd python_checker
python3 hw5_modelcheck.py --report report.md
python3 hw5_modelcheck.py --variant peterson --verbose
```

## Соответствие требованиям

| Требование | Статус |
|------------|--------|
| Модель из P08/P09 | ✓ Peterson |
| ≥ 3 safety (G) | ✓ S1–S3 |
| ≥ 1–2 liveness | ✓ L1, L2 |
| CTL (при NuSMV) | ✓ C1–C6 |
| Код в Promela **и** NuSMV | ✓ |
| README с командами | ✓ |
| Контрпримеры + обоснования | ✓ report.md |
| Мутационные тесты | ✓ naive + flags_only |
| Ответы на вопросы защиты | ✓ answers/ |
| План тестов | ✓ TESTPLAN.md |
