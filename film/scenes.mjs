/** The film, scene by scene. Run: node scenes.mjs [scene ...] */
import { film } from "./rig.mjs";

const YELLOW = "#f3ff3d", INK = "#12143a", RED = "#e23314", WHITE = "#fbfbf8", BLUE = "#1f35d1";
const status = (s) => document.getElementById("status").textContent.startsWith(s);

/** Runs a sample to the end off camera and files it. */
async function fileQuietly(f, i) {
  await f.sample(i); await f.skipUntil(() => !document.getElementById("slip").hidden);
  await f.page.evaluate(() => document.getElementById("keep").click()); await f.skip(2600);
  await f.page.evaluate(() => document.querySelector('[data-place="home"]').click()); await f.skip(1600);
}

const scenes = {
  /** One crumpled receipt, and the chore it stands for. */
  async s01_problem(f) {
    await f.do("hide", "header, nav, #home, #status"); await f.do("hideCursor"); await f.skip(2500);
    await f.do("cam", 2.7, 560, 900, 0, -3); await f.do("cover", "", INK, INK, 0, true); f.roll();
    await f.wait(350); await f.do("reveal", 900); await f.do("cam", 2.1, 700, 880, 7000, 1.5);
    f.say("open_1", 250); await f.wait(900); await f.do("cap", "a", "That crumpled receipt.", { left: "130px", top: "120px", fontSize: "158px" }, 200, "hl"); await f.spoken(180);
    await f.do("uncap", "a"); await f.wait(330);
    f.say("open_2"); await f.do("type", "b", "KOPI TIGA SDN~~~SUDUT 36.54~~45", { left: "130px", top: "130px" }, 66, "slipcard form");
    await f.spoken(560); await f.do("cover", "", YELLOW, INK, 300); await f.wait(320);
  },

  /** The app's own opening, then the front page. */
  async s02_name(f) {
    await f.do("cover", "", YELLOW, INK, 0, true); f.roll(); await f.do("reveal", 420); await f.do("move", 2050, 900, 1);
    await f.wait(1700); f.mark("name"); f.say("name", 420); f.rate(0.7); await f.wait(1650); f.rate(1);
    await f.until(() => document.body.classList.contains("open")); f.mark("beat"); await f.wait(1500);
    f.say("home_1"); await f.do("move", 1500, 860, 500); await f.wait(500);
    f.mark("kick"); await f.do("move", 420, 830, 420, "line"); await f.wait(420); await f.do("move", 700, 330, 700); await f.wait(700); await f.do("move", 1300, 200, 500); await f.wait(500); await f.spoken(500);
  },
  /** Reading and proving, the heart of it. */
  async s03_prove(f) {
    await f.skip(2600); await f.do("cam", 1.06, 960, 540, 0); await f.do("move", 1400, 420, 1); f.roll(); await f.do("cam", 1, 960, 540, 1500); await f.wait(200);
    await f.do("move", 330, 830, 650); await f.wait(760); await f.do("press"); await f.wait(90); await f.sample(0);
    f.say("read_1", 250); f.mark("open"); await f.do("move", 1620, 900, 900);
    await f.until(() => document.getElementById("status").textContent.includes("pieces")); await f.do("cam", 1.14, 960, 480, 1100, -2); f.rate(0.8); await f.wait(1700); await f.do("cam", 1, 960, 540, 1100); f.rate(1);
    await f.until(status, "The shop"); f.mark("shop"); f.say("mark_shop", 150); await f.until(status, "The day"); f.say("mark_day", 150); await f.until(status, "The total"); f.say("mark_total", 150); f.mark("total");
    await f.wait(620); f.rate(0.3); f.say("prove_1", 420); await f.wait(1500); f.rate(0.62);
    await f.until(status, "Payment"); await f.spoken(0); f.say("prove_2"); await f.do("cam", 1.22, 900, 620, 1500);
    const eq = (id, left, y) => f.do("cap", id, left, { left: "110px", top: y + "px" }, 90, "eq"), sum = (id, y) => f.do("cap", id, "= 36.45", { left: "110px", top: y + "px", fontSize: "74px" }, 60, "eq hl");
    await eq("e1", "50.00 \u2212 13.55", 210); await f.wait(420); await sum("r1", 284);
    await f.until(status, "Subtotal"); await eq("e2", "34.40 + 2.06 \u2212 0.01", 440); await f.wait(420); await sum("r2", 514);
    await f.until(status, "Line"); f.rate(0.75); await eq("e3", "4 items + tax", 670); await f.wait(420); await sum("r3", 744); await f.spoken(150); f.say("prove_3");
    await f.wait(900); await f.do("cam", 1, 960, 540, 900); f.rate(1); for (const id of ["e1", "r1", "e2", "r2", "e3", "r3"]) await f.do("uncap", id);
    await f.slip(); f.mark("stamp"); await f.spoken(60); f.say("stamp_1"); await f.spoken(500);
    await f.do("cam", 1.55, 1500, 620, 900); await f.wait(1750); await f.do("cam", 1, 960, 540, 800); await f.wait(300);
    f.say("file_1", 200); await f.click("#keep", 750); await f.wait(2100); await f.do("cam", 1.2, 600, 660, 900, -2); await f.wait(900); await f.do("cover", "Now, real ones.", YELLOW, INK, 380); await f.wait(420);
  },
  /** Real receipts from the data folder, chosen and uploaded through the app's own file input. */
  async s03r_real(f) {
    const files = ["X51005361950.jpg", "X51005268408.jpg", "X51005453802.jpg"], shown = [files[0], "X51005568881.jpg", files[1], files[2]];
    await f.skip(2600); await f.do("cover", "Now, real ones.", YELLOW, INK, 0, true); await f.do("move", 1500, 900, 1); f.roll(); f.say("real_1", 120); await f.wait(780); await f.do("reveal"); await f.wait(350);
    await f.cursor("label[for=file]", 750); await f.do("press"); f.mark("choose"); await f.wait(180); await f.do("picker", shown); await f.wait(900);
    for (const [k, i] of [0, 2, 3].entries()) { await f.cursor(`#film .picker figure:nth-of-type(${i + 1})`, 480, 0.5, 0.55); await f.do("press"); await f.do("pick", i, k + 1); f.mark("pick" + k); await f.wait(200); }
    await f.cursor("#film .picker button", 520); await f.do("press"); await f.wait(140); await f.do("closePicker"); f.mark("upload"); await f.upload(files);
    await f.do("move", 1700, 960, 900); await f.do("cam", 1.4, 960, 860, 700); await f.wait(1300); await f.do("cam", 1, 960, 540, 700); f.rate(1.5);
    await f.until(status, "The shop"); f.say("real_2"); f.rate(1.15); await f.slip(); f.rate(1); f.mark("stamp1"); await f.spoken(100); await f.do("cam", 1.42, 1500, 500, 800); await f.wait(1000);
    await f.click("#items-box summary", 500); await f.wait(1500); await f.do("cam", 1, 960, 540, 600); await f.wait(300); await f.page.evaluate(() => (document.getElementById("slip").scrollTop = 999)); await f.wait(200); await f.click("#keep", 450);
    f.rate(1.25); await f.until(() => document.body.dataset.place === "read"); f.rate(2.4); await f.do("move", 1700, 960, 700); await f.until(status, "38"); f.rate(0.9); f.say("real_3"); await f.do("cam", 1.9, 960, 470, 700); await f.wait(1700); await f.do("cam", 1, 960, 540, 700); f.rate(2.6); await f.slip(); f.rate(1); f.mark("stamp2"); await f.spoken(0); await f.do("cam", 1.42, 1500, 540, 700); await f.wait(2500); await f.do("cam", 1, 960, 540, 600); await f.wait(200); await f.page.evaluate(() => (document.getElementById("slip").scrollTop = 999)); await f.wait(200); await f.click("#keep", 450);
    f.rate(1.4); await f.until(() => document.body.dataset.place === "read"); f.rate(3.2); await f.do("move", 1700, 960, 700); await f.slip(); f.rate(1); f.mark("stamp3"); await f.wait(900); await f.do("cam", 1.45, 1500, 540, 600); await f.wait(1300); await f.do("cam", 1, 960, 540, 500); await f.wait(200); await f.page.evaluate(() => (document.getElementById("slip").scrollTop = 999)); await f.wait(150); await f.click("#keep", 400);
    f.say("real_4", 500); await f.wait(1500); await f.do("cam", 1.3, 1300, 560, 1100); await f.spoken(700); await f.do("cover", "Two totals?", RED, "#fff", 380); await f.wait(420);
  },
  async s04_tip(f) {
    await f.skip(2600); await f.sample(1); await f.skipUntil(status, "The shop"); await f.do("cover", "Two totals?", RED, "#fff", 0, true); f.roll();
    f.say("tip_1", 80); await f.wait(780); await f.do("reveal"); f.rate(1.35); await f.do("move", 1700, 950, 1);
    await f.until(status, "Payment"); f.rate(0.9); await f.do("cam", 1.45, 1010, 690, 1000); await f.until(status, "Subtotal"); await f.do("cam", 1, 960, 540, 900); f.rate(1.5); await f.slip(); f.rate(1); f.mark("stamp"); await f.spoken(350); await f.do("cam", 1.5, 1500, 540, 800); await f.wait(1500);
    await f.do("cover", "Wrong way up?", YELLOW, INK, 380); await f.wait(420);
  },
  async s05_turn(f) {
    await f.skip(2600); await f.sample(2); await f.skip(1300); await f.do("cover", "Wrong way up?", YELLOW, INK, 0, true); f.roll(); await f.do("move", 1700, 950, 1);
    f.say("turn_1", 60); await f.wait(700); await f.do("reveal"); await f.until(status, "The page was"); f.mark("turn"); await f.do("cam", 1.12, 960, 500, 900, 3); await f.wait(1150); await f.do("cam", 1, 960, 540, 700); f.rate(2.2); await f.slip(); f.rate(1); f.mark("stamp"); await f.wait(900);
    await f.do("cover", "Not sure?", INK, "#fff", 380); await f.wait(420);
  },
  /** What it does when the paper does not add up to one answer. */
  async s06_doubt(f) {
    await f.skip(2600); await f.sample(3); await f.skipUntil(status, "The total"); await f.do("cover", "Not sure?", INK, "#fff", 0, true); f.roll(); await f.do("move", 1700, 960, 1);
    f.say("doubt_1", 100); await f.wait(1050); await f.do("reveal"); f.rate(1.1); await f.slip(); f.mark("stamp1"); await f.spoken(0); f.rate(1);
    f.say("doubt_2"); await f.do("cam", 1.6, 1500, 400, 800); await f.spoken(500); await f.do("cam", 1, 960, 540, 600);
    await f.page.evaluate(() => document.getElementById("crunch").click()); await f.wait(900); await f.do("cover", "", RED, "#fff", 260); await f.wait(300);
    await f.skipUntil(() => document.body.dataset.place === "home"); await f.sample(4); await f.skipUntil(status, "Line"); await f.do("reveal", 380);
    f.rate(1.3); f.say("doubt_3", 250); await f.slip(); f.rate(1); f.mark("stamp2"); await f.spoken(350);
    f.say("toss_1"); await f.click("#crunch", 700); await f.wait(1250); await f.do("cover", "", YELLOW, INK, 260); await f.wait(300);
    await f.skipUntil(() => document.body.dataset.place === "home"); await f.sample(5); await f.skipUntil(status, "Line"); await f.do("reveal", 380);
    f.rate(1.5); await f.wait(300); f.say("doubt_4"); await f.slip(); f.rate(1); f.mark("stamp3"); await f.do("cam", 1.5, 1500, 540, 900); await f.wait(950);
    await f.click("[name=currency]", 550); for (const v of ["E", "EU", "EUR"]) { await f.page.evaluate((v) => (document.querySelector("[name=currency]").value = v), v); f.mark("key" + v); await f.wait(150); }
    await f.spoken(100); await f.do("cam", 1, 960, 540, 700); await f.wait(350); await f.page.evaluate(() => (document.getElementById("slip").scrollTop = 999)); await f.wait(350); await f.click("#keep", 550); await f.wait(1900); await f.do("cover", "A whole pile?", YELLOW, INK, 380); await f.wait(420);
  },
  /** Several at once: a new one, one it has seen, and one that is not a picture. */
  async s07_pile(f) {
    await f.skip(2600); await fileQuietly(f, 0); await f.do("cover", "A whole pile?", YELLOW, INK, 0, true); await f.do("move", 2300, 500, 1); f.roll();
    f.say("pile_1", 80); await f.wait(600); await f.do("hand", ["/samples/paper-moon.jpg", "/samples/kopi-tiga.jpg", "notes.pdf"]); await f.do("reveal"); await f.wait(200);
    await f.do("move", 1000, 560, 1100); await f.wait(420); await f.page.evaluate(() => dispatchEvent(new DragEvent("dragenter", { cancelable: true }))); f.mark("drag"); await f.wait(900);
    await f.page.evaluate(async () => {
      const box = new DataTransfer();
      for (const name of ["paper-moon.jpg", "kopi-tiga.jpg"]) box.items.add(new File([await (await fetch(`/samples/${name}`)).blob()], name, { type: "image/jpeg" }));
      box.items.add(new File(["shopping list"], "notes.pdf", { type: "application/pdf" }));
      window.__pile = box;
    });
    await f.do("letGo"); await f.page.evaluate(() => dispatchEvent(new DragEvent("drop", { dataTransfer: window.__pile, cancelable: true }))); await f.page.waitForTimeout(400); f.mark("drop");
    await f.do("cam", 1.5, 960, 860, 700); await f.wait(1300); await f.do("cam", 1, 960, 540, 600); f.rate(3); await f.do("move", 1700, 950, 700); await f.slip(); f.rate(1); f.mark("stamp"); await f.wait(450);
    await f.click("#keep", 400); f.rate(1.3); await f.until(() => document.body.dataset.place === "read"); f.rate(3.6); await f.slip(); f.rate(1); f.mark("twin");
    f.say("pile_2", 100); await f.do("cam", 1.6, 1500, 380, 700); await f.spoken(500); await f.do("cam", 1, 960, 540, 500); await f.wait(200); await f.click("#crunch", 450); f.rate(1.4);
    await f.until(status, "That file"); f.rate(1); f.mark("bad"); f.say("pile_3"); await f.do("cam", 1.7, 960, 880, 700); await f.spoken(450); await f.do("cam", 1, 960, 540, 600); await f.wait(200);
    await f.click('[data-place="spike"]', 500); await f.wait(900); f.say("pile_4"); await f.click("#filed li button", 650); f.mark("remove"); await f.spoken(500); await f.wait(500);
    await f.do("cover", "Print it.", WHITE, BLUE, 380); await f.wait(420);
  },
  async s08_report(f) {
    await f.skip(2600); for (const i of [0, 1, 2]) await fileQuietly(f, i);
    await f.page.evaluate(() => document.querySelector('[data-place="spike"]').click()); await f.skip(2600); await f.do("cover", "Print it.", WHITE, BLUE, 0, true); f.roll(); await f.do("move", 1500, 700, 1); await f.wait(450); await f.do("reveal"); await f.wait(900);
    f.say("report_1"); await f.click('[data-place="till"]', 700); f.mark("print"); await f.wait(900); await f.do("cam", 1.35, 700, 560, 1300, -2); await f.wait(1900); await f.do("cam", 1, 960, 540, 800); await f.wait(820); await f.spoken(150);
    f.say("report_2"); await f.click("#csv", 700); await f.wait(200); await f.do("card", "csv", '<div class="term"></div>', { left: "90px", top: "690px", width: "1130px", tilt: -3 }, [0, 700, 10]);
    await f.do("lines", "csv", ["<i>date,store,currency,total</i>", "2026-11-14,KOPI TIGA SUDUT SDN BHD,<u>MYR,36.45</u>", "2026-11-21,PAPER MOON DINER LLC,<u>USD,29.36</u>", "2026-10-30,NUTS AND BOLTS HARDWARE LLC,<u>USD,29.73</u>"], 170);
    await f.cursor("#json", 450); await f.spoken(700); await f.do("cover", "Anywhere.", YELLOW, INK, 380); await f.wait(420);
  },
  async s09_everywhere(f) {
    await f.do("hide", "header, nav, #home, #status"); await f.do("bare"); await f.skip(2500);
    await f.do("phone", "/?phone", { left: "210px", top: "98px" }); await f.page.waitForTimeout(1500); await f.skip(200);
    const phone = f.page.frames().find((x) => x.url().includes("?phone")); for (let i = 0; i < 160; i++) { await phone.evaluate(() => window.__step(40, 0)); await f.page.waitForTimeout(6); }
    await f.do("cover", "Anywhere.", YELLOW, INK, 0, true); f.roll(); await f.do("move", 2050, 1000, 1); await f.wait(420); await f.do("reveal"); await f.wait(250); await f.do("phoneIn"); f.mark("phone"); f.say("every_1", 150);
    await phone.evaluate(() => document.querySelectorAll("#samples button")[0].click()); await f.wait(1350);
    await f.do("card", "cli", '<div class="term"></div>', { left: "760px", top: "150px", width: "1010px", tilt: 2.5 }, [1300, 0, 20]); f.mark("cli");
    await f.do("lines", "cli", ["<i>$ receipt-reader process ./receipts</i>", "[1/6] credit-note.jpg: REVIEW_REQUIRED, MYR 145.22", "[2/6] kopi-tiga.jpg: <u>SUCCESS, MYR 36.45</u>", "[3/6] paper-moon.jpg: <u>SUCCESS, USD 29.36</u>", "", "<i>$ curl -F file=@receipt.jpg localhost:8000/v1/receipts</i>", '{ "status": "SUCCESS",', '  "store_name": "KOPI TIGA SUDUT SDN BHD",', '  "total_amount": <u>36.45</u>, "currency": "MYR" }'], 190);
    await f.spoken(250); f.say("every_2"); await f.wait(200); await f.do("cap", "own", "On your own computer.", { left: "760px", top: "800px", fontSize: "88px" }, 130, "hl"); f.mark("own"); await f.spoken(1300);
    await f.do("leave", "cli", [1500, 0, 20], 520); await f.do("leave", "phone", [0, 1300, -20], 520); await f.do("uncap", "own"); await f.wait(560);
  },
  /** The honest scoreboard. */
  async s10_test(f) {
    await f.do("hide", "header, nav, #home, #status"); await f.do("hideCursor"); await f.do("bare"); await f.skip(2500); f.roll();
    f.say("test_1", 200); await f.do("score", { left: "110px", top: "270px" }); f.mark("grid"); await f.wait(1450);
    f.mark("ticks"); for (let i = 0; i < 30; i++) { await f.do("mark", i, i !== 23); await f.wait(50); }
    await f.do("count", "n", { left: "1385px", top: "240px", fontSize: "340px", letterSpacing: "-0.07em" }, 29, 700); await f.wait(250); await f.do("cap", "of", "of 30 totals right", { left: "1398px", top: "570px", fontSize: "56px", width: "480px" }, 90); f.mark("score");
    await f.do("note", "small", "Sealed test on 30 receipts it had never seen. Dates: 28 of 30. Store names: 22 of 30.", { left: "112px", top: "760px", width: "1760px" });
    await f.spoken(350); f.say("test_2"); await f.spoken(1500); await f.do("cover", "", BLUE, "#fff", 420); await f.wait(480);
  },
  async s11_end(f) {
    await f.do("hide", "header, nav, #home, #status"); await f.do("hideCursor"); f.roll(); await f.wait(1750); f.mark("name"); f.say("end_1", 420); f.rate(0.8); await f.wait(1250); f.rate(0.06);
    await f.do("cam", 1.08, 960, 560, 5000); await f.wait(400); f.say("end_2"); await f.wait(700); await f.do("cap", "tag", "See if it adds up.", { left: "0", width: "1920px", textAlign: "center", top: "880px", fontSize: "104px" }, 130, "hl"); f.mark("tag"); await f.spoken(2800); await f.do("cover", "", INK, INK, 700); await f.wait(1100);
  },
};
const withIntro = new Set(["s02_name", "s11_end"]);
const wanted = process.argv.slice(2);
for (const [name, direct] of Object.entries(scenes)) if (!wanted.length || wanted.some((w) => name.startsWith(w))) await film(name, direct, { intro: withIntro.has(name) });
