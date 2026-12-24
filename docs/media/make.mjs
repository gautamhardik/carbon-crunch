/** Draws the still graphics of the README. Run: node docs/media/make.mjs (needs playwright-core and Chrome). */
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";

const here = path.dirname(fileURLToPath(import.meta.url)), root = path.join(here, "../..");
const { chromium } = await import(process.env.PLAYWRIGHT ? pathToFileURL(process.env.PLAYWRIGHT).href : "playwright-core");
const report = JSON.parse(fs.readFileSync(path.join(root, "evaluation/sealed_test_run_3.json"), "utf8")).splits.test_c;
// Version 1 on the same 30 receipts: archive/score_v1.py, result E11 in docs/PROJECT_CHRONICLE.md.
const before = { total: 12, date: 10, store: 5 };
const rows = Object.keys(before).map((k) => [k[0].toUpperCase() + k.slice(1), before[k], report[k].correct]);
const assets = path.join(root, "src/receipt_reader/static/assets"), files = fs.readdirSync(assets);
const font = (start) => pathToFileURL(path.join(assets, files.find((f) => f.startsWith(start)))).href;
const html = fs.readFileSync(path.join(here, "cards.html"), "utf8")
  .replace("DISPLAY_FONT", font("bricolage-grotesque-latin-standard")).replace("PRINTED_FONT", font("martian-mono-latin-wdth")).replace("ROWS", JSON.stringify(rows));
const temporary = path.join(here, ".cards.html"); fs.writeFileSync(temporary, html);
const browser = await chromium.launch({ executablePath: process.env.CHROME ?? "C:/Program Files/Google/Chrome/Application/chrome.exe" });
try {
  const page = await browser.newPage({ viewport: { width: 1000, height: 1100 }, deviceScaleFactor: 2 });
  await page.goto(pathToFileURL(temporary).href); await page.evaluate(() => document.fonts.ready); await page.waitForTimeout(300);
  for (const [id, name] of [["chart", "accuracy"], ["how", "how"], ["button", "open"]]) await page.locator(`#${id}`).screenshot({ path: path.join(here, `${name}.png`), omitBackground: true });
} finally { await browser.close(); fs.unlinkSync(temporary); }
console.log(JSON.stringify(rows));
