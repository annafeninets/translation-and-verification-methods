# HW1: спецификация токенов языка Funny.
# Формат: ИМЯ<пробел>РЕГУЛЯРНОЕ_ВЫРАЖЕНИЕ. Порядок = приоритет (ключевые слова раньше IDENT).
%skip WS COMMENT

FUNCTION function
RETURNS returns
WHILE while
IF if
ELSE else
ASSERT assert
ASSUME assume
INVARIANT invariant
LENGTH length
IDENT [a-zA-Z_][a-zA-Z0-9_]*
INT 0|[1-9][0-9]*
WS [ \t\r\n]+
COMMENT //[^\r\n]*
LPAREN \(
RPAREN \)
LBRACKET \[
RBRACKET \]
LBRACE \{
RBRACE \}
COMMA ,
SEMI ;
PLUS \+
MINUS -
STAR \*
SLASH /
EQ ==
NE !=
LE <=
GE >=
LT <
GT >
ASSIGN =
