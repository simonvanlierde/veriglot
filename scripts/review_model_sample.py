# ruff: noqa: INP001 - a standalone helper of browser-check.sh
"""Write review-model.csv next to the browser-check catalogs: what `veriglot review-model` would print.

Three model findings on DIR/nl/messages.po; the last was made against older text, so it is stale.
Usage: uv run python scripts/review_model_sample.py DIR
"""

import sys
from pathlib import Path

from veriglot.catalog import load_catalog
from veriglot.csvio import write_findings
from veriglot.review import Finding, Kind, Severity, fingerprint

out = Path(sys.argv[1])
en, nl = load_catalog(out / "en/messages.po"), load_catalog(out / "nl/messages.po")
rows = [
    ("errImportNoXmlContribs", Kind.GRAMMAR, "article", "Geen contrib-elementen gevonden in het XML-bestand.", None),
    ("sampleNames", Kind.TERMINOLOGY, "names stay as written", None, None),
    ("normsPosition", Kind.REGISTER, "informal", None, "older text"),
]
found = []
for key, kind, message, proposed, then in rows:
    source, target = en.entries[key].text, then or nl.entries[key].text
    where = f"{(out / 'nl/messages.po').as_posix()}:{nl.entries[key].line}"
    found.append(
        Finding(
            f"nl:{key}:{kind}",
            "nl",
            key,
            kind,
            Severity.WARNING,
            source,
            target,
            where,
            message,
            proposed,
            fingerprint(source, target),
        )
    )
with (out / "review-model.csv").open("w", encoding="utf-8", newline="") as stream:
    write_findings(found, stream)
