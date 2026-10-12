from dataclasses import dataclass
from typing import List
from .annotate import dump_tree, to_dict
from .checker import Checker
from .diagnostics import Diagnostic
from .lexer import tokenize
from .parser import Parser


@dataclass
class Result:
    program: object
    diagnostics: List[Diagnostic]
    syntax_ok: bool


def analyze(source):
    """Текст программы -> (аннотированный AST, список ошибок).
    При синтаксических ошибках семантический анализ не запускается
    (частичный AST дал бы ложные «undeclared»)."""
    diags = []
    program = Parser(tokenize(source, diags), diags).program()
    syntax_ok = not diags
    if syntax_ok:
        Checker(program, diags).run()
    diags.sort(key=lambda d: (d.line, d.col))
    return Result(program, diags, syntax_ok)
