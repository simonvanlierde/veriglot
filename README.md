# veriglot

Veriglot checks the translations in an app's message catalogs (Lingui `.po` files and flat JSON) against the source
language, and finds missing strings, broken placeholders, plurals and tags. A person accepts or rejects each proposed
fix on the command line, in a spreadsheet or in a local web page, and a local language model can add suggestions.

## Install

You need [uv](https://docs.astral.sh/uv/). Run the latest version from GitHub without installing it:

```sh
uvx --from git+https://github.com/simonvanlierde/veriglot veriglot --help
```

To keep it installed, run `uv tool install git+https://github.com/simonvanlierde/veriglot`.

## Try it

The repository ships a Dutch catalog with ten planted errors, beside its English source. Clone it and check
the Dutch against the English:

```sh
git clone https://github.com/simonvanlierde/veriglot
cd veriglot
uvx --from git+https://github.com/simonvanlierde/veriglot veriglot check tests/fixtures/credit-matrix/en/messages.po tests/fixtures/broken/nl/messages.po
```

It prints 10 findings and exits 1. Write the same findings as a review sheet:

```sh
uvx --from git+https://github.com/simonvanlierde/veriglot veriglot check tests/fixtures/credit-matrix/en/messages.po tests/fixtures/broken/nl/messages.po --format csv > review.csv
```

Open `review.csv` and write `accept` in the `decision` column of the `output.labelSeparator` row, which proposes the
missing space. Then preview the change:

```sh
uvx --from git+https://github.com/simonvanlierde/veriglot veriglot apply tests/fixtures/broken/nl/messages.po review.csv --source tests/fixtures/credit-matrix/en/messages.po --dry-run
```

To review the same findings in a browser instead, run `veriglot review` with the same two catalogs. It serves a local
page on 127.0.0.1 until you press Ctrl-C.

## Commands

| Command | What it does |
| --- | --- |
| `check SOURCE TARGET...` | check target catalogs against the source; exit 1 on errors |
| `apply TARGET DECISIONS` | write the accepted and edited fixes to a catalog |
| `review SOURCE TARGET...` | review the findings in a local web page |
| `review-model SOURCE TARGET...` | ask a language model on a local server for suggestions |
| `kinds` | list the finding kinds |
| `bench` | the planted-error benchmark for model review, and blind rater sheets for its precision |

Exit codes: 0 no errors, 1 errors found or decisions rejected, 2 usage error, 3 could not run, 4 a model run in
which some answers failed, 130 interrupted.
`veriglot <command> --help` lists each command's options.

[Using veriglot](docs/usage.md) has every finding kind, the review sheet, the web page, model review and the
benchmark. The [design](docs/design.md) explains how the parts fit, and [accessibility](docs/accessibility.md)
covers the web page.

## Contributing

Setup, checks and maintainer tasks are in [DEVELOPMENT.md](DEVELOPMENT.md). The process is in
[CONTRIBUTING.md](.github/CONTRIBUTING.md).

## License

[MIT](LICENSE). Third-party data and model weights keep their own licenses.
