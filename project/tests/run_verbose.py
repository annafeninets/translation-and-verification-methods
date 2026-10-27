"""Подробный запуск тестов HW4.

    python tests/run_verbose.py                    # все тесты
    python tests/run_verbose.py -k cse             # только тесты, в имени которых есть «cse»
    python tests/run_verbose.py --out docs/TEST_REPORT.txt   # ещё и сохранить отчёт в файл
"""
import argparse, io, os, sys, textwrap, time, unittest

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
sys.path.insert(0, ROOT)

from tests import vlog


class Tee:
    def __init__(self, *streams):
        self.streams = streams

    def write(self, s):
        for st in self.streams:
            st.write(s)

    def flush(self):
        for st in self.streams:
            st.flush()


def flatten(suite):
    for t in suite:
        if isinstance(t, unittest.TestSuite):
            yield from flatten(t)
        else:
            yield t


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("-k", default=None, help="подстрока в имени теста")
    ap.add_argument("--out", help="сохранить отчёт в файл")
    a = ap.parse_args()

    fh = open(a.out, "w", encoding="utf-8") if a.out else None
    out = Tee(sys.__stdout__, fh) if fh else sys.__stdout__
    vlog.OUT, vlog.ENABLED = out, True
    w = out.write

    suite = unittest.defaultTestLoader.discover(os.path.join(ROOT, "tests"), top_level_dir=ROOT)
    tests = [t for t in flatten(suite) if not a.k or a.k.lower() in t.id().lower()]

    def source_order(t):                      # порядок как в файле тестов, а не алфавитный
        fn = getattr(t, t._testMethodName)
        return (t.__class__.__module__, t.__class__.__dict__.get("test_ast_json_input", None) is None and 0,
                fn.__code__.co_firstlineno)
    tests.sort(key=lambda t: getattr(t, t._testMethodName).__code__.co_firstlineno)
    w("=" * 100 + "\n")
    w(f" HW4: подробный отчёт тестов. Всего тестов: {len(tests)}\n")
    w("=" * 100 + "\n")
    results, started = [], time.time()
    for i, t in enumerate(tests, 1):
        cls = t.__class__
        class_doc = textwrap.dedent((cls.__doc__ or "").strip())
        doc = (getattr(t, t._testMethodName).__doc__ or "").strip()
        w(f"\n[{i}/{len(tests)}] {cls.__name__}.{t._testMethodName}\n")
        w("-" * 100 + "\n")
        if class_doc:
            w(f"  Группа: {class_doc.splitlines()[0]}\n")
        for line in doc.split("\n"):
            w("  " + line.strip() + "\n" if line.startswith(("ЧТО", "ПРОВЕРЯЕТ", "ВХОД")) else "  " + line.rstrip() + "\n")
        w("  ── ход выполнения ──\n")
        res = unittest.TestResult()
        t0 = time.time()
        t.run(res)
        dt = time.time() - t0
        bad = res.failures + res.errors
        if bad:
            status = "FAILED"
            for _, tb in bad:
                w("  ✘ " + "\n    ".join(tb.strip().split("\n")[-8:]) + "\n")
        else:
            status = "PASSED"
        w(f"  ИТОГ: {'✔' if status == 'PASSED' else '✘'} {status}  ({dt * 1000:.0f} мс)\n")
        results.append((cls.__name__, t._testMethodName, status, dt))

    total = time.time() - started
    w("\n" + "=" * 100 + "\n СВОДКА\n" + "=" * 100 + "\n")
    by = {}
    for c, n, s, dt in results:
        by.setdefault(c, []).append((n, s, dt))
    for c, rows in by.items():
        ok = sum(1 for _, s, _ in rows if s == "PASSED")
        w(f" {c:<14} {ok}/{len(rows)}\n")
        for n, s, dt in rows:
            w(f"    {'✔' if s == 'PASSED' else '✘'} {n:<52} {dt * 1000:>6.0f} мс\n")
    passed = sum(1 for r in results if r[2] == "PASSED")
    w("-" * 100 + "\n")
    w(f" Итого: {passed}/{len(results)} пройдено, {len(results) - passed} провалено, {total:.2f} с\n")
    if fh:
        fh.close()
    return 0 if passed == len(results) else 1


if __name__ == "__main__":
    sys.exit(main())
