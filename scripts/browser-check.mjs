// Smoke test and axe scan for the review page. Run inside the Playwright image:
//   node scripts/browser-check.mjs <url-with-token> <screenshot.png>
// The catalogs sit next to the screenshot (nl/messages.po), so the script can change them
// the way an editor would while the page is open. Needs `playwright` and `@axe-core/playwright`.
import { readFileSync, writeFileSync } from "node:fs";
import { dirname } from "node:path";
import { chromium } from "playwright";
import AxeBuilder from "@axe-core/playwright";

const [url, shot] = process.argv.slice(2);
const dir = dirname(shot);
const nl = `${dir}/nl/messages.po`;
const browser = await chromium.launch();
const page = await (await browser.newContext({ acceptDownloads: true })).newPage();
await page.goto(url);
await page.waitForSelector("#list button");

let failures = 0;
const check = (name, ok, detail = "") => {
  console.log(`${ok ? "ok  " : "FAIL"} ${name}${ok ? "" : ` ${detail}`}`);
  if (!ok) failures += 1;
};
const axe = async (label) => {
  const { violations } = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa", "best-practice"]).analyze();
  console.log(`axe ${label}: ${violations.length} violations`);
  for (const v of violations) console.log(`  ${v.id} (${v.impact}): ${v.help} [${v.nodes.map((n) => n.target.join(" ")).join("; ")}]`);
  failures += violations.length;
};
const edit = (from, to) => writeFileSync(nl, readFileSync(nl, "utf8").replace(from, to));
const rows = () => page.locator("#list button");
const pick = async (text) => { await page.fill("#f-text", text); await rows().first().focus(); };
const finding = (id) => page.evaluate(async (want) => {
  const token = new URLSearchParams(location.hash.slice(1)).get("token");
  const data = await (await fetch("/api/findings", { headers: { "X-Veriglot-Token": token } })).json();
  return data.findings.find((f) => f.id === want);
}, id);
const counter = () => page.textContent("#counter");
// Save, then wait until the page has loaded the findings again: acting earlier decides on the old findings.
const saveAndReload = async () => {
  const reloaded = page.waitForResponse((r) => r.url().endsWith("/api/findings"));
  await page.click("#save");
  await reloaded;
  await page.waitForTimeout(100);
};

await axe("list");

// No decisions yet: Save and Preview are marked disabled, and say why.
const why = await page.evaluate(() => ["save", "preview"].map((id) => {
  const b = document.getElementById(id);
  const reason = document.getElementById(b.getAttribute("aria-describedby"));
  return b.getAttribute("aria-disabled") === "true" && !reason.hidden && reason.textContent.length > 0;
}));
check("save and preview are disabled with a reason at 0 decisions", why.every(Boolean), JSON.stringify(why));
await page.emulateMedia({ colorScheme: "dark" });
await axe("list, dark");
await page.emulateMedia({ colorScheme: "light" });

// A page that cannot load shows the failure as an error.
const broken = await page.context().newPage();
await broken.goto(url.replace(/token=[^&]+/, "token=wrong"));
await broken.waitForFunction(() => document.getElementById("message")?.textContent);
check("load failure is marked as an error", await broken.evaluate(() => document.getElementById("message").classList.contains("error")));
await broken.close();

// Moving through the list does not rewrite the live regions, so screen readers stay quiet.
await rows().first().focus();
const writes = await page.evaluate(async () => {
  let n = 0;
  const seen = new MutationObserver((m) => { n += m.length; });
  for (const id of ["shown", "counter"]) seen.observe(document.getElementById(id), { childList: true, characterData: true, subtree: true });
  document.activeElement.dispatchEvent(new KeyboardEvent("keydown", { key: "j", bubbles: true }));
  await new Promise((r) => setTimeout(r, 50));
  seen.disconnect();
  return n;
});
check("moving does not rewrite live regions", writes === 0, `${writes} writes`);

// The focus ring of a list row is drawn inside the scrolling list, where it cannot be clipped.
const ring = await page.evaluate(() => getComputedStyle(document.activeElement).outlineOffset);
check("list row focus ring sits inside the list", Number.parseFloat(ring) < 0, ring);
await page.keyboard.press("k");

// Filters.
const total = await rows().count();
await page.selectOption("#f-kind", "untranslated");
check("filter by kind", (await rows().count()) < total);
await page.fill("#f-text", "no such text");
const none = await page.textContent("#list .none");
check("no match says so", none?.includes("No finding matches"), none);
await page.getByRole("button", { name: "Reset filters" }).click();
await page.waitForFunction((n) => document.querySelectorAll("#list button").length === n, total);
check("reset filters clears every filter", await page.evaluate(() =>
  ["f-kind", "f-text", "f-locale", "f-severity", "f-origin"].every((id) => document.getElementById(id).value === "")));
await page.focus("#f-text");
const order = [];
for (let i = 0; i < 2; i += 1) {
  await page.keyboard.press("Tab");
  order.push(await page.evaluate(() => document.activeElement.textContent || document.activeElement.id));
}
check("Tab goes from search to Reset filters to the list", order[0] === "Reset filters" && order[1].includes("nl "), JSON.stringify(order));
await pick("cancel");
check("search", (await rows().count()) === 1);

// Enter in a field submits the filter form unless a handler cancels it (inline handlers are
// blocked by the CSP); a real submit would reload the page and lose the token.
const submitted = await page.evaluate(() => document.getElementById("filters").dispatchEvent(new Event("submit", { cancelable: true })));
check("filter form submit is cancelled", !submitted);

// Invisible format characters are marked.
await pick("bidiTest");
const shown = await page.locator("#detail-body pre").nth(1).textContent();
check("bidi control shown as U+202E", shown.includes("‹U+202E›"), JSON.stringify(shown));
const where = await page.locator("#detail-body dd").last().textContent();
check("context shows a short catalog path", where.startsWith("nl/messages.po:"), where);

// A decision changed while a save is in flight survives it.
await pick("cancel");
await page.keyboard.press("r");
await page.route("**/api/decisions", async (route) => { await new Promise((r) => setTimeout(r, 600)); await route.continue(); });
await page.click("#save");
await page.waitForTimeout(150);
await page.keyboard.press("e");
await page.waitForSelector("#results li");
await page.unroute("**/api/decisions");
check("decision changed during save is kept", (await counter()).startsWith("1 decided"), await counter());
// Escape leaves the edit field, so c clears the decision instead of typing a c.
await page.keyboard.press("Escape");
await page.keyboard.press("c");

// Stale save: the file changes under an open decision.
await pick("labelSeparator");
const before = await finding("nl:output.labelSeparator:whitespace");
await page.keyboard.press("e");
edit('msgid "output.labelSeparator"\nmsgstr ":"', 'msgid "output.labelSeparator"\nmsgstr ";"');
await saveAndReload();
await page.waitForFunction(() => document.querySelector("#results")?.textContent.includes("stale"));
const after = await finding("nl:output.labelSeparator:whitespace");
check("changed text is rejected as stale", after.fingerprint !== before.fingerprint);
const [download] = await Promise.all([page.waitForEvent("download"), page.click("#export")]);
const csv = readFileSync(await download.path(), "utf8");
const exported = csv.slice(csv.indexOf('"nl:output.labelSeparator:whitespace"')).match(/"([0-9a-f]{16})"/)?.[1];
check("export keeps the decision-time fingerprint", exported === before.fingerprint, `${exported} vs ${before.fingerprint}`);
await rows().first().focus();
await page.keyboard.press("e");
await saveAndReload();
await page.waitForFunction(() => document.querySelector("#message")?.textContent.startsWith("Saved"), null, { timeout: 5000 }).catch(() => {});
const retried = await page.textContent("#results");
check("deciding again after a reload uses the current fingerprint", retried.includes("applied") && !retried.includes("stale"), retried);

// A decision whose finding disappears is dropped, with a note.
await pick("bidiTest");
await page.keyboard.press("e");
edit(/msgstr "Hallo\u202e x "/u, 'msgstr "Hallo"');
await saveAndReload();
await page.waitForFunction(() => document.querySelector("#message")?.textContent.includes("Saved") || document.querySelector("#message")?.textContent.includes("Nothing"));
await page.waitForTimeout(300);
check("decision on a vanished finding is dropped", (await counter()).startsWith("0 decided"), await counter());
check("drop is reported", (await page.textContent("#message")).includes("dropped"), await page.textContent("#message"));

// Wide screens: source, translation and proposed sit side by side.
await pick("normsPosition");
const tops = await page.locator("#detail-body pre").evaluateAll((pres) => pres.map((p) => p.getBoundingClientRect().top));
check("texts side by side on a wide screen", tops.length === 3 && new Set(tops).size === 1, JSON.stringify(tops));

// A key the target lacks: Edit starts from the source, selected, and saving adds the entry.
await pick("stepContributors");
await page.keyboard.press("e");
const start = await page.evaluate(() => { const a = document.getElementById("edited"); return a.value.slice(a.selectionStart, a.selectionEnd); });
check("edit on a missing entry starts from the selected source", start === "Contributors", JSON.stringify(start));
check("unsaved changes are marked", await page.evaluate(() => document.getElementById("counter").classList.contains("dirty")));
check("save no longer describes itself as having nothing to save", await page.evaluate(() => !document.getElementById("save").hasAttribute("aria-describedby")));
await page.keyboard.type("Bijdragers");
await saveAndReload();
// The message of the previous save is still shown, so wait for this row's outcome.
await page.waitForFunction(() => document.querySelector("#results")?.textContent.includes("stepContributors"));
const inserted = (await page.textContent("#message")).includes("1 applied") && readFileSync(nl, "utf8").includes('msgid "stepContributors"\nmsgstr "Bijdragers"\n');
check("saving an edit on a missing entry adds it to the catalog", inserted, await page.textContent("#results"));

// Phones: picking a finding scrolls its detail, which sits below the list, into view.
await page.setViewportSize({ width: 390, height: 844 });
await page.fill("#f-text", "");
await rows().last().click();
const top = await page.evaluate(() => document.getElementById("detail").getBoundingClientRect().top);
check("picking on a phone shows the detail", top >= 0 && top < 844 / 3, `detail top ${top}`);
await axe("phone");
await page.emulateMedia({ colorScheme: "dark" });
await axe("phone, dark");
await page.emulateMedia({ colorScheme: "light" });
await page.setViewportSize({ width: 1280, height: 720 });

// Main flow: edit one finding by keyboard and save.
await pick("cancel");
await page.keyboard.press("e");
await axe("edit open");
await page.fill("#edited", "Annuleren");
await page.screenshot({ path: shot, fullPage: true });
await saveAndReload();
await page.waitForFunction(() => document.querySelector("#message")?.textContent.startsWith("Saved"));
const message = await page.textContent("#message");
const results = await page.locator("#results li").allTextContents();
console.log(`message: ${message}`);
console.log(`outcome: ${results.join(" | ")}`);
check("save applies the edit", message.includes("1 applied") && results.some((r) => r.includes("applied")));
await axe("after save");

// A review-model CSV adds the model's findings beside the checks' findings, labelled by source.
await page.getByRole("button", { name: "Reset filters" }).click();
await page.waitForTimeout(50);
const checks = await rows().count();
await page.setInputFiles("#import", `${dir}/review-model.csv`);
await page.waitForFunction(() => document.querySelector("#message")?.textContent.includes("model finding"));
const imported = await page.textContent("#message");
check("import reports model findings", imported.includes("3 model findings") && imported.includes("1 model finding marked stale"), imported);
check("model findings are listed with the checks", (await rows().count()) === checks + 3, `${await rows().count()} rows`);
const originOptions = await page.locator("#f-origin option").allTextContents();
check("Found by options match the list labels", JSON.stringify(originOptions) === JSON.stringify(["All", "Check", "Model"]), JSON.stringify(originOptions));
await page.selectOption("#f-origin", "model");
const labels = await page.locator("#list .origin").allTextContents();
check("model findings are labelled", labels.length === 3 && labels.every((l) => l.startsWith("Model")) && labels.some((l) => l.includes("stale")), JSON.stringify(labels));
await rows().first().focus();
const found = await page.locator("#detail-body dd").nth(4).textContent();
check("detail says a model found it", found.startsWith("Model review"), found);
await axe("model findings");
for (const [name, width] of [["desktop", 1280], ["phone", 390]]) {
  await page.setViewportSize({ width, height: width === 390 ? 844 : 720 });
  await page.screenshot({ path: `${dir}/model-${name}.png`, fullPage: true });
  const wide = await page.evaluate(() => document.documentElement.scrollWidth);
  check(`no sideways scroll at ${width} px`, wide <= width, `${wide} px`);
}
await page.setViewportSize({ width: 1280, height: 720 });

// A clean catalog says it passes instead of showing an empty list.
const clean = await page.context().newPage();
await clean.route("**/api/findings", (route) => route.fulfill({ json: { schema_version: 1, errors: [], locales: ["nl"], read_only: [], findings: [] } }));
await clean.goto(url);
await clean.waitForSelector("#list .none");
const passed = await clean.textContent("#list .none");
check("clean catalog says it passes", passed.includes("pass every check"), passed);
const cleanAxe = await new AxeBuilder({ page: clean }).withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa", "best-practice"]).analyze();
console.log(`axe clean catalog: ${cleanAxe.violations.length} violations`);
failures += cleanAxe.violations.length;
for (const [name, width] of [["desktop", 1280], ["phone", 390]]) {
  await clean.setViewportSize({ width, height: width === 390 ? 844 : 720 });
  await clean.screenshot({ path: `${dir}/clean-${name}.png`, fullPage: true });
}
await clean.close();
console.log(failures === 0 ? "smoke: PASS" : `smoke: FAIL (${failures})`);
await browser.close();
process.exit(failures === 0 ? 0 : 1);
