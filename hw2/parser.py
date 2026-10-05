"""LL(1)-парсер Funny (рекурсивный спуск), по грамматике grammar.txt. Режим паники и формат диагностики — по слайду 10
("Обработка ошибок: LL (паника)"):

    sync = FOLLOW(A) ∪ {";", "}"}
    while peek() not in sync and not eof(): next_token()
    if peek() == ";": next_token()

Сообщения об ошибках — в формате слайда:
    error: expected ')' but got ';' at 3:15
    error: unexpected 'else' at 5:1
"""
from __future__ import annotations

from funny_ast import (
    Assert, Assign, Assume, BinaryOp, Block, Bool, Function, Ident, If, Int,
    Program, UnaryOp, While, ArrayIndex,
)
from lexer import KEYWORDS, Lexer, LexError, Token, tokenize

_SYMBOLS = {
    "LPAREN": "(", "RPAREN": ")", "LBRACE": "{", "RBRACE": "}",
    "LBRACKET": "[", "RBRACKET": "]", "COMMA": ",", "SEMI": ";",
    "ASSIGN": "=", "PLUS": "+", "MINUS": "-", "STAR": "*", "SLASH": "/",
    "EQ": "==", "NE": "!=", "LE": "<=", "GE": ">=", "LT": "<", "GT": ">",
}
_KEYWORD_DISPLAY = {k.upper(): k for k in KEYWORDS}
_WORDS = {"IDENT": "identifier", "INT": "integer literal", "EOF": "end of input"}


def _describe_kind(kind: str) -> str:
    """Как назвать ОЖИДАЕМЫЙ класс токена в сообщении (символ/ключевое
    слово — в кавычках, как в примере слайда; IDENT/INT/EOF — словом)."""
    if kind in _SYMBOLS:
        return f"'{_SYMBOLS[kind]}'"
    if kind in _KEYWORD_DISPLAY:
        return f"'{_KEYWORD_DISPLAY[kind]}'"
    return _WORDS.get(kind, kind)


def _describe_token(t: Token) -> str:
    """Как показать ПОЛУЧЕННЫЙ токен в сообщении."""
    return "end of input" if t.kind == "EOF" else f"'{t.lexeme}'"

STMT_FIRST = {"IF", "WHILE", "ASSERT", "ASSUME", "IDENT", "LBRACE"}


class ParseError(Exception):
    def __init__(self, line: int, col: int, message: str) -> None:
        super().__init__(message)
        self.line, self.col, self.message = line, col, message

    def __str__(self) -> str:
        return f"error: {self.message} at {self.line}:{self.col}"


class Parser:
    def __init__(self, lexer: Lexer) -> None:
        self.lex = lexer
        self.tok: Token = self.lex.next_token()
        self.errors: list[ParseError] = []

    # ---------- базовые операции над потоком токенов ----------

    def advance(self) -> Token:
        t = self.tok
        if t.kind != "EOF":
            self.tok = self.lex.next_token()
        return t

    def expect(self, kind: str) -> Token:
        if self.tok.kind != kind:
            self.error(f"expected {_describe_kind(kind)} but got {_describe_token(self.tok)}")
        t = self.tok
        self.advance()
        return t

    def error(self, message: str) -> None:
        raise ParseError(self.tok.line, self.tok.col, message)

    def error_unexpected(self) -> None:
        self.error(f"unexpected {_describe_token(self.tok)}")

    def recover(self, sync: set[str]) -> None:
        anchors = sync | {"EOF"}
        while self.tok.kind not in anchors:
            self.advance()
        if self.tok.kind == "SEMI" and "SEMI" in sync:
            self.advance()

    # ---------- program := function* ----------

    def parse_program(self) -> Program:
        start = self.tok
        prog = Program(start.line, start.col, [])
        while self.tok.kind != "EOF":
            try:
                prog.functions.append(self.parse_function())
            except ParseError as e:
                self.errors.append(e)
                self.recover({"FUNCTION"})
        return prog

    # ---------- function := "function" IDENT "(" params ")" "returns" IDENT
    #                        requires? ensures? block ----------

    def parse_function(self) -> Function:
        kw = self.expect("FUNCTION")
        name = self.expect("IDENT").lexeme
        self.expect("LPAREN")
        params = self.parse_params()
        self.expect("RPAREN")
        self.expect("RETURNS")
        ret = self.expect("IDENT").lexeme
        requires = self.parse_expr() if self._eat("REQUIRES") else None
        ensures = self.parse_expr() if self._eat("ENSURES") else None
        body = self.parse_block()
        return Function(kw.line, kw.col, name, params, ret, requires, ensures, body)

    def _eat(self, kind: str) -> bool:
        if self.tok.kind == kind:
            self.advance()
            return True
        return False

    # ---------- params := (IDENT ("," IDENT)*)? ----------

    def parse_params(self) -> list[str]:
        params: list[str] = []
        if self.tok.kind == "IDENT":
            params.append(self.expect("IDENT").lexeme)
            while self._eat("COMMA"):
                params.append(self.expect("IDENT").lexeme)
        return params

    # ---------- block := "{" stmt* "}" ----------

    def parse_block(self) -> Block:
        lb = self.expect("LBRACE")
        blk = Block(lb.line, lb.col, [])
        while self.tok.kind not in ("RBRACE", "EOF"):
            try:
                blk.stmts.append(self.parse_stmt())
            except ParseError as e:
                self.errors.append(e)
                self.recover(STMT_FIRST | {"SEMI", "RBRACE"})
        self.expect("RBRACE")
        return blk

    # ---------- stmt := assign | if | while | assert | assume | block

    def parse_stmt(self):
        k = self.tok.kind
        if k == "IF":
            return self.parse_if()
        if k == "WHILE":
            return self.parse_while()
        if k == "ASSERT":
            t = self.advance()
            e = self.parse_expr()
            self.expect("SEMI")
            return Assert(t.line, t.col, e)
        if k == "ASSUME":
            t = self.advance()
            e = self.parse_expr()
            self.expect("SEMI")
            return Assume(t.line, t.col, e)
        if k == "LBRACE":
            return self.parse_block()
        if k == "IDENT":
            a = self.parse_assign()
            self.expect("SEMI")
            return a
        self.error_unexpected()

    # ---------- assign := IDENT "=" expr | IDENT "[" expr "]" "=" expr ----------

    def parse_assign(self) -> Assign:
        name_t = self.expect("IDENT")
        target = Ident(name_t.line, name_t.col, name_t.lexeme)
        if self._eat("LBRACKET"):
            idx = self.parse_expr()
            self.expect("RBRACKET")
            target = ArrayIndex(name_t.line, name_t.col, target, idx)
        self.expect("ASSIGN")
        value = self.parse_expr()
        return Assign(name_t.line, name_t.col, target, value)

    # ---------- if := "if" "(" expr ")" block ("else" block)? ----------

    def parse_if(self) -> If:
        kw = self.expect("IF")
        self.expect("LPAREN")
        cond = self.parse_expr()
        self.expect("RPAREN")
        then = self.parse_block()
        otherwise = self.parse_block() if self._eat("ELSE") else None
        return If(kw.line, kw.col, cond, then, otherwise)

    # ---------- while := "while" "(" expr ")" block ----------

    def parse_while(self) -> While:
        kw = self.expect("WHILE")
        self.expect("LPAREN")
        cond = self.parse_expr()
        self.expect("RPAREN")
        body = self.parse_block()
        return While(kw.line, kw.col, cond, body)

    # ---------- expr := or_expr ----------

    def parse_expr(self):
        return self.parse_or()

    # ---------- or_expr := and_expr ("or" and_expr)* ----------

    def parse_or(self):
        left = self.parse_and()
        while self.tok.kind == "OR":
            t = self.advance()
            right = self.parse_and()
            left = BinaryOp(t.line, t.col, "or", left, right)
        return left

    # ---------- and_expr := not_expr ("and" not_expr)* ----------

    def parse_and(self):
        left = self.parse_not()
        while self.tok.kind == "AND":
            t = self.advance()
            right = self.parse_not()
            left = BinaryOp(t.line, t.col, "and", left, right)
        return left

    # ---------- not_expr := "not" not_expr | cmp_expr ----------

    def parse_not(self):
        if self.tok.kind == "NOT":
            t = self.advance()
            operand = self.parse_not()
            return UnaryOp(t.line, t.col, "not", operand)
        return self.parse_cmp()

    # ---------- cmp_expr := add_expr (cmp_op add_expr)? — НЕ цепочка:

    CMP_OPS = {"EQ": "==", "NE": "!=", "LT": "<", "LE": "<=", "GT": ">", "GE": ">="}

    def parse_cmp(self):
        left = self.parse_add()
        if self.tok.kind in self.CMP_OPS:
            t = self.advance()
            right = self.parse_add()
            return BinaryOp(t.line, t.col, self.CMP_OPS[t.kind], left, right)
        return left

    # ---------- add_expr := mul_expr (("+" | "-") mul_expr)* ----------

    def parse_add(self):
        left = self.parse_mul()
        while self.tok.kind in ("PLUS", "MINUS"):
            t = self.advance()
            right = self.parse_mul()
            left = BinaryOp(t.line, t.col, t.lexeme, left, right)
        return left

    # ---------- mul_expr := unary (("*" | "/") unary)* ----------

    def parse_mul(self):
        left = self.parse_unary()
        while self.tok.kind in ("STAR", "SLASH"):
            t = self.advance()
            right = self.parse_unary()
            left = BinaryOp(t.line, t.col, t.lexeme, left, right)
        return left

    # ---------- unary := "-" unary | primary ----------

    def parse_unary(self):
        if self.tok.kind == "MINUS":
            t = self.advance()
            operand = self.parse_unary()
            return UnaryOp(t.line, t.col, "-", operand)
        return self.parse_primary()

    # ---------- primary := INT | "true" | "false" | IDENT
    #                     | IDENT "[" expr "]" | "(" expr ")" ----------

    def parse_primary(self):
        t = self.tok
        if t.kind == "INT":
            self.advance()
            return Int(t.line, t.col, int(t.lexeme))
        if t.kind == "TRUE":
            self.advance()
            return Bool(t.line, t.col, True)
        if t.kind == "FALSE":
            self.advance()
            return Bool(t.line, t.col, False)
        if t.kind == "IDENT":
            self.advance()
            base = Ident(t.line, t.col, t.lexeme)
            if self._eat("LBRACKET"):
                idx = self.parse_expr()
                self.expect("RBRACKET")
                return ArrayIndex(t.line, t.col, base, idx)
            return base
        if t.kind == "LPAREN":
            self.advance()
            e = self.parse_expr()
            self.expect("RPAREN")
            return e
        self.error_unexpected()


def parse(text: str) -> tuple[Program, list[ParseError]]:
    """Токенизирует и разбирает text. Лексическая ошибка оборачивается в
    ParseError с той же позицией и тем же форматом сообщения, что и
    синтаксические."""
    try:
        lexer = Lexer(text)
    except LexError as e:
        return Program(1, 1, []), [ParseError(e.line, e.col, f"invalid character {e.char!r}")]
    p = Parser(lexer)
    prog = p.parse_program()
    if p.tok.kind != "EOF" and not p.errors:
        p.errors.append(ParseError(p.tok.line, p.tok.col,
                                    f"unexpected {_describe_token(p.tok)} (extra tokens after end of input)"))
    if not p.errors and not prog.functions:
        p.errors.append(ParseError(1, 1, "unexpected end of input (empty program: expected at least one function)"))
    return prog, p.errors
