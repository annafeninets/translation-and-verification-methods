"""Диагностика в формате HW3: `error: <что> at L:C`."""


class Diagnostic:
    def __init__(self, message, line=0, col=0):
        self.message, self.line, self.col = message, line, col

    def __str__(self):
        return f"error: {self.message} at {self.line}:{self.col}"


class CompileError(Exception):
    def __init__(self, diagnostics):
        self.diagnostics = list(diagnostics)
        super().__init__("\n".join(str(d) for d in self.diagnostics))
