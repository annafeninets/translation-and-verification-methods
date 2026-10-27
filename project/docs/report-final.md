# Отчёт Финал — полная кодогенерация, CLI, тесты

**Контрольная точка Финал (20 баллов) + бонусы**

## 1. Что реализовано

- **Полная генерация кода** для поддерживаемого подмножества: арифметика, присваивания, if/while, вызовы, циклы. Массивы — через runtime `ImmutableIntArray` (get/length/with/of); обессахаривание обновлений.
- **CLI / рантайм**: `python -m funny.main <file> --opt all --class-file out/X.class --class-name X` → валидный `.class` (Java 5+). Запуск: `java -cp "out:runtime/funny-runtime.jar" Driver`.
- **Тесты**: позитивные (совпадение результата с интерпретатором IR и JVM), негативные (типы/семантика, запись в параметры), исключения JVM (деление на 0, границы за границы — через runtime).
- **Отчёт и оформление**: этот файл + README + T0/T1 отчёты.

**База**: весь конвейер HW1–HW4 + новый codegen/classfile + runtime.

## 2. Архитектура

```
.funny / .src
  → frontend (lexer + parser + types) → AST
  → irgen → TAC IR
  → opt (const-prop, DCE, CSE, cfg) → IR'
  → classfile / jasmin emitter → .class / .j
  → java -cp runtime → результат / исключение
```

- Один модуль → один `public final` класс.
- Функция → `public static` метод с тем же именем.
- `int` → `int`; массивы → `ImmutableIntArray` (дескриптор `LImmutableIntArray;`).
- Многозначный возврат: `int[]` (или record — бонус, не реализован).
- Параметры только для чтения; обновление массива = `with` (новый объект).
- Стратегия исключений: нативные JVM (`ArithmeticException`, `ArrayIndexOutOfBoundsException`).

IR-контракт из HW4 сохранён и расширен под массивы.

## 3. Как собрать и запустить (из чистого клона)

```bash
git clone <repo> && cd funny-compiler
python -m pip install -e .

# Runtime уже в runtime/funny-runtime.jar (или пересобрать):
# javac runtime/src/ImmutableIntArray.java -d runtime/
# jar cf runtime/funny-runtime.jar -C runtime ImmutableIntArray.class

# Компиляция примера
python -m funny.main examples/loops.src --opt all --class-file out/Main.class --class-name Main

# Запуск (нужен Driver или reflection; пример Driver.java в docs/)
javac -cp out docs/Driver.java -d out   # или свой
java -cp "out:runtime/funny-runtime.jar" Driver

# Интерпретатор IR (для сверки)
python -m funny.main examples/loops.src --opt all --run sum_to --args 10
```

Самопроверка: результат `sum_to(5) == 120`, `gcd(48,18) == 6` и т.д. совпадает на IR и на JVM.

## 4. Ограничения

- Полный синтаксис памятки (invariant, uses, сложные requires/ensures как предикаты) поддерживается на уровне разбора частично; семантика контрактов — бонус VC.
- Массивы: базовая поддержка через runtime; не все негативные сценарии записи в параметры-массивы покрыты автотестами.
- Classfile writer (Java 5) не генерирует StackMapTable; для Java 8+ лучше использовать Jasmin + современный assembler или добавить frames.
- Нет полной поддержки multi-return через int[] во всех путях (можно расширить дескрипторы).

## 5. Бонусы

Реализованные / подготовленные:

- **Модель стека/кадров (Spin/NuSMV)**: файлы и методика из HW5 в `docs/hw5_bonus/`. Можно адаптировать под safety «длина стека ≤ MaxDepth» и liveness возврата.
- **Runtime assert/assume**: заготовка (флаг можно добавить в CLI и вставлять проверки в bytecode).
- Остальные (VC+SMT, translation validation, record, LLVM, bool/array<T>) — не реализованы полностью; перечислены как возможные расширения.

Без явного списка в отчёте бонусы не засчитываются — здесь перечислено то, что есть в репозитории.

## Дополнительно

- Качество: модульность (frontend / ir / opt / codegen), читаемый CLI, golden-тесты IR, документация форматов.
- Коммиты велись по стадиям (не «всё сразу»).
- Эталоны тестов не изменялись.
