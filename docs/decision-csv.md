# Decision CSV

The reviewer decision CSV is the file a person fills in to say what happens to each finding.
Veriglot and [Sensebank](https://github.com/simonvanlierde/sensebank) share this format. Each repo
has its own reader and writer, and both follow the rules below.

## Rules

- **Columns**, in this order:
  `id,locale,key,kind,severity,source,target,context,message,proposed,fingerprint,decision,edited,note`.
  A reader needs `id`, `fingerprint` and `decision`. It ignores any other column it does not use.
- **Encoding:** UTF-8 without a byte order mark on write. A reader accepts a byte order mark, because
  spreadsheets add one. Text is kept as it is, with no Unicode normalisation.
- **Quoting:** every cell is quoted with `"`, and a `"` inside a cell is doubled. Quoting every cell
  keeps leading and trailing spaces when a spreadsheet opens the file.
- **Newlines:** every row ends in LF. A line break inside a cell (LF or CRLF) is kept as it is, inside
  the quotes. A reader opens the file with `newline=""`, so a CR inside a cell survives.
- **Formula guard:** a spreadsheet runs a cell as a formula when it starts with `=`, `+`, `-`, `@`, a
  tab or a carriage return. The writer puts one `'` in front of such a cell. It also does this for a
  cell that starts with one or more `'` followed by one of those characters, so that the escape can be
  undone. The reader removes exactly that one `'`. A cell such as `'s-Hertogenbosch` is left as it is.
  This applies to every column except `locale`, `severity` and `fingerprint`. Those three columns hold
  only fixed values.
- **Decision words:** `accept` writes `proposed`, `edit` writes `edited`, `reject` declines, and an
  empty cell means undecided. Case and surrounding spaces are ignored.

## The shared fixture

`tests/fixtures/decision-csv.csv` holds the edge cases: commas, quotes, LF and CRLF inside cells,
every formula prefix, cells that start with `'`, non-ASCII and decomposed text, padded text and empty
cells. `tests/test_decision_csv.py` checks the file's sha256, reads the file, and writes it back
byte for byte with `veriglot.csvio`.

Sensebank keeps the same file at the same path. **The two files must stay byte-identical.** To change
the contract, change both fixtures, both hashes and both pages in the same change.
