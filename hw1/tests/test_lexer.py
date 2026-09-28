"""pytest-обёртка над funny_lexer.checks (то же самое делает `python -m funny_lexer test`)."""
import pathlib
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from funny_lexer.build import build  # noqa: E402
from funny_lexer.checks import all_checks  # noqa: E402
from funny_lexer.spec import DEFAULT_TOKENS, load_spec  # noqa: E402

CHECKS = all_checks(build(DEFAULT_TOKENS))


@pytest.mark.parametrize("chk", CHECKS, ids=lambda c: f"{c.category}:{c.name}")
def test_check(chk):
    assert chk.ok, f"ожидалось {chk.expected!r}, получено {chk.actual!r}"


def test_spec_file_matches_embedded():
    assert load_spec(str(ROOT / "tokens.spec")) == DEFAULT_TOKENS
