"""Differential test: `veriglot.icu` accepts and rejects the same messages as the FormatJS parser.

FormatJS runs with `ignore_tag=True` (veriglot scans tags itself) and `requires_other_clause=True`.
"""

import re
from pathlib import Path

import pytest
from hypothesis import assume, given
from hypothesis import strategies as st

from veriglot.catalog import load_catalog
from veriglot.icu import IcuSyntaxError, parse

formatjs = pytest.importorskip("icu_messageformat_parser")

FIXTURES = Path(__file__).parent / "fixtures"
MESSAGES = sorted({e.text for p in FIXTURES.rglob("*.po") for e in load_catalog(p).entries.values()})


def veriglot_accepts(message: str) -> bool:
    try:
        parse(message)
    except IcuSyntaxError:
        return False
    return True


def formatjs_accepts(message: str) -> bool:
    try:
        formatjs.parse(message, ignore_tag=True, requires_other_clause=True)
    except ValueError:
        return False
    return True


@pytest.mark.parametrize("message", MESSAGES)
def test_fixture_messages_agree(message: str):
    assert veriglot_accepts(message) == formatjs_accepts(message)


# (message, veriglot accepts, FormatJS accepts). The strategy below avoids each of these.
KNOWN_DIFFERENCES = [
    ("{n, plural, =-1 {x} other {y}}", False, True),  # veriglot follows Lingui: exact keys are non-negative
    ("{n, spellout}", True, False),  # FormatJS knows only number, date, time and the branching types
    ("text }", False, True),  # FormatJS keeps an unmatched top-level `}` as text
    ("It'<b>{", False, True),  # FormatJS opens a quote at `'<`; veriglot keeps the apostrophe (`l'<0>`)
    ("{a=0}", True, False),  # veriglot allows `=` in an argument name
]


@pytest.mark.parametrize(("message", "ours", "theirs"), KNOWN_DIFFERENCES)
def test_known_differences(message: str, *, ours: bool, theirs: bool):
    assert (veriglot_accepts(message), formatjs_accepts(message)) == (ours, theirs)


TOKENS = ["{", "}", "{n}", "n", "a", " ", ", ", "#", "'", "''", "\n", "::", "=0", "=1", "offset:1 "]
TOKENS += ["plural", "select", "selectordinal", "number", "date", "time", "one", "few", "other"]


@given(st.lists(st.sampled_from(TOKENS), max_size=20).map("".join))
def test_random_messages_agree(message: str):
    try:
        parse(message)
    except IcuSyntaxError as exc:
        assume(not str(exc).startswith("unmatched '}'"))
    assume(not re.search(r"\{[^,}]*=", message))  # `=` in an argument name
    assert veriglot_accepts(message) == formatjs_accepts(message)
