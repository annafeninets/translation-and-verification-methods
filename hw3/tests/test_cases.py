"""Файловые тесты: pos_*.fn - ошибок быть не должно; neg_*.fn - на каждой строке с
`// error: текст` ожидается ошибка, содержащая текст; на остальных строках ошибок нет."""
# Ensure tests import this project's local funny package, not an unrelated
# package named "funny" installed in the virtual environment.
import sys
from pathlib import Path
PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))


import glob, os, re, unittest
from funny import analyze

HERE = os.path.join(os.path.dirname(__file__), "cases")
MARK = re.compile(r"//\s*error:\s*(.*?)(?=//\s*error:|$)")


def expectations(src):
    out = []
    for n, line in enumerate(src.splitlines(), 1):
        out += [(n, t.strip()) for t in MARK.findall(line)]
    return out


class FileCases(unittest.TestCase):
    pass


def make(path):
    def t(self):
        with open(path, encoding="utf-8") as fh:
            src = fh.read()
        actual = [(d.line, d.msg) for d in analyze(src).diagnostics]
        left = list(actual)
        for line, text in expectations(src):
            hit = next((a for a in left if a[0] == line and text in a[1]), None)
            self.assertIsNotNone(hit, f"{os.path.basename(path)}:{line}: expected error containing {text!r}; got {actual}")
            left.remove(hit)
        self.assertEqual(left, [], "unexpected diagnostics")
    return t


for p in sorted(glob.glob(os.path.join(HERE, "*.fn"))):
    # Новые 22 презентационных кейса запускаются run_tests.py; здесь оставляем
    # legacy-файловые тесты, у которых негативные ожидания размечены inline.
    src = open(p, encoding="utf-8").read()
    if os.path.basename(p).startswith("neg_") and not expectations(src):
        continue
    setattr(FileCases, "test_" + os.path.basename(p)[:-3], make(p))
