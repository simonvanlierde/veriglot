import shutil
from pathlib import Path

import pytest

from veriglot.apply import ApplyReport, DecisionRow, apply_decisions
from veriglot.catalog import load_catalog
from veriglot.review import check_catalogs, fingerprint

FIXTURES = Path(__file__).parent / "fixtures"
SOURCE = load_catalog(FIXTURES / "credit-matrix/en/messages.po")
ROLE = "https://credit.niso.org/contributor-roles/conceptualization/name"


@pytest.fixture
def target(tmp_path: Path) -> Path:
    path = tmp_path / "nl" / "messages.po"
    path.parent.mkdir()
    shutil.copy(FIXTURES / "broken/nl/messages.po", path)
    return path


def row(
    key: str,
    kind: str,
    source: str,
    target: str,
    decision: str,
    *,
    proposed: str | None = None,
    edited: str | None = None,
) -> DecisionRow:
    return DecisionRow(
        id=f"nl:{key}:{kind}",
        fingerprint=fingerprint(source, target),
        decision=decision,
        proposed=proposed,
        edited=edited,
    )


def statuses(report: ApplyReport) -> list[tuple[str, str, str]]:
    return [(o.id.split(":", 1)[1], o.status, o.reason) for o in report.outcomes]


def test_accept_edit_and_every_rejection_are_accounted(target: Path):
    before = target.read_text(encoding="utf-8")
    rows = [
        row("output.labelSeparator", "whitespace", ": ", ":", "accept", proposed=": "),
        row("cancel", "untranslated", "Cancel", "Cancel", "edit", edited="Annuleren"),
        row("annContributorRestored", "placeholder", "{name} restored.", "{naam} hersteld.", "edit", edited="{nm}"),
        row("sampleNames", "whitespace", "x", "y", "edit", edited="z"),
        DecisionRow(id="nl:noSuchKey:missing", fingerprint="", decision="edit", edited="x"),
        DecisionRow(id="de:cancel:untranslated", fingerprint="", decision="edit", edited="x"),
        row(ROLE, "untranslated", "Conceptualization", "Conceptualisatie", "edit", edited="Concept"),
        row("errImportNoXmlContribs", "tag", "", "", "reject"),
        row("output.levelAnnotation", "syntax", "", "", ""),
        row("removedKey", "extra", "", "Verwijderd", "maybe"),
        row("errImportNoXmlContribs", "tag", "", "", "accept"),
    ]
    report = apply_decisions(SOURCE, load_catalog(target), rows)
    assert statuses(report) == [
        ("output.labelSeparator:whitespace", "applied", ""),
        ("cancel:untranslated", "applied", ""),
        ("annContributorRestored:placeholder", "rejected", "invalid"),
        ("sampleNames:whitespace", "rejected", "stale"),
        ("noSuchKey:missing", "rejected", "unknown"),  # in neither catalog
        ("cancel:untranslated", "skipped", "other locale"),
        (f"{ROLE}:untranslated", "rejected", "read-only"),
        ("errImportNoXmlContribs:tag", "skipped", "declined"),
        ("output.levelAnnotation:syntax", "skipped", "undecided"),
        ("removedKey:extra", "rejected", "invalid decision"),
        ("errImportNoXmlContribs:tag", "rejected", "invalid"),
    ]
    assert report.written
    assert all(o.detail for o in report.outcomes if o.status == "rejected")
    after = target.read_text(encoding="utf-8")
    assert after.replace('msgstr ": "', 'msgstr ":"').replace('"Annuleren"', '"Cancel"') == before
    assert check_catalogs(SOURCE, load_catalog(target))  # other defects remain


def test_second_decision_on_same_entry_is_resolved_or_stale(target: Path):
    rows = [
        row("cancel", "untranslated", "Cancel", "Cancel", "edit", edited="Annuleren"),
        row("cancel", "untranslated", "Cancel", "Cancel", "edit", edited="Afbreken"),
        row("output.labelSeparator", "whitespace", ": ", ":", "edit", edited=": \n"),
        row("output.labelSeparator", "whitespace", ": ", ":", "accept", proposed=": "),
    ]
    report = apply_decisions(SOURCE, load_catalog(target), rows)
    assert statuses(report)[1:] == [
        ("cancel:untranslated", "skipped", "resolved"),
        ("output.labelSeparator:whitespace", "applied", ""),
        ("output.labelSeparator:whitespace", "rejected", "stale"),
    ]


def test_rerun_after_apply_reports_already_applied(target: Path):
    rows = [row("cancel", "untranslated", "Cancel", "Cancel", "edit", edited="Annuleren")]
    apply_decisions(SOURCE, load_catalog(target), rows)
    again = apply_decisions(SOURCE, load_catalog(target), rows)
    assert statuses(again) == [("cancel:untranslated", "skipped", "already applied")]
    assert not again.written


def test_dry_run_writes_nothing(target: Path):
    before = target.read_bytes()
    rows = [row("cancel", "untranslated", "Cancel", "Cancel", "edit", edited="Annuleren")]
    report = apply_decisions(SOURCE, load_catalog(target), rows, dry_run=True)
    assert report.applied
    assert not report.written
    assert target.read_bytes() == before


def test_json_catalogs_are_check_only(tmp_path: Path):
    path = tmp_path / "nl.json"
    path.write_text('{"cancel": "Cancel"}', encoding="utf-8")
    source = tmp_path / "en.json"
    source.write_text('{"cancel": "Cancel"}', encoding="utf-8")
    rows = [row("cancel", "untranslated", "Cancel", "Cancel", "edit", edited="Annuleren")]
    report = apply_decisions(load_catalog(source), load_catalog(path), rows)
    assert statuses(report) == [("cancel:untranslated", "rejected", "unsupported")]


def test_other_locale_rows_skip_and_unknown_kind_is_named(target: Path):
    rows = [
        DecisionRow(id="de:cancel:untranslated", fingerprint="", decision="edit", edited="Abbrechen"),
        DecisionRow(id="de:noSuchKey:typo", fingerprint="", decision="maybe"),
        DecisionRow(id="nl:cancel:typo", fingerprint="", decision="edit", edited="x"),
        DecisionRow(id="nl-cancel", fingerprint="", decision="edit", edited="x"),
        row("cancel", "untranslated", "Cancel", "Cancel", "edit", edited="Annuleren"),
    ]
    report = apply_decisions(SOURCE, load_catalog(target), rows)
    assert [(o.status, o.reason) for o in report.outcomes] == [
        ("skipped", "other locale"),
        ("skipped", "other locale"),
        ("rejected", "unknown"),
        ("rejected", "unknown"),
        ("applied", ""),
    ]
    assert report.outcomes[2].detail == "unknown kind 'typo'"
    assert "malformed id" in report.outcomes[3].detail


def test_changed_catalog_rejects_every_row(target: Path):
    catalog = load_catalog(target)
    target.write_text(target.read_text(encoding="utf-8") + "\n", encoding="utf-8")
    rows = [
        row("cancel", "untranslated", "Cancel", "Cancel", "edit", edited="Annuleren"),
        row("errImportNoXmlContribs", "tag", "", "", "reject"),
    ]
    report = apply_decisions(SOURCE, catalog, rows)
    assert [(o.status, o.reason) for o in report.outcomes] == [("rejected", "catalog changed")] * 2
    assert not report.written


def test_apply_clears_fuzzy_and_says_so(tmp_path: Path):
    path = tmp_path / "messages.po"
    path.write_text(
        'msgid ""\nmsgstr ""\n"Language: nl\\n"\n\n#, fuzzy\nmsgid "cancel"\nmsgstr "Annuleren"\n\n'
        '#, fuzzy\nmsgid "stepContributors"\nmsgstr "Bijdrage"\n',
        encoding="utf-8",
    )
    rows = [
        row("cancel", "fuzzy", "Cancel", "Annuleren", "edit", edited="Annuleren"),
        row("stepContributors", "fuzzy", "Contributors", "Bijdrage", "edit", edited="Bijdragers"),
    ]
    report = apply_decisions(SOURCE, load_catalog(path), rows)
    assert [(o.status, o.detail) for o in report.outcomes] == [("applied", "cleared fuzzy flag")] * 2
    assert "fuzzy" not in path.read_text(encoding="utf-8")
    again = apply_decisions(SOURCE, load_catalog(path), rows[:1])
    assert statuses(again) == [("cancel:fuzzy", "skipped", "already applied")]


def test_later_model_row_on_a_changed_entry_is_stale_not_resolved(target: Path):
    # check_entry never reports a model kind, so "the finding is gone" cannot be shown: the row is stale.
    rows = [
        row("output.labelSeparator", "whitespace", ": ", ":", "accept", proposed=": "),
        row("output.labelSeparator", "meaning", ": ", ":", "accept", proposed=" - "),
    ]
    report = apply_decisions(SOURCE, load_catalog(target), rows, dry_run=True)
    assert statuses(report) == [
        ("output.labelSeparator:whitespace", "applied", ""),
        ("output.labelSeparator:meaning", "rejected", "stale"),
    ]


def test_edit_on_a_key_absent_from_the_target_inserts_it(target: Path):
    before = target.read_bytes()
    rows = [row("stepContributors", "missing", "Contributors", "", "edit", edited="Bijdragers")]
    assert statuses(apply_decisions(SOURCE, load_catalog(target), rows, dry_run=True)) == [
        ("stepContributors:missing", "applied", "")
    ]
    assert target.read_bytes() == before
    later = row("stepContributors", "missing", "Contributors", "", "edit", edited="Medewerkers")
    report = apply_decisions(SOURCE, load_catalog(target), [*rows, later])
    assert statuses(report) == [
        ("stepContributors:missing", "applied", ""),
        ("stepContributors:missing", "skipped", "resolved"),
    ]
    assert target.read_bytes() == before + b'\nmsgid "stepContributors"\nmsgstr "Bijdragers"\n'
    assert load_catalog(target).entries["stepContributors"].text == "Bijdragers"
    again = apply_decisions(SOURCE, load_catalog(target), rows)
    assert statuses(again) == [("stepContributors:missing", "skipped", "already applied")]


def test_insert_keeps_stale_read_only_validation_and_check_only_rules(tmp_path: Path, target: Path):
    source = tmp_path / "en.po"
    source.write_text(
        SOURCE.raw.decode().replace('msgstr "Contributors"', 'msgstr "Co-authors"')
        + '\nmsgid "https://credit.niso.org/contributor-roles/new/name"\nmsgstr "New"\n'
        + '\nmsgid "greet"\nmsgstr "Hi {name}"\n',
        encoding="utf-8",
    )
    rows = [
        row("stepContributors", "missing", "Contributors", "", "edit", edited="Bijdragers"),
        row("https://credit.niso.org/contributor-roles/new/name", "missing", "New", "", "edit", edited="Nieuw"),
        row("greet", "missing", "Hi {name}", "", "edit", edited="Hoi"),
    ]
    report = apply_decisions(load_catalog(source), load_catalog(target), rows)
    assert [(o.status, o.reason) for o in report.outcomes] == [
        ("rejected", "stale"),
        ("rejected", "read-only"),
        ("rejected", "invalid"),
    ]
    assert not report.written
    json_target = tmp_path / "nl.json"
    json_target.write_text("{}", encoding="utf-8")
    rows = [row("stepContributors", "missing", "Contributors", "", "edit", edited="Bijdragers")]
    assert statuses(apply_decisions(SOURCE, load_catalog(json_target), rows)) == [
        ("stepContributors:missing", "rejected", "unsupported")
    ]


def test_duplicated_key_is_not_written(target: Path):
    text = target.read_text(encoding="utf-8")
    target.write_text(text + '\nmsgid "cancel"\nmsgstr "Afbreken"\n', encoding="utf-8")
    before = target.read_bytes()
    rows = [row("cancel", "untranslated", "Cancel", "Cancel", "edit", edited="Annuleren")]
    report = apply_decisions(SOURCE, load_catalog(target), rows)
    assert statuses(report) == [("cancel:untranslated", "rejected", "duplicate")]
    assert target.read_bytes() == before
