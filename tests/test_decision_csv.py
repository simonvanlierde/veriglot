"""The decision CSV contract shared with Sensebank; see docs/decision-csv.md."""

import csv
import hashlib
import io
from pathlib import Path

from veriglot.csvio import COLUMNS, read_decisions, unescape_cell, write_findings
from veriglot.review import Finding

FIXTURE = Path(__file__).parent / "fixtures" / "decision-csv.csv"
# Sensebank commits the same bytes at the same path; change both files and both hashes together.
FIXTURE_SHA256 = "faa0a09fcde03aa49b7748e332dab70a0c0dbac6e36367320152c19f216f416e"
PLAIN = {"locale", "severity", "fingerprint"}


def _text() -> str:
    raw = FIXTURE.read_bytes()
    assert hashlib.sha256(raw).hexdigest() == FIXTURE_SHA256
    return raw.decode("utf-8-sig")


def test_decision_csv_fixture_reads_as_the_contract_says():
    rows = {d.id: d for d in read_decisions(io.StringIO(_text(), newline=""))}
    assert rows["nl:quote:length"].edited == 'Zeg "hallo",\r\nen ga'
    assert rows["nl:sum:formula"].proposed == "+1"
    assert rows["nl:sum:formula"].note == "@note"
    assert rows["nl:apostrophe:formula"].proposed == "''+x"
    assert rows["nl:apostrophe:formula"].edited == "'s-Hertogenbosch"
    assert rows["ja:glass:label"].edited == "  ruimte  "
    assert rows["ja:glass:label"].note == "e\u0301 stays decomposed"
    assert rows["nl:empty:missing"].decision == ""
    assert rows["-nl:dash:x"].decision == "=accept"


def test_decision_csv_fixture_round_trips_byte_for_byte():
    text = _text()
    cells = list(csv.DictReader(io.StringIO(text, newline="")))
    findings = [
        Finding(**{c: r[c] if c in PLAIN else unescape_cell(r[c]) for c in COLUMNS[:11]})  # ty: ignore[invalid-argument-type]
        for r in cells
    ]
    out = io.StringIO(newline="")
    write_findings(findings, out, {d.id: d for d in read_decisions(io.StringIO(text, newline=""))})
    assert out.getvalue() == text
