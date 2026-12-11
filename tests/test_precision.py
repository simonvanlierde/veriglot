import csv
import json
import math
from typing import TYPE_CHECKING

import pytest

from veriglot import precision
from veriglot.bench import read_jsonl
from veriglot.catalog import load_catalog
from veriglot.cli import main
from veriglot.csvio import write_findings
from veriglot.model import load_prompt
from veriglot.review import Finding, Kind, Severity, check_catalogs

if TYPE_CHECKING:
    from pathlib import Path

PO = 'msgid ""\nmsgstr ""\n"Language: {loc}\\n"\n\n'
EN = {f"k{i}": f"Open the grid number {i}" for i in range(12)}
NL = {f"k{i}": f"Open het raster nummer {i}" for i in range(12)} | {"k11": "Open the grid number 11"}


def write_po(path: Path, loc: str, texts: dict[str, str]) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    body = "".join(f'msgid "{k}"\nmsgstr "{v}"\n\n' for k, v in texts.items())
    path.write_text(PO.format(loc=loc) + body, encoding="utf-8")
    return path


def write_review(
    path: Path, source: Path, target: Path, model_keys: dict[str, str], *, with_checks: bool = True
) -> Path:
    """A ``review-model`` CSV: one model finding per key, after the check findings ``--with-checks`` adds."""
    src, tgt = load_catalog(source), load_catalog(target)
    found = check_catalogs(src, tgt) if with_checks else []
    for key, kind in model_keys.items():
        found.append(
            Finding(
                id=f"nl:{key}:{kind}",
                locale="nl",
                key=key,
                kind=Kind(kind),
                severity=Severity.ERROR,
                source=EN[key],
                target=NL[key],
                context="",
                message="model says so",
                proposed=None,
                fingerprint="0",
            )
        )
    with path.open("w", newline="", encoding="utf-8") as f:
        write_findings(found, f)
    return path


@pytest.fixture
def run(tmp_path: Path) -> dict[str, Path]:
    """Twelve Dutch strings: a and b flag k0-k3, checks flag k11 (untranslated), b failed on k10."""
    en = write_po(tmp_path / "en.po", "en", EN)
    nl = write_po(tmp_path / "nl.po", "nl", NL)
    a = write_review(tmp_path / "a.csv", en, nl, {"k0": "meaning", "k1": "grammar", "k2": "omission"})
    b = write_review(tmp_path / "b.csv", en, nl, {"k1": "meaning", "k2": "grammar", "k3": "register"})
    log = tmp_path / "b.log"
    log.write_text("error: nl:k10: ValueError: finish_reason is 'length', not 'stop'\n", encoding="utf-8")
    return {"en": en, "nl": nl, "a": a, "b": b, "log": log}


def sample(run: dict[str, Path], out: Path, seed: int = 7, per: int = 2) -> dict:
    return precision.sample(
        load_catalog(run["en"]),
        [load_catalog(run["nl"])],
        {"a": run["a"], "b": run["b"]},
        {"b": run["log"]},
        out,
        seed=seed,
        per_stratum=per,
    )


def test_strata_split_flags_by_who_raised_them(run: dict[str, Path], tmp_path: Path):
    manifest = sample(run, tmp_path / "s")
    # k0 a only; k1, k2 both; k3 b only; k11 checks only; k10 failed for b and left out; 6 unflagged
    assert manifest["population"]["nl"] == {"a": 1, "a+b": 2, "b": 1, "checks": 1, "none": 6}
    assert manifest["excluded"]["nl"] == 1
    key = read_jsonl(tmp_path / "s" / "key.jsonl")
    assert {r["stratum"] for r in key} == {"a", "a+b", "b", "checks", "none"}
    both = [r for r in key if r["stratum"] == "a+b"]
    assert len(both) == 2
    assert all(r["weight"] == 1.0 for r in both)  # 2 of 2 drawn
    assert [r["weight"] for r in key if r["stratum"] == "none"] == [3.0, 3.0]  # 2 of 6
    assert "k10" not in {r["key"] for r in key}
    assert next(r for r in key if r["stratum"] == "checks")["flags"]["checks"] == ["untranslated"]


def test_sheet_is_blind(run: dict[str, Path], tmp_path: Path):
    sample(run, tmp_path / "s")
    with (tmp_path / "s" / "sheet-nl.csv").open(newline="", encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))
    assert tuple(rows[0]) == precision.SHEET_COLUMNS
    text = (tmp_path / "s" / "sheet-nl.csv").read_text(encoding="utf-8")
    for leak in ("model says so", "stratum", "a+b", "meaning", "weight"):
        assert leak not in text
    assert [r["row"] for r in rows] == [f"nl-{i:03d}" for i in range(1, len(rows) + 1)]


def test_sheet_order_is_not_grouped_by_stratum(run: dict[str, Path], tmp_path: Path):
    sample(run, tmp_path / "s", per=10)
    strata = [r["stratum"] for r in read_jsonl(tmp_path / "s" / "key.jsonl")]
    assert strata != sorted(strata)


def test_semicolon_sheet_reads_like_a_comma_sheet(run: dict[str, Path], tmp_path: Path):
    sample(run, tmp_path / "s", per=10)
    rated = rate(tmp_path / "s" / "sheet-nl.csv", {"k1": "yes"})
    rows = precision.read_sheet(rated)
    semi = tmp_path / "semi.csv"
    with semi.open("w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=precision.SHEET_COLUMNS, delimiter=";")
        w.writeheader()
        w.writerows(rows)
    assert precision.read_sheet(semi) == rows


def test_sampling_is_seeded(run: dict[str, Path], tmp_path: Path):
    sample(run, tmp_path / "x", seed=3)
    sample(run, tmp_path / "y", seed=3)
    sample(run, tmp_path / "z", seed=4)
    sheet = lambda d: (tmp_path / d / "sheet-nl.csv").read_bytes()  # noqa: E731
    assert sheet("x") == sheet("y")
    assert sheet("x") != sheet("z")


def test_cohen_kappa_reference():
    # 20 yes-yes, 5 yes-no, 10 no-yes, 15 no-no: po 0.7, pe 0.5, kappa 0.4 (the standard worked example)
    a = [True] * 25 + [False] * 25
    b = [True] * 20 + [False] * 5 + [True] * 10 + [False] * 15
    assert precision.cohen_kappa(a, b) == pytest.approx(0.4, abs=1e-12)  # exact arithmetic on small counts
    assert math.isnan(precision.cohen_kappa([True, True], [True, True]))


def test_weighted_precision_reduces_to_wilson_with_equal_weights():
    p, lo, hi, n = precision.weighted([(2.0, True)] * 8 + [(2.0, False)] * 2)
    assert (p, n) == (0.8, 10)
    assert (lo, hi) == pytest.approx((0.4902, 0.9433), abs=1e-4)  # Wilson 8/10, as in test_bench


def test_weighted_precision_follows_population_weights():
    # Stratum 1: 1 of 1 sampled, weight 10, real; stratum 2: 1 of 1, weight 30, not real.
    p, *_ = precision.weighted([(10.0, True), (30.0, False)])
    assert p == pytest.approx(0.25, abs=1e-12)


def rate(path: Path, real: dict[str, str]) -> Path:
    """Fill a sheet: ``real`` maps a key to yes or no; others get no."""
    with path.open(newline="", encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))
    for r in rows:
        r["real_error"] = real.get(r["key"], "no")
        if r["real_error"] == "yes":
            r["category"], r["severity"] = "accuracy/mistranslation", "major"
    out = path.with_name(path.stem + "-rated.csv")
    with out.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=precision.SHEET_COLUMNS)
        w.writeheader()
        w.writerows(rows)
    return out


def test_score_end_to_end(run: dict[str, Path], tmp_path: Path, capsys: pytest.CaptureFixture[str]):
    sample(run, tmp_path / "s", per=10)  # every string drawn, every weight 1
    sheet = tmp_path / "s" / "sheet-nl.csv"
    r1 = rate(sheet, {"k1": "yes", "k2": "yes"})
    sheet2 = tmp_path / "s" / "sheet2.csv"
    sheet2.write_bytes(sheet.read_bytes())
    r2 = rate(sheet2, {"k1": "yes", "k3": "yes"})
    code = main(
        [
            "bench",
            "precision",
            str(tmp_path / "s" / "key.jsonl"),
            "--rating",
            f"r1={r1}",
            "--rating",
            f"r2={r2}",
            "--format",
            "json",
        ]
    )
    assert code == 0
    out = json.loads(capsys.readouterr().out)
    nl = out["locales"]["nl"]
    a = nl["arms"]["a"]  # a flags k0, k1, k2: strict real k1 only; lenient k1, k2
    assert (a["n"], a["strict"]["precision"], a["lenient"]["precision"]) == (
        3,
        pytest.approx(1 / 3),
        pytest.approx(2 / 3),
    )
    assert a["park"] is None  # per-language results carry no verdict
    b = nl["arms"]["b"]  # b flags k1, k2, k3: strict k1; lenient all three
    assert b["strict"]["precision"] == pytest.approx(1 / 3)
    assert nl["arms"]["checks"]["lenient"]["precision"] == 0.0
    assert out["locales"]["all"]["arms"]["checks"]["park"] is None  # not a model review
    # raters agree on 9 of 11 rows: r1 yes on k1, k2; r2 yes on k1, k3
    assert nl["kappa"]["r1 r2"] == pytest.approx(
        precision.cohen_kappa([True, True, False] + [False] * 8, [True, False, True] + [False] * 8), abs=1e-12
    )
    assert out["locales"]["all"]["arms"]["a"]["n"] == 3
    assert out["locales"]["all"]["arms"]["a"]["park"] == "inconclusive"  # 3 rows: the interval spans 1/3


def test_extra_arm_scored_on_the_same_rows(run: dict[str, Path], tmp_path: Path, capsys: pytest.CaptureFixture[str]):
    sample(run, tmp_path / "s", per=10)
    r1 = rate(tmp_path / "s" / "sheet-nl.csv", {"k5": "yes"})
    g = write_review(tmp_path / "g.csv", run["en"], run["nl"], {"k5": "meaning", "k6": "meaning"}, with_checks=False)
    assert (
        main(
            [
                "bench",
                "precision",
                str(tmp_path / "s" / "key.jsonl"),
                "--rating",
                f"r1={r1}",
                "--arm",
                f"gemba={g}",
                "--format",
                "json",
            ]
        )
        == 0
    )
    arm = json.loads(capsys.readouterr().out)["locales"]["nl"]["arms"]["gemba"]
    assert arm["n"] == 2
    assert arm["strict"]["precision"] == 0.5


@pytest.mark.parametrize(
    ("column", "value", "message"),
    [
        ("real_error", "maybe", "real_error"),
        ("category", "vibes", "category"),
        ("severity", "huge", "severity"),
        ("row", "nl-999", "not in the key"),
    ],
)
def test_bad_sheet_is_refused(run: dict[str, Path], tmp_path: Path, column: str, value: str, message: str):
    sample(run, tmp_path / "s", per=10)
    rated = rate(tmp_path / "s" / "sheet-nl.csv", {"k1": "yes"})
    rows = precision.read_sheet(rated)
    target = next(r for r in rows if r["key"] == "k1")
    target[column] = value
    with rated.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=precision.SHEET_COLUMNS)
        w.writeheader()
        w.writerows(rows)
    key = read_jsonl(tmp_path / "s" / "key.jsonl")
    with pytest.raises(ValueError, match=message):
        precision.score(key, {"r1": precision.read_sheet(rated)})


def test_unrated_rows_are_counted_not_scored(run: dict[str, Path], tmp_path: Path):
    sample(run, tmp_path / "s", per=10)
    key = read_jsonl(tmp_path / "s" / "key.jsonl")
    rows = precision.read_sheet(tmp_path / "s" / "sheet-nl.csv")  # blank sheet
    result = precision.score(key, {"r1": rows})
    assert result["unrated"] == len(key)
    assert result["locales"]["nl"]["arms"]["a"]["n"] == 0
    assert result["locales"]["all"]["arms"]["a"]["park"] == "n/a"


@pytest.mark.parametrize(
    ("real", "verdict"),
    [(2, "park"), (30, "keep"), (13, "inconclusive")],
)
def test_park_verdict_follows_the_wilson_interval_around_one_third(real: int, verdict: str):
    rows = [(1.0, True)] * real + [(1.0, False)] * (40 - real)
    p, lo, hi, _ = precision.weighted(rows)
    share = {"precision": p, "interval": [lo, hi]}
    assert precision.park_rule(share, share) == verdict


def test_extra_arm_without_flags_is_an_error(run: dict[str, Path], tmp_path: Path):
    sample(run, tmp_path / "s", per=10)
    key = read_jsonl(tmp_path / "s" / "key.jsonl")
    rated = rate(tmp_path / "s" / "sheet-nl.csv", {"k1": "yes"})
    with pytest.raises(ValueError, match="a"):
        precision.score(key, {"r1": precision.read_sheet(rated)}, {"a": {}})


def test_confirmed_strings_count_as_real_for_every_arm_that_flagged_them(
    run: dict[str, Path], tmp_path: Path, capsys: pytest.CaptureFixture[str]
):
    sample(run, tmp_path / "s", per=10)
    rated = rate(tmp_path / "s" / "sheet-nl.csv", {"k1": "yes"})
    confirmed = tmp_path / "confirmed.txt"
    confirmed.write_text("nl:k3\n", encoding="utf-8")  # only b flagged k3; raters said no
    args = ["bench", "precision", str(tmp_path / "s" / "key.jsonl"), "--rating", f"r1={rated}", "--format", "json"]
    assert main([*args, "--confirmed", str(confirmed)]) == 0
    arms = json.loads(capsys.readouterr().out)["locales"]["nl"]["arms"]
    assert arms["a"]["strict"]["precision"] == pytest.approx(1 / 3)  # k0, k1, k2: unchanged
    assert arms["b"]["strict"]["precision"] == pytest.approx(2 / 3)  # k1, k2, k3: k3 now real


def test_gemba_prompt_renders_with_the_review_fields():
    fields = dict.fromkeys(("language", "locale", "key", "context", "style", "glossary", "source", "target"), "x")
    text = load_prompt("gemba-mqm").render(**fields)
    assert "$" not in text
    assert "critical, major, and minor" in text
