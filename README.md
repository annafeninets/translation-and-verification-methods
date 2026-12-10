# Курс ТВ/DSL — Домашние работы и проект «Компилятор Funny для JVM»

Репозиторий содержит все сданные работы семестра и итоговый проект.

## Структура

| Каталог | Содержание | Контрольная точка |
|---------|------------|-------------------|
| `hw1/` | Лексер (regex → НКА → ДКА) | — |
| `hw2/` | Парсер LL(1) + AST | — |
| `hw3/` | Семантика и вывод типов | — |
| `hw4/` | IR (TAC), CFG, оптимизации | — |
| `hw5/` | Model checking (Spin/NuSMV) | бонус |
| `hw6/` | Логика Хоара, wp, VC | — |
| `project/` | **Компилятор Funny → JVM** | T0 / T1 / Финал |

## Проект (project/)

```bash
cd project
python -m pip install -e .
python -m funny.main examples/loops.src --opt all --class-file out/Main.class --class-name Main
java -cp "out:runtime/funny-runtime.jar" Driver
```

Теги проекта (внутри `project/` или здесь): `t0`, `t1`, `final`.

Подробности — в `project/README.md` и `project/docs/`.

Теги: t0 (после HW3), t1 (после HW4 + прототип проекта), final (полный проект).
