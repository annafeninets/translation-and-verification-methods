"""Лексер (минимальный; если есть лексер из HW1/HW2 - можно использовать его)."""
import re
from dataclasses import dataclass
from .diagnostics import Diagnostic

KEYWORDS = {"func", "var", "if", "else", "while", "return", "true", "false", "requires", "ensures", "array"}

_SPEC = [
    ("WS", r"[ \t\r]+"), ("NL", r"\n"), ("COMMENT", r"//[^\n]*"),
    ("STRING", r'"(?:\\.|[^"\\\n])*"'), ("BADSTR", r'"[^"\n]*'),
    ("INT", r"\d+"), ("ID", r"[A-Za-z_]\w*"),
    ("OP", r"->|==|!=|<=|>=|&&|\|\||[+\-*/%<>=!(){}\[\],;:]"), ("BAD", r"."),
]
_RE = re.compile("|".join(f"(?P<{n}>{p})" for n, p in _SPEC))
_ESC = {"n": "\n", "t": "\t", '"': '"', "\\": "\\"}


@dataclass
class Token:
    kind: str
    text: str
    line: int
    col: int
    value: object = None

    @property
    def pos(self):
        return (self.line, self.col)


def tokenize(src, diags):
    toks, line, line_start = [], 1, 0
    for m in _RE.finditer(src):
        kind, text, col = m.lastgroup, m.group(), m.start() - line_start + 1
        if kind == "NL":
            line, line_start = line + 1, m.end()
        elif kind in ("WS", "COMMENT"):
            pass
        elif kind == "BADSTR":
            diags.append(Diagnostic(line, col, "unterminated string literal", "lexical"))
        elif kind == "BAD":
            diags.append(Diagnostic(line, col, f"unexpected character {text!r}", "lexical"))
        else:
            value = None
            if kind == "ID" and text in KEYWORDS:
                kind = text
            elif kind == "OP":
                kind = text
            elif kind == "STRING":
                value = re.sub(r"\\(.)", lambda e: _ESC.get(e.group(1), e.group(1)), text[1:-1])
            toks.append(Token(kind, text, line, col, value))
    toks.append(Token("EOF", "", line, len(src) - line_start + 1))
    return toks
