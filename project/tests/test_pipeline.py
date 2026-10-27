"""Smoke tests for the full pipeline (T1 / Final)."""
import os
import subprocess
import tempfile
import unittest
from funny.frontend import compile_source
from funny.pipeline import build_pipeline
from funny.opt import OptConfig
from funny.classfile import write_class
from funny.interp import Interp

class TestPipeline(unittest.TestCase):
    def test_sum_to_ir_and_jvm(self):
        src = open(os.path.join(os.path.dirname(__file__), "..", "examples", "loops.src")).read()
        ast = compile_source(src)
        before, after, _ = build_pipeline(ast, OptConfig.parse("all"))
        r = Interp(after).call("sum_to", [5])
        self.assertEqual(r, 120)

        with tempfile.TemporaryDirectory() as d:
            cls = os.path.join(d, "Main.class")
            write_class(after, cls, "Main")
            # quick size check
            self.assertGreater(os.path.getsize(cls), 100)

    def test_isqrt(self):
        src = open(os.path.join(os.path.dirname(__file__), "..", "examples", "sqrt_simple.src")).read()
        ast = compile_source(src)
        _, after, _ = build_pipeline(ast, OptConfig.parse("all"))
        self.assertEqual(Interp(after).call("isqrt", [10]), 3)
        self.assertEqual(Interp(after).call("isqrt", [100]), 10)

if __name__ == "__main__":
    unittest.main()
