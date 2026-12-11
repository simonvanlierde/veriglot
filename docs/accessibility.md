# Accessibility statement

`veriglot review` serves a local web page for reviewing translation findings. This
statement covers that page. The command line has no graphical interface.

## What is in place

- Every control has a visible label or text; the shortcuts are also announced
  (`aria-keyshortcuts`) and listed on the page under "Keys and markers".
- Everything works with the keyboard alone: Tab moves through the filters, the list (one
  tab stop, arrow keys or j/k inside), the decision buttons and the edit field.
- Focus is outlined in all controls, in light and dark colour schemes.
- Results of a save and the counters sit in polite live regions, which change only when
  their text does, so moving through the list is not announced again and again.
- With nothing decided, Save and Preview are marked disabled (`aria-disabled`) and point to a
  visible reason, so they stay in the tab order and keep focus after a save.
- A clean catalog, and a filter that matches nothing, say so in the list.
- Messages and errors show in one line under the page header. Errors are bold, in the
  error colour, and the text says what failed.
- Leaving the page with unsaved decisions asks for confirmation.
- The layout reflows to one column on narrow screens, where picking a finding scrolls its
  detail into view. On touch screens, controls are at
  least 44 pixels high.

## What was tested

- axe-core 4 through `@axe-core/playwright` (WCAG 2.0, 2.1 and 2.2 A and AA rules plus
  best practices) on the list, with the edit field open, at 390 pixels wide, after a save,
  with imported model findings and on a clean catalog, in light and dark colour schemes:
  0 violations on the 10-finding test catalog.
- A Playwright run that filters, resets the filters, accepts an edit by keyboard and saves,
  imports a `review-model` CSV, and checks that a failed load shows as an error, that a list
  row keeps a visible focus ring, and that Tab runs from the search field to Reset filters
  to the list.
- `scripts/browser-check.sh` runs both. The `review page` workflow runs it on every pull
  request that changes the package, the script, the fixtures or the dependencies.

## Known limits

- Not tested with a screen reader. Whitespace markers (middle dot, return arrow, tab
  arrow) may be read as symbols.
- axe finds only part of the possible problems; no manual WCAG audit has been done.
- Rows in the list are buttons, not a grid: no column sorting.
- Text zoom to 200% was not checked beyond the responsive layout.

## Report a problem

Open an issue at <https://github.com/simonvanlierde/veriglot/issues> with the browser, what you
did and what happened.
