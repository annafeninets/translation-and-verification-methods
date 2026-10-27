"""Подробный лог для тестов. Молчит при обычном `unittest`; включается раннером tests/run_verbose.py."""
import sys

ENABLED = False
OUT = sys.__stdout__          # не зависит от redirect_stdout внутри тестов
IND = "      "


def say(text="", extra=0):
    if not ENABLED:
        return
    for line in str(text).split("\n"):
        OUT.write(IND + " " * extra + line + "\n")


def block(label, text, extra=0):
    """Многострочный фрагмент под заголовком."""
    if not ENABLED:
        return
    say(f"{label}:", extra)
    for line in str(text).rstrip("\n").split("\n"):
        say("│ " + line, extra + 2)


def ir(label, func_or_prog):
    block(label, func_or_prog)


def fmt(v):
    if isinstance(v, (list, tuple)) and len(v) > 3 and all(isinstance(x, str) for x in v):
        return "[\n" + "\n".join(f"      {x!r}," for x in v) + "\n    ]"
    return repr(v)


def check(tc, what, actual, expected):
    """assertEqual с подробным протоколом."""
    say(f"проверка: {what}")
    say(f"  ожидалось: {fmt(expected)}")
    say(f"  получено : {fmt(actual)}")
    try:
        tc.assertEqual(actual, expected)
    except AssertionError:
        say("  ✘ НЕ СОВПАЛО")
        raise
    say("  ✔ совпало")


def ok(tc, what, cond, detail=""):
    """assertTrue с протоколом."""
    say(f"проверка: {what}" + (f"  [{detail}]" if detail else ""))
    try:
        tc.assertTrue(cond)
    except AssertionError:
        say("  ✘ НЕ ВЫПОЛНЕНО")
        raise
    say("  ✔ выполнено")


def contains(tc, what, needle, haystack):
    say(f"проверка: {what}")
    say(f"  ожидалось, что содержит: {needle!r}")
    say(f"  в: {fmt(haystack)}")
    try:
        tc.assertIn(needle, haystack)
    except AssertionError:
        say("  ✘ НЕ НАЙДЕНО")
        raise
    say("  ✔ найдено")
