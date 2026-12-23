/** The mark is a U made from one strip of receipt paper: printed side, fold, blank side, torn end. */
import * as THREE from "three";
import brand from "../../src/receipt_reader/brand.json";
import { Paper } from "./paper";
import { play } from "./sound";
import { animate, calm, ease, mix, wait } from "./tween";
import type { World } from "./world";

const FRONT = "M15.5 5V36a16.5 16.5 0 0 0 16.5 16.5";
const BACK = "M31.8 52.5H32A16.5 16.5 0 0 0 48.5 36V15";
const TORN = "M41 15.5V11l2.5-4 2.5 4 2.5-4 2.5 4 2.5-4 2.5 4v4.5z";
const PRINT = "M10.5 11.5h10M10.5 17h7M10.5 22.5h10";
const TOTAL = "M8 27.5h15v7H8z";

/** The mark as live SVG, so that CSS can unroll it. */
export function mark(): SVGSVGElement {
  const NS = "http://www.w3.org/2000/svg";
  const svg = document.createElementNS(NS, "svg");
  svg.setAttribute("viewBox", "4 3 56 58");
  svg.setAttribute("aria-hidden", "true");
  svg.classList.add("mark");
  for (const [d, name] of [
    [FRONT, "front"],
    [BACK, "back"],
    [TORN, "torn"],
    [PRINT, "print"],
    [TOTAL, "total"],
  ] as const) {
    const path = document.createElementNS(NS, "path");
    path.setAttribute("d", d);
    path.setAttribute("pathLength", "1");
    path.classList.add(name);
    svg.append(path);
  }
  return svg;
}

/** Splits text into letters that can each be animated. Screen readers still get the whole text. */
export function letters(element: HTMLElement, text: string): HTMLSpanElement[] {
  element.replaceChildren();
  const whole = document.createElement("span");
  whole.className = "sr";
  whole.textContent = text;
  element.append(whole);
  const line = document.createElement("span");
  line.setAttribute("aria-hidden", "true");
  line.className = "letters";
  element.append(line);
  return text.split(/(\s+)/).flatMap((word) => {
    if (!word.trim()) {
      line.append(" ");
      return [];
    }
    const group = document.createElement("span"); // keeps a word from breaking across lines
    group.className = "word";
    line.append(group);
    return [...word].map((letter) => {
      const span = document.createElement("span");
      span.textContent = letter;
      group.append(span);
      return span;
    });
  });
}

function paint(pen: CanvasRenderingContext2D, width: number, height: number): void {
  const size = height * 0.4;
  pen.save();
  pen.translate(width / 2 - size / 2, height * 0.1);
  pen.scale(size / 64, size / 64);
  pen.lineWidth = 15;
  pen.strokeStyle = "#1f35d1";
  pen.stroke(new Path2D(FRONT));
  pen.strokeStyle = pen.fillStyle = "#8c9aff";
  pen.stroke(new Path2D(BACK));
  pen.fill(new Path2D(TORN));
  pen.lineWidth = 2.4;
  pen.strokeStyle = "#fff";
  pen.stroke(new Path2D(PRINT));
  pen.fillStyle = "#f3ff3d";
  pen.fill(new Path2D(TOTAL));
  pen.restore();
  pen.fillStyle = "#12143a";
  pen.textAlign = "center";
  let font = height * 0.26;
  do pen.font = `800 ${(font -= 4)}px "Bricolage Grotesque Variable", sans-serif`;
  while (pen.measureText(brand.name).width > width * 0.84);
  pen.fillText(brand.name, width / 2, height * 0.8);
}

/** A ball drops in, opens into the logo, and is whisked away. Any key or click skips it. */
export async function intro(world: World): Promise<void> {
  if (calm || sessionStorage.getItem("intro")) return;
  sessionStorage.setItem("intro", "1");
  const canvas = document.createElement("canvas");
  canvas.width = 1500;
  canvas.height = 960;
  const pen = canvas.getContext("2d")!;
  pen.fillStyle = "#fbfbf8";
  pen.fillRect(0, 0, canvas.width, canvas.height);
  paint(pen, canvas.width, canvas.height);
  const paper = new Paper(canvas, canvas.width, canvas.height, 0, 42);
  const scale = Math.min(1.7, world.camera.aspect * 1.25);
  paper.group.scale.setScalar(scale);
  world.scene.add(paper.group);
  const stop = world.onFrame((time) => paper.shape(time));
  let hurry = () => {};
  const skipped = new Promise<void>((resolve) => (hurry = resolve));
  addEventListener("pointerdown", hurry, { once: true });
  addEventListener("keydown", hurry, { once: true });
  const show = async () => {
    await animate(560, (t) => {
      paper.group.position.set(0, mix(5.5, -0.9, t), 1.4);
      paper.group.rotation.set(t * 5, t * 3, 0);
    }, ease.in);
    play("spike");
    world.jolt(0.5);
    await animate(420, (t) => {
      paper.group.position.y = mix(-0.9, 0.05, t);
      paper.group.rotation.set(mix(5, Math.PI * 2, t), mix(3, Math.PI * 2, t), 0);
      paper.group.scale.set(scale * mix(1.25, 1, t), scale * mix(0.75, 1, t), scale);
    }, ease.out);
    paper.group.rotation.set(0, 0, 0);
    play("uncrunch");
    await animate(1050, (t) => {
      paper.crumple = 1 - t;
      paper.flutter = Math.sin(t * Math.PI) * 0.12;
      paper.group.rotation.y = Math.sin(t * Math.PI) * 0.4;
    }, ease.back);
    paper.crumple = 0;
    await wait(850);
  };
  await Promise.race([show(), skipped]);
  removeEventListener("pointerdown", hurry);
  removeEventListener("keydown", hurry);
  play("whoosh");
  const from = paper.group.position.clone();
  void animate(720, (t) => {
    paper.crumple = Math.max(paper.crumple, t);
    paper.group.position.set(from.x - t * 5.5, from.y + Math.sin(t * Math.PI) * 1.5 - t * 1.6, from.z + t * 1.5);
    paper.group.rotation.set(t * 5, 0, t * 4);
    paper.group.scale.setScalar(scale * mix(1, 0.45, t));
  }, ease.in).then(() => {
    stop();
    paper.dispose();
  });
  await wait(380);
}

/** Scatters loose paper when the pointer is flicked through it. */
export class Kick {
  readonly offset = new THREE.Vector3();
  private readonly velocity = new THREE.Vector3();
  spin = 0;

  frame(delta: number, home: THREE.Vector3, hand: THREE.Vector3, speed: THREE.Vector2): void {
    const away = home.clone().add(this.offset).sub(hand);
    away.z = 0;
    const reach = away.length();
    const force = speed.length();
    if (reach < 0.75 && force > 1.2) {
      this.velocity.x += Math.min(force, 14) * Math.sign(speed.x || away.x) * delta * 6;
      this.velocity.y += Math.min(force, 14) * delta * 9;
      this.velocity.z -= force * delta * 2.5;
    }
    this.velocity.y -= 11 * delta;
    // A soft pull back to its own place, so the row always tidies itself.
    this.velocity.x += (-this.offset.x * 5 - this.velocity.x * 1.7) * delta;
    this.velocity.z += (-this.offset.z * 5 - this.velocity.z * 1.7) * delta;
    this.offset.addScaledVector(this.velocity, delta);
    if (this.offset.y < 0) {
      this.offset.y = 0;
      this.velocity.y = this.velocity.y < -1 ? this.velocity.y * -0.45 : 0;
    }
    this.spin += this.velocity.x * delta * 2.4;
  }

  hop(strength: number): void {
    this.velocity.y += strength;
  }
}
