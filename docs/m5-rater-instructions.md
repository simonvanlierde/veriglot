# Rater instructions: real errors in UI translations

You get one sheet per language, `sheet-<locale>.csv`, of about 100 user-interface strings from
one web app for researchers. Each row holds the English source and its translation. Some
translations have errors; the sheet does not say how many or which rows anyone suspected,
and the row order is random. Rate every row on your own: do not compare answers with another rater, and
do not ask a translation tool or a chatbot.

Open the file as UTF-8 CSV with comma as the separator: LibreOffice Calc or Google Sheets
ask when you open it; in Excel use Data > From Text/CSV, as a double-click can put each row in
one cell. Save it as CSV (in Excel: "CSV UTF-8") under a new name, such as
`sheet-nl-<your initials>.csv`. Change only the last five columns. Plan on about an hour per
sheet.

## What to look at

- `source` is the English string, `target` its translation. `key` is the string's name in
  the code and is a hint to where it appears (`err...` is an error message, `a11y...` a
  screen-reader label, `tab...` a tab name).
- Text in braces, such as `{name}` or `{count, plural, one {# article} other {# articles}}`,
  is filled in by the app. Words inside the inner braces are translated; the rest (`count`,
  `plural`, `one`, `other`) stays as it is. Tags such as `<link>...</link>` wrap a link.
- Judge the string as a user would see it in the app. A literal translation that reads
  well is fine. A word you would have chosen differently is not an error unless it is
  wrong, unclear or breaks a rule below.
- Rules for the whole app: the same term for the same thing on every row of the sheet, and
  the formal form of address (`u` in Dutch, `Sie` in German, `vous` in French). A string
  that breaks either is an error.
- `context`, when filled, is a note for translators on where the string appears.

## Columns to fill

| Column | What to write |
|---|---|
| `real_error` | `yes` if the translation has at least one error, `no` if it has none. Leave it empty only if you cannot judge the row; say why in `comment`. |
| `category` | For `yes`: the category of the most serious error, from the list below. Empty for `no`. |
| `severity` | For `yes`: `minor`, `major` or `critical`, as below. Empty for `no`. |
| `span` | Optional: the erroneous words, copied exactly from `target`. For an omission, the words next to the gap. |
| `comment` | Optional: what is wrong, or a better translation. Required when you leave `real_error` empty. |

## Categories

| Category | The translation... |
|---|---|
| `accuracy/mistranslation` | says something different from the source |
| `accuracy/omission` | leaves out content the user needs |
| `accuracy/addition` | adds content that is not in the source |
| `accuracy/untranslated` | leaves English words that should be translated (product names and standard terms such as "ORCID iD" stay) |
| `fluency/grammar` | has a grammar error: agreement, word order, a wrong form |
| `fluency/spelling` | has a spelling error, including spelling that is out of date |
| `fluency/punctuation` | has wrong or missing punctuation, or punctuation the language does not use |
| `terminology` | uses a term other than the usual one in this language, or another term than other rows use for the same thing |
| `style/register` | uses the informal form of address, or a tone that does not fit an app |
| `style/awkward` | is correct but so unnatural that a user would stumble over it |
| `locale-convention` | gets a date, number, quotation mark or capitalisation convention wrong for the language |
| `other` | has an error none of these fit; describe it in `comment` |

## Severity

- `critical`: the user cannot understand the string, or it misleads them into a wrong action.
- `major`: the meaning is clear, but the error is plain to see and makes the app look broken or careless.
- `minor`: a real error that does not get in the way of the user.

Send the saved file back. Do not edit the `row`, `locale`, `key`, `source` or `target`
columns: the scorer checks that each row still names the same string.
