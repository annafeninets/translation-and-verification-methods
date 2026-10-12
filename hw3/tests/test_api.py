# Ensure tests import this project's local funny package, not an unrelated
# package named "funny" installed in the virtual environment.
import sys
from pathlib import Path
PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import json, unittest
from funny import analyze, to_dict


def find(d, name, out=None):
    out = [] if out is None else out
    if isinstance(d, dict):
        if d.get("node") == name:
            out.append(d)
        for v in d.values():
            find(v, name, out)
    elif isinstance(d, list):
        for v in d:
            find(v, name, out)
    return out


class Api(unittest.TestCase):
    def test_positions(self):
        r = analyze('func main() {\n    var a: int = "x";\n}\n')
        (d,) = r.diagnostics
        self.assertEqual((d.line, d.col), (2, 18))
        self.assertIn("cannot initialize 'a'", d.msg)

    def test_multiple_errors_collected(self):
        r = analyze("func main() { print(a); print(b); var x: int = true; }")
        self.assertEqual(len(r.diagnostics), 3)

    def test_no_cascade_after_error(self):
        r = analyze("func main() { var x = nope; var y = x + 1; print(y); }")
        self.assertEqual(len(r.diagnostics), 1)

    def test_annotated_ast_types(self):
        r = analyze("func main() { var a = 1 + 2; var s = \"q\"; var b; b = a > 1; }")
        self.assertEqual(r.diagnostics, [])
        d = to_dict(r.program)
        json.dumps(d)  # сериализуется
        decls = {v["name"]: v for v in find(d, "VarDecl")}
        self.assertEqual(decls["a"]["type"], "int")
        self.assertEqual(decls["s"]["type"], "string")
        self.assertEqual(decls["b"]["type"], "bool")  # выведен по первому присваиванию
        self.assertTrue(decls["b"]["inferred"])
        self.assertEqual(find(d, "Binary")[0]["type"], "int")
        self.assertEqual(find(d, "FuncDecl")[0]["signature"], "func() -> void")

    def test_array_types_and_indexing(self):
        src = "func first(a: array<int>, i: int) -> int { return a[i]; } func main() { var a: array<int>; a[0] = 7; print(first(a, 0)); }"
        r = analyze(src)
        self.assertEqual(r.diagnostics, [])
        d = to_dict(r.program)
        self.assertTrue(any(x.get("type") == "int" for x in find(d, "Index")))

    def test_array_element_type_mismatch(self):
        r = analyze('func main() { var a: array<int>; a[0] = true; }')
        self.assertTrue(any("array element of type int" in x.msg for x in r.diagnostics))

    def test_contracts_must_be_bool(self):
        r = analyze('func f(x: int) -> int requires (x) ensures (true) { return x; }')
        self.assertTrue(any("requires clause must be bool" in x.msg for x in r.diagnostics))

    def test_ident_symbol_info(self):
        d = to_dict(analyze("func f(x: int) -> int { return x; }").program)
        ident = find(d, "Ident")[0]
        self.assertEqual(ident["symbol"]["kind"], "param")
        self.assertEqual(ident["type"], "int")

    def test_lexical_error_position(self):
        r = analyze("func main() { var x = 1 @ 2; }")
        self.assertTrue(any(d.phase == "lexical" and (d.line, d.col) == (1, 25) for d in r.diagnostics))

    def test_syntax_error_skips_semantics(self):
        r = analyze("func main() { var x = ; print(undefined); }")
        self.assertFalse(r.syntax_ok)
        self.assertTrue(all(d.phase == "syntax" for d in r.diagnostics))


if __name__ == "__main__":
    unittest.main()
