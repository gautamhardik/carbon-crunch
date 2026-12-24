import "@fontsource-variable/bricolage-grotesque/standard.css";
import "@fontsource-variable/martian-mono/wdth.css";
import "./style.css";
import * as THREE from "three";
import brand from "../../src/receipt_reader/brand.json";
import { ReadError, readReceipt, setKey, type Mark, type Receipt } from "./api";
import { Threads, Words } from "./evidence";
import * as ledger from "./ledger";
import { intro, Kick, letters, mark } from "./logo";
import { HIGHLIGHT, Paper, RED, STAMP_AT } from "./paper";
import { Confetti, painted, ribbon, Spike, Stamp, Till } from "./props";
import { shrink } from "./shrink";
import { play, toggleSound } from "./sound";
import { animate, calm, ease, mix, wait } from "./tween";
import { FLOOR, World, type Place } from "./world";

const $ = <T extends HTMLElement = HTMLElement>(id: string) => document.getElementById(id) as T;
const GREEN = "#0b7d4c";

const SAMPLES = [
  { file: "kopi-tiga", label: "Coffee shop", note: "Everything adds up" },
  { file: "paper-moon", label: "Diner with a tip", note: "Two totals, one right" },
  { file: "upside-down", label: "Upside-down photo", note: "It turns the page" },
  { file: "two-currencies", label: "Airport shop", note: "Ringgit or dollars?" },
  { file: "credit-note", label: "Credit note", note: "Not a purchase" },
  { file: "which-day", label: "Unclear date", note: "3 April or 4 March?" },
];

interface Active {
  paper: Paper;
  receipt?: Receipt;
  threads?: Threads;
  marks: { box: Mark["box"]; color: string; t: number }[];
}

let world: World | undefined;
let stamp: Stamp;
let spike: Spike;
let till: Till;
let confetti: Confetti;
let active: Active | undefined;
let place: Place = "home";
let busy = false;
const queue: { blob: Blob; name: string; from?: THREE.Vector3 }[] = [];
const piled: { id: string; paper: Paper }[] = [];
const balls: { paper: Paper; tag: HTMLElement; button: HTMLButtonElement; spin: number; away: number; kick: Kick; rest: number }[] = [];
let printed: THREE.Mesh | undefined;
const lastHand = new THREE.Vector3();
const rings: THREE.Mesh[] = [];

/* ---------------------------------------------------------------- text and panels */

const say = (text: string) => void ($("status").textContent = text);

function item(list: HTMLElement, text: string, className = ""): HTMLLIElement {
  const li = document.createElement("li");
  li.textContent = text; // receipt text is untrusted, so it is never used as HTML
  li.className = className;
  list.append(li);
  return li;
}

const sentence = (text: string) => text.charAt(0).toUpperCase() + text.slice(1) + ".";

function field(name: string): HTMLInputElement {
  return $<HTMLFormElement>("fields").elements.namedItem(name) as HTMLInputElement;
}

function showSlip(receipt: Receipt): void {
  const twin = ledger.findDuplicate(receipt.source_sha256);
  const review = receipt.review_required || Boolean(twin);
  $("slip").classList.toggle("review", review);
  $("verdict").textContent = review ? "Please check this one" : "It adds up";
  $("reasons").replaceChildren();
  if (twin) item($("reasons"), "You already filed this exact picture.");
  receipt.review_reasons.forEach((reason) => item($("reasons"), sentence(reason)));

  const values: [string, string, boolean][] = [
    ["store", receipt.store_name.value ?? "", receipt.store_name.review_required],
    ["date", receipt.date.value ?? "", receipt.date.review_required],
    ["currency", receipt.currency ?? "", receipt.currency === null],
    ["total", receipt.total_amount.value?.toFixed(2) ?? "", receipt.total_amount.review_required],
  ];
  for (const [name, value, unsure] of values) {
    const input = field(name);
    input.value = input.defaultValue = value;
    input.classList.toggle("unsure", unsure);
  }
  const count = receipt.items.length;
  $("items-box").hidden = count === 0;
  $("items-box").querySelector("summary")!.textContent = `${count} ${count === 1 ? "item" : "items"}`;
  $("items").replaceChildren();
  for (const line of receipt.items) {
    const row = item($("items"), line.name, line.review_required ? "unsure" : "");
    const price = document.createElement("b");
    price.textContent = line.price.toFixed(2);
    row.append(price);
  }
  const proofs = receipt.layout?.proofs ?? [];
  $("proof-box").hidden = proofs.length === 0;
  $("proofs").replaceChildren();
  proofs.forEach((p) => item($("proofs"), sentence(p.text), p.agrees ? "yes" : "no"));
  $("form-error").textContent = "";
  $("keep").textContent = review ? "Checked, file it" : "File it";
  $("slip").hidden = false;
}

function refresh(): void {
  const count = ledger.filed.length;
  $("count").textContent = String(count);
  $("spike-note").textContent = count
    ? "Every receipt you filed in this visit. Closing the page clears them, so save your report first."
    : "Nothing here yet. Read a receipt and file it, and it lands on this spike.";
  $("filed").replaceChildren();
  for (const entry of [...ledger.filed].reverse()) {
    const li = item($("filed"), "");
    const name = document.createElement("span");
    name.textContent = entry.store;
    const sum = document.createElement("b");
    sum.textContent = `${entry.currency} ${ledger.money(entry.cents)}`;
    const drop = document.createElement("button");
    drop.type = "button";
    drop.textContent = "Remove";
    drop.setAttribute("aria-label", `Remove ${entry.store}, ${entry.currency} ${ledger.money(entry.cents)}`);
    drop.onclick = () => void removeFiled(entry.id);
    const day = document.createElement("small");
    day.textContent = entry.date + (entry.checked ? ", checked by you" : "");
    li.append(name, sum, day, drop);
  }
  $("totals").replaceChildren();
  for (const total of ledger.totals()) {
    const big = document.createElement("p");
    big.className = "big";
    big.textContent = `${total.currency} ${ledger.money(total.cents)}`;
    big.dataset.cents = String(total.cents);
    big.dataset.currency = total.currency;
    $("totals").append(big);
  }
  $("report-note").textContent = count
    ? `${count} ${count === 1 ? "receipt" : "receipts"}. Currencies are kept apart, never added together.`
    : "File a receipt first, then come back and it prints here.";
  for (const id of ["csv", "json"]) $<HTMLButtonElement>(id).disabled = count === 0;
}

/* ---------------------------------------------------------------- moving around */

/** Marks the current place in the menu and on the page. */
function showPlace(): void {
  document.querySelectorAll<HTMLElement>("nav [data-place]").forEach((b) => {
    const here = b.dataset.place === (place === "read" ? "home" : place);
    b.toggleAttribute("aria-current", here);
    if (here) b.setAttribute("aria-current", "true");
  });
  document.body.dataset.place = place;
}

function go(next: Place): void {
  const target = next === "home" && active ? "read" : next;
  if (target !== place) play("whoosh");
  place = target;
  const slip = place === "read" && Boolean(active?.receipt) && !busy;
  $("home").hidden = place !== "home";
  $("slip").hidden = !slip;
  $("spike-panel").hidden = place !== "spike";
  $("report-panel").hidden = place !== "till";
  showPlace();
  world?.go(place, slip || place === "spike" || place === "till");
  if (place === "till") void printReport();
}

/* ---------------------------------------------------------------- reading a receipt */

function add(files: Iterable<File>): void {
  for (const f of files) queue.push({ blob: f, name: f.name });
  void next();
}

async function next(): Promise<void> {
  if (busy || active) {
    if (queue.length) say(`${queue.length} waiting`);
    return;
  }
  const job = queue.shift();
  if (!job) return;
  busy = true;
  for (const id of ["home", "slip", "spike-panel", "report-panel"]) $(id).hidden = true;
  place = "read";
  showPlace();
  say(queue.length ? `Reading. ${queue.length} more waiting.` : "Reading the paper");
  world?.go("read");
  try {
    await read(job);
  } catch (error) {
    const known = error instanceof ReadError;
    if (!known) console.error(error);
    const failed = active as Active | undefined; // set inside read()
    if (failed) await toss(failed.paper);
    clearActive();
    if (known && error.status === 401) {
      $<HTMLDialogElement>("key-dialog").showModal();
      queue.unshift(job);
      say("");
    } else say(known ? error.message : "Something went wrong with that picture. Try another one.");
    busy = false;
    go("home");
    if (queue.length && !(known && error.status === 401)) {
      await new Promise((done) => setTimeout(done, 3200)); // time to read it, with or without animation
      void next();
    }
    return;
  }
  busy = false;
}

async function read({ blob, name, from }: { blob: Blob; name: string; from?: THREE.Vector3 }): Promise<void> {
  const reading = shrink(blob).then((small) => readReceipt(small, name));
  reading.catch(() => {}); // handled below, after the opening animation
  let picture: ImageBitmap | undefined;
  try {
    picture = await createImageBitmap(blob, { imageOrientation: "from-image" });
  } catch {
    picture = undefined; // for example TIFF, which browsers cannot show but the reader can read
  }
  const seed = [...name].reduce((sum, c) => (sum * 31 + c.charCodeAt(0)) >>> 0, 7);
  let paper = new Paper(picture ?? null, picture?.width ?? 700, picture?.height ?? 1000, 0, seed);
  active = { paper, marks: [] };
  if (!world) {
    active.receipt = await reading;
    finish(active.receipt);
    return;
  }

  // The ball drops in, then opens.
  world.scene.add(paper.group);
  const start = from ?? new THREE.Vector3(-1.5, 5, 2);
  play("whoosh");
  await animate(620, (t) => {
    paper.group.position.set(mix(start.x, 0, t), mix(start.y, 0, t) + Math.sin(t * Math.PI) * 0.5, mix(start.z, 0.6, t));
    paper.group.rotation.set((1 - t) * 4, (1 - t) * -5, 0);
  }, ease.out);
  play("uncrunch");
  await animate(1250, (t) => {
    paper.crumple = 1 - t;
    paper.flutter = Math.sin(t * Math.PI) * 0.1;
    paper.group.position.z = mix(0.6, 0, t);
    paper.group.rotation.y = Math.sin(t * Math.PI) * -0.35;
  });

  // The light keeps sweeping until the real answer is back.
  let done = false;
  void reading.finally(() => (done = true)).catch(() => {});
  do {
    play("scan");
    await animate(1150, (t) => paper.setScan(mix(1.05, -0.1, t)), ease.inOut);
    if (calm) await reading.catch(() => {});
  } while (!done);
  paper.setScan(-1);
  const receipt = await reading;
  const layout = receipt.layout;
  active.receipt = receipt;

  if (layout && layout.quarter_turns && picture) {
    // The reader had to turn the page, so the page turns here too.
    say("The page was turned. Setting it upright.");
    play("whoosh");
    await animate(900, (t) => (paper.group.rotation.z = (t * layout.quarter_turns * Math.PI) / 2));
    const upright = new Paper(picture, picture.width, picture.height, layout.quarter_turns, seed);
    upright.crumple = 0;
    upright.shape(0);
    world.scene.add(upright.group);
    paper.dispose();
    paper = active.paper = upright;
  }
  if (layout?.words.length) {
    say(`${layout.words.length} pieces of text found`);
    const words = new Words(paper, layout);
    paper.group.add(words.mesh);
    await words.peel();
  }
  if (layout) await prove(active, receipt);
  await verdict(paper, receipt);
  finish(receipt);
}

/** Highlight the values, then tie each fact to the total. */
async function prove(current: Active, receipt: Receipt): Promise<void> {
  const { paper } = current;
  const layout = receipt.layout!;
  const page = layout;
  const stroke = async (marks: Mark[], color: string, ms = 330) => {
    const strokes = marks.map((m) => ({ box: m.box, color, t: 0 }));
    current.marks.push(...strokes);
    play("mark");
    await animate(ms, (t) => {
      strokes.forEach((s) => (s.t = t));
      paper.paint(current.marks, page);
    }, ease.out);
  };
  const find = (role: string) => layout.marks.filter((m) => m.role === role);
  for (const [role, words, sure] of [
    ["store", "The shop", !receipt.store_name.review_required],
    ["date", "The day", !receipt.date.review_required],
    ["total", "The total", !receipt.total_amount.review_required],
  ] as const) {
    const marks = find(role);
    if (!marks.length) continue;
    say(words);
    world!.focus(paper.toLocal(marks[0]!.box[0]!, page).setX(0), 5.2);
    await wait(260);
    await stroke(marks, sure ? HIGHLIGHT : "#ffb199");
    await wait(300);
  }
  world!.focus(null);
  const total = find("total")[0];
  if (!total) return;
  const threads = (current.threads = new Threads(paper, layout));
  paper.group.add(threads.group);
  for (const proof of layout.proofs) {
    say(sentence(proof.text));
    const known = new Set(current.marks.map((m) => m.box));
    const fresh = layout.marks.filter((m) => proof.marks.includes(m.id) && !known.has(m.box));
    if (fresh.length) await stroke(fresh, proof.agrees ? "#d9ecff" : "#ffb199", 260);
    await threads.connect(proof.marks, total.id, proof.agrees, () => play("pin"));
    await wait(280);
  }
}

async function verdict(paper: Paper, receipt: Receipt): Promise<void> {
  const good = !receipt.review_required && !ledger.findDuplicate(receipt.source_sha256);
  const at = new THREE.Vector3(0, (0.5 - STAMP_AT) * paper.height, 0.1);
  const page = receipt.layout ?? { width: 1, height: 1 };
  await stamp.slam(at, () => {
    play("stamp");
    if (good) play("bell");
    world!.jolt(1);
    confetti.burst(at, good ? ["#f3ff3d", "#ffffff", "#ffffff", GREEN] : ["#f0371b", "#ffffff"]);
    paper.paint(active?.marks ?? [], page, good ? { text: "ADDS UP", color: GREEN } : { text: "CHECK ME", color: RED });
    void animate(420, (t) => (paper.flutter = 0.09 * (1 - t)), ease.out);
    shockwave(at, good ? 0xf3ff3d : 0xf0371b);
  });
}

/** Rings that spread over the wall from where the stamp lands. */
function shockwave(at: THREE.Vector3, color: number): void {
  if (calm) return;
  rings.forEach((ring, i) => {
    const material = ring.material as THREE.MeshBasicMaterial;
    material.color.set(color);
    ring.position.set(at.x, at.y, -0.45 - i * 0.05);
    ring.visible = true;
    void wait(i * 110).then(() =>
      animate(900, (t) => {
        ring.scale.setScalar(0.6 + t * (7 + i * 1.5));
        material.opacity = 0.75 * (1 - t);
        ring.visible = t < 1;
      }, ease.out),
    );
  });
}

function finish(receipt: Receipt): void {
  busy = false;
  say(queue.length ? `${queue.length} waiting` : "");
  showSlip(receipt);
  if (place === "read") go("home"); // stays on the receipt, now with its slip beside it
  else $("slip").hidden = true;
}

/* ---------------------------------------------------------------- keeping or tossing it */

function clearActive(): void {
  active?.threads?.dispose();
  active?.paper.dispose();
  active = undefined;
}

async function toss(paper: Paper): Promise<void> {
  if (!world) return;
  play("crunch");
  await animate(520, (t) => (paper.crumple = t), ease.in);
  const start = paper.group.position.clone();
  play("whoosh");
  await animate(700, (t) => {
    paper.group.position.set(start.x - 7.5 * t, start.y + Math.sin(t * Math.PI) * 1.6 - 2.4 * t, start.z + 1.5 * t);
    paper.group.rotation.set(t * 7, t * 5, 0);
  }, ease.linear);
}

async function crunch(): Promise<void> {
  if (!active || busy) return;
  busy = true;
  $("slip").hidden = true;
  active.threads?.dispose();
  world?.setAside(false);
  await toss(active.paper);
  clearActive();
  busy = false;
  go("home");
  void next();
}

async function keep(): Promise<void> {
  const receipt = active?.receipt;
  if (!active || !receipt || busy) return;
  const form = $<HTMLFormElement>("fields");
  const cents = ledger.parseMoney(field("total").value);
  const invalid = ["store", "date", "currency", "total"].map(field).find((i) => !i.checkValidity() || !i.value.trim());
  if (invalid || cents === null) {
    const target = invalid ?? field("total");
    const names: Record<string, string> = {
      store: "Add the store name.",
      date: "Add the date on the receipt.",
      currency: "Add the currency as three letters, such as MYR or USD.",
      total: "Add the total as a number, such as 36.45.",
    };
    $("form-error").textContent = names[target.name] ?? "Fill in the missing value.";
    target.focus();
    return;
  }
  busy = true;
  const corrected = [...form.elements].some((e) => e instanceof HTMLInputElement && e.value !== e.defaultValue);
  ledger.file({
    id: crypto.randomUUID?.() ?? String(Math.random()),
    sha: receipt.source_sha256,
    store: field("store").value.trim(),
    date: field("date").value,
    currency: field("currency").value.trim().toUpperCase(),
    cents,
    checked: receipt.review_required || corrected,
    corrected,
    receipt,
  });
  refresh();
  const { paper, threads } = active;
  threads?.dispose();
  $("slip").hidden = true;
  if (world) {
    go("spike");
    const slot = spike.slot(piled.length);
    const start = paper.group.position.clone();
    const over = spike.tip.clone().setY(1.5);
    const turn = new THREE.Quaternion().setFromEuler(slot.rotation);
    const upright = paper.group.quaternion.clone();
    paper.flutter = 0.12;
    await animate(1150, (t) => {
      paper.group.position.lerpVectors(start, over, t);
      paper.group.position.y += Math.sin(t * Math.PI) * 0.8;
      paper.group.quaternion.slerpQuaternions(upright, turn, t);
      paper.group.scale.setScalar(mix(1, 0.56, t));
    });
    play("spike");
    await animate(260, (t) => {
      paper.group.position.lerpVectors(over, slot.position, t);
      paper.flutter = 0.12 * (1 - t);
    }, ease.in);
    paper.curl = 0.2;
    world.jolt(0.35);
    piled.push({ id: ledger.filed.at(-1)!.id, paper });
    active = undefined;
  } else {
    clearActive();
    go("spike");
  }
  busy = false;
  if (queue.length) {
    await wait(700);
    void next();
  }
}

async function removeFiled(id: string): Promise<void> {
  ledger.remove(id);
  refresh();
  const at = piled.findIndex((p) => p.id === id);
  if (at < 0) return;
  const [gone] = piled.splice(at, 1);
  await toss(gone!.paper);
  gone!.paper.dispose();
  piled.forEach(({ paper }, i) => {
    const from = paper.group.position.clone();
    void animate(400, (t) => paper.group.position.lerpVectors(from, spike.slot(i).position, t));
  });
}

/* ---------------------------------------------------------------- the report */

async function printReport(): Promise<void> {
  refresh();
  if (!world || !till) return;
  printed?.removeFromParent();
  printed = undefined;
  if (!ledger.filed.length) return;
  const rows: [string, string, number][] = [];
  for (const total of ledger.totals()) {
    rows.push(["", "", 18], [total.currency, `${total.count} receipt${total.count === 1 ? "" : "s"}`, 30]);
    total.stores.slice(0, 6).forEach((s) => rows.push([s.store.slice(0, 19), ledger.money(s.cents), 24]));
    rows.push(["TOTAL", ledger.money(total.cents), 40]);
  }
  const height = 230 + rows.reduce((sum, [, , size]) => sum + size * 1.75, 0) + 90;
  const texture = painted(640, height, (pen) => {
    pen.fillStyle = "#fbfbf8";
    pen.fillRect(0, 0, 640, height);
    pen.fillStyle = "#26283a";
    pen.textAlign = "center";
    pen.font = '800 74px "Bricolage Grotesque Variable", sans-serif';
    pen.fillText("Report", 320, 105);
    pen.font = '500 20px "Martian Mono Variable", monospace';
    pen.fillText(new Date().toLocaleDateString(undefined, { dateStyle: "long" }), 320, 150);
    let y = 200;
    for (const [left, right, size] of rows) {
      y += size * 1.75;
      pen.font = `${size > 30 ? 800 : 500} ${size}px "Martian Mono Variable", monospace`;
      pen.textAlign = "left";
      pen.fillText(left, 44, y, 380);
      pen.textAlign = "right";
      pen.fillText(right, 596, y);
    }
  });
  const width = 1.9;
  const tall = (width * height) / 640;
  const geometry = new THREE.PlaneGeometry(width, tall, 1, 40);
  geometry.translate(0, -tall / 2, 0);
  const position = geometry.attributes.position as THREE.BufferAttribute;
  for (let i = 0; i < position.count; i++) position.setZ(i, -0.1 * (1 + position.getY(i) / tall) ** 2);
  geometry.computeVertexNormals();
  const clip = new THREE.Plane(new THREE.Vector3(0, 1, 0), -till.slot.y);
  world.renderer.localClippingEnabled = true;
  const material = new THREE.MeshStandardMaterial({ map: texture, side: THREE.DoubleSide, roughness: 0.85, clippingPlanes: [clip] });
  const sheet = (printed = new THREE.Mesh(geometry, material));
  sheet.castShadow = true;
  sheet.position.copy(till.slot);
  world.scene.add(sheet);
  play("print");
  document.querySelectorAll<HTMLElement>("#totals .big").forEach((big) => {
    const cents = Number(big.dataset.cents);
    void animate(1500, (t) => (big.textContent = `${big.dataset.currency} ${ledger.money(Math.round(cents * t))}`), ease.out);
  });
  // Printers feed one line at a time.
  const lines = rows.length + 6;
  await animate(1700, (t) => (sheet.position.y = till.slot.y + (tall * Math.min(1, Math.ceil(t * lines) / lines + 0.0))), ease.linear);
  play("bell");
}

function save(name: string, type: string, text: string): void {
  const link = document.createElement("a");
  link.href = URL.createObjectURL(new Blob([text], { type }));
  link.download = name;
  link.click();
  setTimeout(() => URL.revokeObjectURL(link.href), 10_000);
  ledger.markExported();
}

/* ---------------------------------------------------------------- setting the scene */

async function openSample(index: number): Promise<void> {
  if (busy || active) return;
  const sample = SAMPLES[index]!;
  const response = await fetch(`/samples/${sample.file}.jpg`);
  if (!response.ok) return say("That sample could not be loaded.");
  const ball = balls[index];
  const from = ball?.paper.group.position.clone();
  if (ball) ball.paper.group.visible = false;
  queue.push({ blob: await response.blob(), name: `${sample.file}.jpg`, from });
  await next();
}

function buildSamples(): void {
  SAMPLES.forEach((sample, i) => {
    const li = document.createElement("li");
    const button = document.createElement("button");
    button.type = "button";
    const name = document.createElement("b");
    name.textContent = sample.label;
    const note = document.createElement("span");
    note.textContent = sample.note;
    button.append(name, note);
    button.onclick = () => void openSample(i);
    li.append(button);
    $("samples").append(li);
    if (!world) return;
    const paper = new Paper(null, 700, 1000, 0, i * 71 + 5);
    paper.group.scale.setScalar(0.74);
    paper.mesh.receiveShadow = false;
    world.scene.add(paper.group);
    const tag = document.createElement("div");
    tag.className = "tag";
    tag.textContent = sample.label;
    $("tags").append(tag);
    balls.push({ paper, tag, button, spin: 0, away: 0, kick: new Kick(), rest: 0 });
  });
}

function placeBalls(time: number, delta: number): void {
  const narrow = innerWidth < 820;
  const home = place === "home" && !busy;
  // Where the pointer is on the row of balls, and how fast it moves.
  const ray = new THREE.Vector3(world!.pointer.x, world!.pointer.y, 0.5).unproject(world!.camera).sub(world!.camera.position);
  const hand = world!.camera.position.clone().addScaledVector(ray, (1.5 - world!.camera.position.z) / ray.z);
  const speed = new THREE.Vector2((hand.x - lastHand.x) / Math.max(delta, 0.008), (hand.y - lastHand.y) / Math.max(delta, 0.008));
  lastHand.copy(hand);
  const hovered = home ? world!.hit(balls.map((b) => b.paper.mesh))?.object : undefined;
  document.body.classList.toggle("over", Boolean(hovered));
  balls.forEach((ball, i) => {
    const { paper, tag, button } = ball;
    const lit = paper.mesh === hovered || button.matches(":hover, :focus-visible");
    if (!busy) paper.group.visible = true;
    const spread = narrow ? 0.82 : 1.5;
    const x = (i - 2.5) * spread;
    const y = FLOOR + 0.4 + (i % 2) * 0.02;
    const z = 1.2 + (i % 2) * 0.75 - Math.abs(i - 2.5) * 0.1;
    ball.spin += delta * (lit && !calm ? 3.2 : 0);
    const hop = lit && !calm ? Math.abs(Math.sin(time * 5)) * 0.28 + 0.12 : 0;
    const p = paper.group.position;
    // They roll aside when the stage is needed.
    ball.away = mix(ball.away, home ? 0 : 1, calm ? 1 : 1 - Math.exp(-delta * 3));
    const aside = ball.away * -10; // all to the left; the spike and the till are on the right
    if (home && !calm) ball.kick.frame(delta, new THREE.Vector3(x, y, z), hand, speed);
    const { offset } = ball.kick;
    ball.rest = mix(ball.rest || y, y + hop, 0.2);
    p.set(x + aside + offset.x, ball.rest + offset.y, z + offset.z);
    paper.group.rotation.set(i * 1.3, i * 2.1 + ball.spin, i * 0.7 - aside * 1.6 - ball.kick.spin);
    paper.crumple = mix(paper.crumple, lit ? 0.9 : 1, 0.12);
    paper.shape(time);
    const at = world!.project(p.clone().setY(p.y + 0.62));
    tag.style.transform = `translate(${at.x}px, ${at.y}px) translate(-50%, -100%)`;
    tag.classList.toggle("on", paper.mesh === hovered);
  });
}

async function start(): Promise<void> {
  // Text is painted onto 3D surfaces, so the fonts have to be there first.
  await Promise.allSettled([
    document.fonts.load('800 40px "Bricolage Grotesque Variable"'),
    document.fonts.load('500 20px "Martian Mono Variable"'),
  ]);
  try {
    world = new World($<HTMLCanvasElement>("stage"));
  } catch {
    document.body.classList.add("flat"); // no WebGL: everything still works without the room
  }
  buildSamples();
  brandmark();
  const title = letters($("title"), "Drop a receipt.");
  if (world) {
    const room = world;
    stamp = new Stamp();
    spike = new Spike();
    till = new Till();
    confetti = new Confetti();
    const strip = ribbon();
    room.scene.add(strip.mesh, stamp.group, spike.group, till.group, confetti.mesh);
    room.onFrame((time, delta) => {
      if (!calm) strip.advance(time);
      strip.mesh.castShadow = place !== "read" && strip.mesh.position.y < 1.5;
      // The ribbon lifts out of the way while a receipt is on stage.
      strip.mesh.position.y = mix(strip.mesh.position.y, place === "home" ? 0 : place === "read" ? 6.4 : 2.6, calm ? 1 : 1 - Math.exp(-delta * 2.2));
      confetti.frame(time, delta);
      placeBalls(time, delta);
      if (active) {
        const { paper } = active;
        if (!busy && !calm) paper.group.rotation.set(-room.pointer.y * 0.09, room.pointer.x * 0.2, 0);
        paper.shape(time);
      }
      piled.forEach(({ paper }) => paper.shape(time));
    });
    $("stage").addEventListener("pointerdown", () => {
      if (place === "home" && !busy) {
        const hit = room.hit(balls.map((b) => b.paper.mesh))?.object;
        const index = balls.findIndex((b) => b.paper.mesh === hit);
        if (index >= 0) void openSample(index);
      } else if (place === "till") {
        const key = room.hit(till.keys)?.object;
        if (key) {
          play("key");
          till.press(key);
        }
      }
    });
    for (let i = 0; i < 3; i++) {
      const ring = new THREE.Mesh(
        new THREE.RingGeometry(0.93 - i * 0.02, 1, 96),
        new THREE.MeshBasicMaterial({ transparent: true, opacity: 0, depthWrite: false }),
      );
      ring.visible = false;
      rings.push(ring);
      room.scene.add(ring);
    }
    room.start();
  }

  $<HTMLInputElement>("file").onchange = (e) => {
    const input = e.target as HTMLInputElement;
    add(input.files ?? []);
    input.value = "";
  };
  $("fields").onsubmit = (e) => {
    e.preventDefault();
    void keep();
  };
  $("crunch").onclick = () => void crunch();
  $("brand").onclick = () => go("home");
  $("sound").onclick = () => {
    const on = toggleSound();
    $("sound").textContent = on ? "Sound on" : "Sound off";
    $("sound").setAttribute("aria-pressed", String(on));
  };
  document.querySelectorAll<HTMLElement>("nav [data-place]").forEach((b) => (b.onclick = () => {
    if (busy) return;
    if (!active && !queue.length) say(""); // an old message does not follow you around
    go(b.dataset.place as Place);
  }));
  $("csv").onclick = () => save(`${brand.slug}.csv`, "text/csv", ledger.toCsv());
  $("json").onclick = () => save(`${brand.slug}.json`, "application/json", ledger.toJson());
  $<HTMLDialogElement>("key-dialog").onclose = () => {
    setKey($<HTMLInputElement>("key").value);
    if ($<HTMLInputElement>("key").value) void next();
  };

  let depth = 0;
  addEventListener("dragenter", (e) => {
    e.preventDefault();
    if (!depth) balls.forEach(({ kick }, i) => kick.hop(3.2 + (i % 3) * 0.8));
    depth++;
    $("drop-hint").hidden = false;
  });
  addEventListener("dragover", (e) => e.preventDefault());
  addEventListener("dragleave", () => {
    if (--depth <= 0) $("drop-hint").hidden = true;
  });
  addEventListener("drop", (e) => {
    e.preventDefault();
    depth = 0;
    $("drop-hint").hidden = true;
    add(e.dataTransfer?.files ?? []);
  });
  addEventListener("paste", (e) => add(e.clipboardData?.files ?? []));
  addEventListener("beforeunload", (e) => {
    if (!ledger.exported && ledger.filed.length) e.preventDefault();
  });

  refresh();
  go("home");
  document.body.classList.add("ready");
  if (world) await intro(world);
  document.body.classList.add("open");
  dance(title);
}

/** The logo in the corner: the strip unrolls and the letters spring open, on load and on hover. */
function brandmark(): void {
  const word = document.createElement("span");
  const spans = letters(word, brand.name);
  $("brand").replaceChildren(mark(), word);
  spans.forEach((span, i) => span.style.setProperty("--i", String(i)));
}

/** Headline letters lean away from the pointer like loose slips of paper. */
function dance(title: HTMLSpanElement[]): void {
  title.forEach((span, i) => span.style.setProperty("--i", String(i)));
  if (calm || !matchMedia("(hover: hover)").matches) return;
  const bend = title.map(() => 0);
  const centers = () => title.map((span) => ({ x: span.offsetLeft + span.offsetWidth / 2, y: span.offsetTop + span.offsetHeight / 2 }));
  let at = centers();
  const box = $("title");
  let frame = box.getBoundingClientRect();
  addEventListener("resize", () => {
    at = centers();
    frame = box.getBoundingClientRect();
  });
  let mouse = { x: -999, y: -999 };
  addEventListener("pointermove", (e) => (mouse = { x: e.clientX - frame.left, y: e.clientY - frame.top }));
  world?.onFrame((_, delta) => {
    if (place !== "home" || busy) return;
    title.forEach((span, i) => {
      const dx = at[i]!.x - mouse.x;
      const near = Math.max(0, 1 - Math.hypot(dx, (at[i]!.y - mouse.y) * 1.3) / 190);
      const goal = near * near;
      bend[i] = mix(bend[i]!, goal, 1 - Math.exp(-delta * 11));
      const b = bend[i]!;
      span.style.transform = b > 0.002 ? `translate(${Math.sign(dx) * b * 16}px, ${-b * 34}px) rotate(${Math.sign(dx) * b * 17}deg)` : "";
    });
  });
}

void start();
