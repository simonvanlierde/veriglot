# Changelog

All notable changes are recorded here, following [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

## [Unreleased]

### Added

- The review page loads the model's findings from an imported `review-model` CSV and lists them beside the checks' findings, labelled Model or Check, with a Found by filter; a model finding whose text changed since the review is marked stale. Export keeps them. Requests may be up to 8 MiB, so a CSV of a few thousand findings fits.
- The review page says when the catalogs pass every check and when no finding matches the filters, has a Reset filters button, and marks Save and Preview disabled, with the reason, until something is decided.
- A `review page` workflow runs `scripts/browser-check.sh` (Playwright and axe) on pull requests that change the package.
- A dev-only differential test checks that `veriglot.icu` accepts and rejects the same messages as the FormatJS parser (`icu-messageformat-parser`) over the fixtures and generated messages, and lists the four known differences.
- `veriglot review-model` and `bench run` exit 4 when some answers failed (a partial run), so a script can tell a partial run from one that could not run; they exit 3 for a server that cannot be reached, a run that stops early, or every answer failing.
- `veriglot review-model --format jsonl` prints each finding as its entry is answered, in completion order, and a summary line last; a terminal shows `reviewed N/M` progress on stderr, except with `--format json` or `jsonl`; a rerun given `--log` explicitly reuses the answers in that log (matched by a new `request_sha256` log field) and asks only for the rest; Ctrl-C or a run that stops on an error still prints the findings answered so far.
- `veriglot kinds` lists the finding kinds, their severity and the command that reports them; `bench score --format json` prints the score cells.
- `src/veriglot/findings.schema.json` describes the `check` and `review-model` JSON and JSON Lines output.
- `veriglot review-model` reviews translations with a model on any chat-completions server and reports `meaning`, `omission`, `addition`, `terminology`, `register`, `grammar` and `untranslated` findings in the same type, CSV and `apply` step as `check`; calls are constrained, validated, retried once and logged with the prompt hash.
- `bench score --qe` tabulates a MetricX-24 quality-estimation baseline (`scripts/metricx_qe.py`) at matched flag rates.
- `veriglot bench make`, `run` and `score` build a planted-error benchmark, run a model in review and direct-judge modes, and report recall per error kind with Wilson intervals; results are in `docs/benchmark.md`. `make` and `run` print a JSON object with `schema_version` and `errors` (`make`: the items `path` and the counts under `items`; `run`: the manifest with `run_dir`), and an unknown `--modes` value or `score` without runs or `--qe` is a usage error (exit 2).
- `veriglot check` compares target catalogs (Lingui `.po`, flat JSON) with their source catalog and reports missing, extra and untranslated keys, placeholder, plural and select, tag, whitespace and ICU syntax problems, as text, JSON or a review CSV.
- `veriglot apply` writes accepted and edited CSV decisions into a `.po` catalog and accounts for every row; stale, unknown, invalid and vendored rows are rejected, never applied.
- `veriglot check` reports entries marked `#, fuzzy` (info), a plural branch that drops `#` or a placeholder its source branch has (warning), and per-branch tag differences; `veriglot apply` drops the `fuzzy` flag from entries it writes.
- `veriglot review SOURCE TARGET...` serves a local web page on 127.0.0.1 to filter findings, edit, accept or reject them and save through the same apply code as `veriglot apply`, with CSV export and import.
- Python development scaffold and [review design](docs/design.md), including the planned CSV and local web review interfaces.

### Changed

- The review page shows Source, Translation and Proposed side by side on wide screens; on narrow screens, picking a finding scrolls its detail into view. Save is the main header action, CSV export and import are quieter links, unsaved changes are marked in the counter, and the key help is folded under "Keys and markers". Edit on a finding with no translation and no proposal starts from the source text, selected, instead of an empty box.
- `veriglot apply` and the review page add a source key the target `.po` lacks as a new entry at the end of the file, with the source entry's extracted comments, references, flags (without `fuzzy`) and `msgctxt`, in the file's line ending; such rows were rejected as `unknown` before. JSON catalogs stay check-only.

### Fixed

- `veriglot apply` writes through a symlinked catalog to its target and keeps the link, instead of replacing the link with a regular file.
- A flat JSON catalog with a UTF-8 byte order mark is read instead of failing with `Unexpected UTF-8 BOM`.
- A key defined twice in a catalog (a `.po` msgid in the same or another context, or a JSON key) is a `duplicate` error finding instead of being dropped silently (same context) or stopping the check (other context); `apply` rejects rows for that key as `duplicate`.
- The review page's Context row shows the catalog path's last two parts (`nl/messages.po:8`) instead of the absolute path, which leaked home folders into screenshots and wrapped over several lines on a phone.
- Importing a CSV with no matching rows on the review page no longer clears the unsaved-changes flag, so the leave warning still guards earlier decisions.
- An `=` in an ICU argument name (`{a=0}`) is a syntax error, as in ICU and FormatJS.
- Every plural and select nested in a branch, and every repeat of a branching argument, is compared with the source argument at the same place; only the first occurrence of each name was compared before.
- The JSON printed when a command fails keeps the success shape (`findings: []` for `check` and `review-model`), and Ctrl-C with `--format json` or `jsonl` prints the object too.
- `veriglot apply` rejects a later row of a model kind on an entry an earlier row changed as stale, instead of skipping it as resolved.
- Model calls retry with a doubled `max_tokens` after a length stop, treat `http.client` errors as recorded failures, ignore proxy variables and redirects for loopback servers, and JSON-encode catalog text in the prompts; `--extra-body` must be a JSON object.
- `bench run` keeps answers as they arrive, retries failed items on rerun (and an item whose answer line a stopped run cut off), refuses to mix runs and exits 3 on failures; `bench score` checks the items hash.
- `veriglot apply` no longer writes into the previous entry when an earlier `msgstr` holds U+2028, U+2029, form feed or another character Python treats as a line break; it now checks the msgid of every block it replaces.
- Catalogs with a UTF-8 byte order mark are read correctly (the header no longer swallows the first entry), and malformed `.po` lines such as unterminated strings exit with code 3 and the line number instead of being read silently.
- Non-integer `=N` keys (`=abc`, `=inf`, `=1.5`), plural or select arguments without branches or without `other`, and unknown argument types are syntax findings instead of crashes or passes.
- Targets with more or fewer plural categories than the source no longer get false tag errors; `offset:` is taken into account when checking category coverage; a whitespace-only translation is reported as missing.
- `veriglot apply` skips rows for other locales and rows an earlier row resolved, names unknown kinds, proposes whitespace fixes only when they pass the checks, writes the catalog atomically and reports every row as `catalog changed` if the file changed meanwhile. Decisions read from stdin may carry a byte order mark.
- CSV text cells that a spreadsheet would run as a formula are written with a leading `'`, which `apply` strips.

[Unreleased]: https://github.com/simonvanlierde/veriglot/commits/main
