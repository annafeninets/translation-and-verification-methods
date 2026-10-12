"""Диагностика: сообщение об ошибке + позиция (строка:столбец, нумерация с 1)."""
from dataclasses import dataclass


@dataclass(frozen=True)
class Diagnostic:
    line: int
    col: int
    msg: str
    phase: str = "semantic"  # lexical | syntax | semantic

    def format(self, filename="<input>", source=None):
        out = f"{filename}:{self.line}:{self.col}: error: {self.msg}"
        if source is not None:
            lines = source.splitlines()
            if 1 <= self.line <= len(lines):
                text = lines[self.line - 1]
                out += f"\n    {text}\n    {' ' * (self.col - 1)}^"
        return out

    def __str__(self):
        return self.format()
