"""Precision of review flags on a real catalog, judged by blind native raters.

``sample`` draws strings per language from strata defined by who flagged them: each set of
models (``a``, ``b``, ``a+b``), the deterministic checks alone (``checks``), or nobody (``none``).
It writes one rater sheet per language, shuffled and without any model output, and a private
key that maps each sheet row back to its stratum, its flags and its sampling weight.

``score`` reads the filled sheets and reports, per language and arm, the share of flagged strings
that raters call a real error. Strata are drawn at different rates, so each row counts with the
weight population/sampled of its stratum, and the interval is a Wilson interval on Kish's
effective sample size. With several raters a row is real under ``strict`` when every rater says
so and under ``lenient`` when any does; Cohen's kappa is reported per rater pair. Strings listed
as confirmed errors count as real for every arm that flagged them, rated or not.
"""

import csv
import itertools
import json
import math
import random
from typing import TYPE_CHECKING, Any

from veriglot.bench import read_jsonl, sha256_file, wilson
from veriglot.canary import append_jsonl
from veriglot.csvio import escape_cell, unescape_cell
from veriglot.review import check_catalogs

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable, Mapping
    from pathlib import Path

    from veriglot.catalog import Catalog

CHECKS = "checks"
NONE = "none"
SHEET_COLUMNS = (
    "row",
    "locale",
    "key",
    "context",
    "source",
    "target",
    "real_error",
    "category",
    "severity",
    "span",
    "comment",
)
# MQM categories that occur in UI strings; docs/m5-rater-instructions.md defines each one.
CATEGORIES = (
    "accuracy/mistranslation",
    "accuracy/omission",
    "accuracy/addition",
    "accuracy/untranslated",
    "fluency/grammar",
    "fluency/spelling",
    "fluency/punctuation",
    "terminology",
    "style/register",
    "style/awkward",
    "locale-convention",
    "other",
)
SEVERITIES = ("minor", "major", "critical")
PARK_BELOW = 1 / 3
"""The park rule: fewer than 1 in 3 flags real parks the model review."""
VERDICT_ON = "all"
"""Only the pooled result carries a park verdict; per language the interval is too wide."""

type Flags = dict[tuple[str, str], list[str]]


def read_flags(path: Path, checks: Iterable[tuple[str, str]] = ()) -> Flags:
    """Kinds per ``(locale, key)`` in a review CSV, leaving out rows equal to an ``(id, message)`` in ``checks``.

    A ``review-model --with-checks`` CSV holds the deterministic findings too; passing them as
    ``checks`` keeps only what the model said.
    """
    skip = set(checks)
    flags: Flags = {}
    with path.open(newline="", encoding="utf-8-sig") as f:
        for row in csv.DictReader(f):
            if (unescape_cell(row["id"]), unescape_cell(row["message"])) in skip:
                continue
            flags.setdefault((row["locale"], unescape_cell(row["key"])), []).append(unescape_cell(row["kind"]))
    return {k: sorted(set(v)) for k, v in flags.items()}


def read_failed(path: Path) -> set[tuple[str, str]]:
    """``(locale, key)`` of each call a ``review-model`` stderr log reports as ``error: <locale>:<key>: ...``."""
    failed = set()
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.startswith("error: ") and line.count(":") >= 3:
            locale, key = line.removeprefix("error: ").split(":")[:2]
            failed.add((locale, key))
    return failed


def sample(
    source: Catalog,
    targets: list[Catalog],
    reviews: Mapping[str, Path],
    failed: Mapping[str, Path],
    out: Path,
    *,
    seed: int,
    per_stratum: int,
) -> dict[str, Any]:
    """Write ``sheet-<locale>.csv`` per target, ``key.jsonl`` and ``manifest.json`` to ``out``; return the manifest.

    A string a model failed to answer has no verdict from it, so it is left out of every stratum.
    """
    out.mkdir(parents=True, exist_ok=True)
    key_path = out / "key.jsonl"
    key_path.unlink(missing_ok=True)
    checks = {t.locale: check_catalogs(source, t) for t in targets}
    check_ids = {(f.id, f.message) for found in checks.values() for f in found}
    model_flags = {name: read_flags(p, check_ids) for name, p in reviews.items()}
    no_answer = set().union(*(read_failed(p) for p in failed.values()))
    population: dict[str, dict[str, int]] = {}
    excluded: dict[str, int] = {}
    for target in targets:
        loc = target.locale
        check_kinds: dict[str, set[str]] = {}
        for f in checks[loc]:
            check_kinds.setdefault(f.key, set()).add(str(f.kind))
        strata: dict[str, list[dict[str, Any]]] = {}
        excluded[loc] = 0
        for key, src in source.entries.items():
            entry = target.entries.get(key)
            if entry is None or not entry.text.strip():
                continue
            if (loc, key) in no_answer:
                excluded[loc] += 1
                continue
            flags = {name: f.get((loc, key), []) for name, f in model_flags.items()}
            flags[CHECKS] = sorted(check_kinds.get(key, ()))
            stratum = "+".join(sorted(n for n in reviews if flags[n])) or (CHECKS if flags[CHECKS] else NONE)
            strata.setdefault(stratum, []).append(
                {
                    "locale": loc,
                    "key": key,
                    "context": src.context or entry.context,
                    "source": src.text,
                    "target": entry.text,
                    "flags": flags,
                }
            )
        population[loc] = {s: len(rows) for s, rows in sorted(strata.items())}
        rng = random.Random(f"{seed}:{loc}")  # noqa: S311 - not security; str seeds hash with SHA-512: stable across runs
        drawn = []
        for stratum, rows in sorted(strata.items()):
            picked = rng.sample(rows, min(per_stratum, len(rows)))
            drawn += [r | {"stratum": stratum, "weight": len(rows) / len(picked)} for r in picked]
        rng.shuffle(drawn)
        with (out / f"sheet-{loc}.csv").open("w", newline="", encoding="utf-8-sig") as f:
            w = csv.DictWriter(f, SHEET_COLUMNS, quoting=csv.QUOTE_ALL, lineterminator="\n")
            w.writeheader()
            for i, r in enumerate(drawn, 1):
                r["row"] = f"{loc}-{i:03d}"
                w.writerow({c: escape_cell(r.get(c, "")) for c in SHEET_COLUMNS})
                append_jsonl(key_path, {k: r[k] for k in ("row", "locale", "key", "stratum", "weight", "flags")})
    inputs = {"source": source.path, **{t.locale: t.path for t in targets}}
    inputs |= {f"review {n}": p for n, p in reviews.items()} | {f"failed {n}": p for n, p in failed.items()}
    manifest = {
        "seed": seed,
        "per_stratum": per_stratum,
        "inputs_sha256": {name: sha256_file(p) for name, p in inputs.items()},
        "population": population,
        "excluded": excluded,
    }
    (out / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    return manifest


def read_sheet(path: Path) -> list[dict[str, str]]:
    """Rows of a rater sheet, text cells unescaped.

    Raises:
        ValueError: a column of the sheet is missing.
    """
    with path.open(newline="", encoding="utf-8-sig") as f:
        header = f.readline()
        f.seek(0)
        # Excel set to Dutch, German or French saves "CSV" with semicolons.
        reader = csv.DictReader(f, delimiter=";" if header.count(";") > header.count(",") else ",")
        if missing := [c for c in SHEET_COLUMNS if c not in (reader.fieldnames or ())]:
            msg = f"{path.as_posix()}: rater sheet lacks column(s) {', '.join(missing)}"
            raise ValueError(msg)
        return [{k: unescape_cell((v or "").strip()) for k, v in row.items() if k} for row in reader]


def cohen_kappa(a: list[bool], b: list[bool]) -> float:
    """Cohen's kappa of two raters' yes/no labels on the same rows; NaN when there are none or chance agreement is 1."""
    n = len(a)
    if n == 0:
        return math.nan
    po = sum(x == y for x, y in zip(a, b, strict=True)) / n
    pa, pb = sum(a) / n, sum(b) / n
    pe = pa * pb + (1 - pa) * (1 - pb)
    return math.nan if pe == 1 else (po - pe) / (1 - pe)


def weighted(rows: list[tuple[float, bool]]) -> tuple[float, float, float, float]:
    """Weighted share of ``True`` with a Wilson interval on Kish's effective size: ``(p, lo, hi, n_eff)``."""
    if not rows:
        return (math.nan, math.nan, math.nan, 0.0)
    total = sum(w for w, _ in rows)
    p = sum(w for w, real in rows if real) / total
    n_eff = total * total / sum(w * w for w, _ in rows)
    lo, hi = wilson(p * n_eff, n_eff)
    return (p, lo, hi, n_eff)


def _labels(key: list[dict[str, Any]], ratings: Mapping[str, list[dict[str, str]]]) -> dict[str, dict[str, bool]]:
    """``row -> rater -> real``, for the rows each rater filled in.

    Raises:
        ValueError: a row is not in the key, names another string, or has an invalid label.
    """
    by_row = {r["row"]: r for r in key}
    labels: dict[str, dict[str, bool]] = {}
    for rater, rows in ratings.items():
        for r in rows:
            where = f"rater {rater}, row {r['row']}"
            k = by_row.get(r["row"])
            if k is None:
                msg = f"{where}: not in the key"
                raise ValueError(msg)
            if (r["locale"], r["key"]) != (k["locale"], k["key"]):
                msg = f"{where}: names {r['locale']}:{r['key']}, the key has {k['locale']}:{k['key']}"
                raise ValueError(msg)
            real = r["real_error"].lower()
            if not real:
                continue
            if real not in ("yes", "no"):
                msg = f"{where}: real_error must be yes, no or empty, not {r['real_error']!r}"
                raise ValueError(msg)
            if real == "yes" and r["category"] not in CATEGORIES:
                msg = f"{where}: category {r['category']!r} is not one of {', '.join(CATEGORIES)}"
                raise ValueError(msg)
            if real == "yes" and r["severity"] not in SEVERITIES:
                msg = f"{where}: severity {r['severity']!r} is not one of {', '.join(SEVERITIES)}"
                raise ValueError(msg)
            labels.setdefault(r["row"], {})[rater] = real == "yes"
    return labels


def _share(rows: list[tuple[float, bool]]) -> dict[str, Any]:
    p, lo, hi, n_eff = weighted(rows)
    if not rows:
        return {"precision": None, "interval": None, "n_eff": 0.0}
    return {"precision": p, "interval": [lo, hi], "n_eff": n_eff}


def park_rule(strict: dict[str, Any], lenient: dict[str, Any]) -> str:
    """``park`` if the lenient interval is under 1/3, ``keep`` if the strict one is above it, else ``inconclusive``."""
    if lenient["precision"] is None:
        return "n/a"
    if lenient["interval"][1] < PARK_BELOW:
        return "park"
    return "keep" if strict["interval"][0] > PARK_BELOW else "inconclusive"


def read_confirmed(path: Path) -> set[tuple[str, str]]:
    """``(locale, key)`` per non-blank ``locale:key`` line."""
    lines = path.read_text(encoding="utf-8").splitlines()
    return {(loc, key) for loc, _, key in (line.strip().partition(":") for line in lines if line.strip())}


def score(
    key: list[dict[str, Any]],
    ratings: Mapping[str, list[dict[str, str]]],
    arms: Mapping[str, Flags] | None = None,
    confirmed: Iterable[tuple[str, str]] = (),
) -> dict[str, Any]:
    """Precision per language and arm, stratum counts and rater agreement; see the module docstring.

    ``arms`` adds reviews made after sampling (a baseline prompt, say), scored on the same rows.
    ``confirmed`` lists ``(locale, key)`` known to be real errors without a rater.

    Raises:
        ValueError: a sheet row is invalid (see ``_labels``), or an arm in ``arms`` has no flags.
    """
    labels = _labels(key, ratings)
    extra = dict(arms or {})
    if empty := sorted(a for a, f in extra.items() if not f):
        msg = f"arm(s) {', '.join(empty)} have no flags; check the review CSV"
        raise ValueError(msg)
    known = set(confirmed)
    sure = {r["row"] for r in key if (r["locale"], r["key"]) in known}

    def real(r: dict[str, Any], agree: Callable[[Iterable[bool]], bool]) -> bool:
        return r["row"] in sure or agree(labels[r["row"]].values())

    names = sorted({a for r in key for a in r["flags"]} | set(extra))
    raters = sorted(ratings)
    result: dict[str, Any] = {
        "raters": raters,
        "unrated": sum(r["row"] not in labels and r["row"] not in sure for r in key),
        "confirmed": len(sure),
        "locales": {},
    }
    for loc in [*sorted({r["locale"] for r in key}), VERDICT_ON]:
        rows = [r for r in key if loc in (VERDICT_ON, r["locale"]) and (r["row"] in labels or r["row"] in sure)]
        out_arms = {}
        for arm in names:
            flags = extra[arm] if arm in extra else {(r["locale"], r["key"]): r["flags"].get(arm) for r in rows}
            flagged = [r for r in rows if flags.get((r["locale"], r["key"]))]
            strict = _share([(r["weight"], real(r, all)) for r in flagged])
            lenient = _share([(r["weight"], real(r, any)) for r in flagged])
            out_arms[arm] = {
                "n": len(flagged),
                "strict": strict,
                "lenient": lenient,
                "park": park_rule(strict, lenient) if loc == VERDICT_ON and arm != CHECKS else None,
            }
        strata = {}
        for stratum in sorted({r["stratum"] for r in rows}):
            in_s = [r for r in rows if r["stratum"] == stratum]
            k = sum(real(r, all) for r in in_s)
            strata[stratum] = {"real_strict": k, "n": len(in_s), "interval": list(wilson(k, len(in_s)))}
        kappa = {}
        for a, b in itertools.combinations(raters, 2):
            both = [
                labels[r["row"]] for r in rows if r["row"] in labels and a in labels[r["row"]] and b in labels[r["row"]]
            ]
            value = cohen_kappa([x[a] for x in both], [x[b] for x in both])
            kappa[f"{a} {b}"] = None if math.isnan(value) else value
        result["locales"][loc] = {"arms": out_arms, "strata": strata, "kappa": kappa}
    return result


def read_key(path: Path) -> list[dict[str, Any]]:
    """The key file ``sample`` wrote."""
    return read_jsonl(path)


def _pct(share: dict[str, Any]) -> str:
    if share["precision"] is None:
        return "n/a"
    lo, hi = share["interval"]
    return f"{share['precision']:.0%} [{lo:.0%}-{hi:.0%}]"


def table(result: dict[str, Any]) -> str:
    """Markdown tables: precision per arm, then real errors per stratum, then kappa, for each language."""
    parts = [
        (
            f"Raters: {', '.join(result['raters'])}; unrated rows: {result['unrated']};"
            f" confirmed without a rater: {result['confirmed']}. The park rule is judged on `all` only."
        )
    ]
    for loc, data in result["locales"].items():
        parts += [
            "",
            f"### {loc}",
            "",
            "| Arm | Flags rated | Precision, all raters agree | Precision, any rater | Park rule |",
            "|---|---|---|---|---|",
        ]
        parts += [
            f"| {arm} | {a['n']} | {_pct(a['strict'])} | {_pct(a['lenient'])} | {a['park'] or '-'} |"
            for arm, a in data["arms"].items()
        ]
        parts += ["", "| Stratum | Real (all raters agree) / rated, unweighted |", "|---|---|"]
        for stratum, s in data["strata"].items():
            lo, hi = s["interval"]
            parts.append(f"| {stratum} | {s['real_strict']}/{s['n']} [{lo:.0%}-{hi:.0%}] |")
        if data["kappa"]:
            kappas = ", ".join(f"{p}: {'n/a' if v is None else f'{v:.2f}'}" for p, v in data["kappa"].items())
            parts += ["", f"Cohen's kappa: {kappas}."]
    return "\n".join(parts)
