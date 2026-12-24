import * as THREE from "three";
import type { Corner } from "./api";
import { clamp, mix, seeded } from "./tween";

const SURFACE = 1100; // longest canvas side times about 1.6 is still quick to upload
export const HIGHLIGHT = "#f3ff3d";
export const RED = "#f0371b";

/** Smooth value noise, enough for creases. */
function noise3(x: number, y: number, z: number): number {
  const hash = (a: number, b: number, c: number) => {
    const s = Math.sin(a * 127.1 + b * 311.7 + c * 74.7) * 43758.5453;
    return s - Math.floor(s);
  };
  const [xi, yi, zi] = [Math.floor(x), Math.floor(y), Math.floor(z)];
  const f = (t: number) => t * t * (3 - 2 * t);
  const [u, v, w] = [f(x - xi), f(y - yi), f(z - zi)];
  const at = (a: number, b: number, c: number) => hash(xi + a, yi + b, zi + c);
  return mix(
    mix(mix(at(0, 0, 0), at(1, 0, 0), u), mix(at(0, 1, 0), at(1, 1, 0), u), v),
    mix(mix(at(0, 0, 1), at(1, 0, 1), u), mix(at(0, 1, 1), at(1, 1, 1), u), v),
    w,
  );
}
const ridge = (x: number, y: number, z: number) => 1 - Math.abs(noise3(x, y, z) * 2 - 1);

/** A sheet that can be a flat page, a curling page or a crumpled ball, and anything between. */
export class Paper {
  readonly group = new THREE.Group();
  readonly mesh: THREE.Mesh<THREE.PlaneGeometry, THREE.MeshStandardMaterial>;
  readonly width: number;
  readonly height: number;
  readonly canvas = document.createElement("canvas");
  private readonly texture: THREE.CanvasTexture;
  private readonly clean = document.createElement("canvas");
  private readonly flat: Float32Array;
  private readonly ball: Float32Array;
  private readonly crease: Float32Array;
  private readonly scan = { value: -1 };
  private readonly facet = { value: 1 };
  /** 1 is a ball, 0 is flat. */
  crumple = 1;
  /** Height of the waves that run through the sheet. */
  flutter = 0;
  curl = 0.12;
  private drawn = "";

  constructor(source: CanvasImageSource | null, pixelWidth: number, pixelHeight: number, quarterTurns = 0, seed = 1, maxHeight = 3.7) {
    const turned = quarterTurns % 2 === 1;
    const [w, h] = turned ? [pixelHeight, pixelWidth] : [pixelWidth, pixelHeight];
    const aspect = h / w;
    this.width = Math.min(2.5, maxHeight / aspect);
    this.height = this.width * aspect;
    const scale = Math.min(1, SURFACE / w, (SURFACE * 1.8) / h);
    this.canvas.width = this.clean.width = Math.max(2, Math.round(w * scale));
    this.canvas.height = this.clean.height = Math.max(2, Math.round(h * scale));
    const pen = this.clean.getContext("2d")!;
    pen.fillStyle = "#fbfbf8";
    pen.fillRect(0, 0, this.clean.width, this.clean.height);
    if (source) {
      pen.translate(this.clean.width / 2, this.clean.height / 2);
      pen.rotate((-quarterTurns * Math.PI) / 2);
      pen.drawImage(source, (-pixelWidth * scale) / 2, (-pixelHeight * scale) / 2, pixelWidth * scale, pixelHeight * scale);
      pen.resetTransform();
    }
    this.canvas.getContext("2d")!.drawImage(this.clean, 0, 0);
    this.texture = new THREE.CanvasTexture(this.canvas);
    this.texture.colorSpace = THREE.SRGBColorSpace;
    this.texture.anisotropy = 8;

    const columns = 26;
    const rows = Math.min(84, Math.round(columns * clamp(aspect, 0.6, 4)));
    const geometry = new THREE.PlaneGeometry(this.width, this.height, columns, rows);
    const material = new THREE.MeshStandardMaterial({ map: this.texture, roughness: 0.82, side: THREE.DoubleSide });
    // Only the lit side casts, otherwise folds shadow themselves in speckles.
    material.shadowSide = THREE.FrontSide;
    material.onBeforeCompile = (shader) => {
      shader.uniforms.uScan = this.scan;
      shader.uniforms.uFacet = this.facet;
      shader.fragmentShader = shader.fragmentShader
        .replace("#include <common>", "#include <common>\nuniform float uScan;\nuniform float uFacet;")
        // Crumpled paper has flat faces and hard creases; an open sheet is smooth.
        .replace(
          "#include <normal_fragment_maps>",
          `#include <normal_fragment_maps>
          vec3 facet = normalize(cross(dFdx(vViewPosition), dFdy(vViewPosition)));
          normal = normalize(mix(normal, facet, uFacet));`,
        )
        // The back of a receipt is blank.
        .replace("#include <map_fragment>", "#include <map_fragment>\nif (!gl_FrontFacing) diffuseColor.rgb = vec3(0.90, 0.91, 0.94);")
        .replace(
          "#include <emissivemap_fragment>",
          `#include <emissivemap_fragment>
          float band = 1.0 - smoothstep(0.0, 0.035, abs(vMapUv.y - uScan));
          float wake = smoothstep(0.32, 0.0, vMapUv.y - uScan) * step(uScan, vMapUv.y);
          totalEmissiveRadiance += vec3(0.95, 1.0, 0.24) * (band * 0.9 + wake * 0.16);`,
        );
    };
    this.mesh = new THREE.Mesh(geometry, material);
    this.mesh.castShadow = this.mesh.receiveShadow = true;
    this.group.add(this.mesh);

    this.flat = geometry.attributes.position!.array.slice() as Float32Array;
    this.ball = new Float32Array(this.flat.length);
    this.crease = new Float32Array(this.flat.length / 3);
    const random = seeded(seed);
    const [ox, oy, oz] = [random() * 50, random() * 50, random() * 50];
    const radius = 0.36 + 0.07 * Math.sqrt(this.width * this.height);
    for (let i = 0; i < this.crease.length; i++) {
      const u = this.flat[i * 3]! / this.width + 0.5;
      const v = this.flat[i * 3 + 1]! / this.height + 0.5;
      // The sheet is wrapped around a sphere more than once, then pushed in and out along ridges.
      const turn = (u - 0.5) * Math.PI * 2.7 + 1.3 * noise3(u * 3 + ox, v * 3 + oy, 1);
      const tilt = (v - 0.5) * Math.PI * 2.2 + 1.1 * noise3(u * 3 + oy, v * 3 + oz, 7);
      const dent = ridge(u * 4 + ox, v * 4 * aspect + oz, 3) * 0.5 + ridge(u * 9 + oz, v * 9 * aspect + ox, 9) * 0.38;
      const r = radius * (0.48 + 0.86 * dent);
      this.ball[i * 3] = r * Math.cos(tilt) * Math.sin(turn);
      this.ball[i * 3 + 1] = r * Math.sin(tilt);
      this.ball[i * 3 + 2] = r * Math.cos(tilt) * Math.cos(turn);
      this.crease[i] = ridge(u * 4 + ox, v * 4 * aspect + oy, 5) * 0.7 + ridge(u * 9 + oy, v * 9 * aspect + oz, 2) * 0.3 - 0.5;
    }
    this.shape(0);
  }

  /** Recompute the surface. Cheap enough for every frame (about two thousand points). */
  shape(time: number): void {
    const state = `${this.crumple.toFixed(4)}|${this.curl.toFixed(3)}|${this.flutter > 0.001 ? time.toFixed(3) + this.flutter : 0}`;
    if (state === this.drawn) return;
    this.drawn = state;
    const position = this.mesh.geometry.attributes.position as THREE.BufferAttribute;
    const out = position.array as Float32Array;
    const c = this.crumple;
    this.facet.value = clamp(c * 2.2) * 0.92;
    const wrinkle = 0.035 + 0.5 * c * (1 - c) * 1.6;
    for (let i = 0; i < this.crease.length; i++) {
      const x = this.flat[i * 3]!;
      const y = this.flat[i * 3 + 1]!;
      const down = 0.5 - y / this.height;
      const wave = Math.sin(y * 2.1 + time * 2.4 + x * 0.6) * this.flutter * (0.3 + down);
      const z = this.crease[i]! * wrinkle + this.curl * (down ** 3 * 1.6 + (x / this.width) ** 2 * 0.9) + wave;
      // Corners let go first, which is how a real ball of paper opens.
      const edge = Math.max(Math.abs(x / this.width), Math.abs(y / this.height)) * 2;
      const local = clamp(c * 1.35 - edge * 0.35 * (1 - c));
      const s = local * local * (3 - 2 * local);
      out[i * 3] = mix(x, this.ball[i * 3]!, s);
      out[i * 3 + 1] = mix(y, this.ball[i * 3 + 1]!, s);
      out[i * 3 + 2] = mix(z, this.ball[i * 3 + 2]!, s);
    }
    position.needsUpdate = true;
    this.mesh.geometry.computeVertexNormals();
    this.mesh.geometry.computeBoundingSphere();
  }

  /** Moves the reading light, 1 at the top and 0 at the bottom. Anything outside hides it. */
  setScan(at: number): void {
    this.scan.value = at;
  }

  /** A point on the page (in the reader's pixels) as a position on the flat sheet. */
  toLocal([x, y]: Corner, page: { width: number; height: number }, lift = 0.05): THREE.Vector3 {
    const down = y / page.height;
    const across = x / page.width - 0.5;
    const z = this.curl * (down ** 3 * 1.6 + across ** 2 * 0.9);
    return new THREE.Vector3(across * this.width, (0.5 - down) * this.height, z + lift);
  }

  /** Redraw the page with marks on top. Each mark is drawn up to `t` of its length. */
  paint(marks: { box: Corner[]; color: string; t: number }[], page: { width: number; height: number }, stamp?: { text: string; color: string }): void {
    const pen = this.canvas.getContext("2d")!;
    pen.globalCompositeOperation = "source-over";
    pen.drawImage(this.clean, 0, 0);
    pen.globalCompositeOperation = "multiply";
    const [sx, sy] = [this.canvas.width / page.width, this.canvas.height / page.height];
    for (const { box, color, t } of marks) {
      if (t <= 0) continue;
      const [a, b, c, d] = box as [Corner, Corner, Corner, Corner];
      const pad = Math.hypot(d[0] - a[0], d[1] - a[1]) * 0.12;
      const at = (from: Corner, to: Corner, k: number): Corner => [mix(from[0], to[0], k) * sx, mix(from[1], to[1], k) * sy];
      pen.fillStyle = color;
      pen.globalAlpha = 0.92;
      pen.beginPath();
      const slant = pad * 1.6;
      const points: Corner[] = [at(a, b, 0), at(a, b, t), at(d, c, t), at(d, c, 0)];
      pen.moveTo(points[0]![0] - pad * sx, points[0]![1] - pad * sy);
      pen.lineTo(points[1]![0] + (pad + slant) * sx, points[1]![1] - pad * sy);
      pen.lineTo(points[2]![0] + pad * sx, points[2]![1] + pad * sy);
      pen.lineTo(points[3]![0] - (pad + slant) * sx, points[3]![1] + pad * sy);
      pen.fill();
    }
    pen.globalAlpha = 1;
    if (stamp) this.stampOn(pen, stamp);
    pen.globalCompositeOperation = "source-over";
    this.texture.needsUpdate = true;
  }

  private stampOn(pen: CanvasRenderingContext2D, { text, color }: { text: string; color: string }): void {
    const w = this.canvas.width;
    pen.save();
    pen.translate(w * 0.5, this.canvas.height * STAMP_AT);
    pen.rotate(-0.16);
    const size = w * 0.115;
    pen.font = `800 ${size}px "Bricolage Grotesque Variable", sans-serif`;
    pen.textAlign = "center";
    pen.textBaseline = "middle";
    const half = pen.measureText(text).width / 2 + size * 0.45;
    pen.strokeStyle = pen.fillStyle = color;
    pen.globalAlpha = 0.86;
    pen.lineWidth = size * 0.1;
    pen.beginPath();
    pen.roundRect(-half, -size * 0.85, half * 2, size * 1.7, size * 0.18);
    pen.stroke();
    pen.fillText(text, 0, size * 0.05);
    // Dry patches where the rubber did not touch.
    pen.globalCompositeOperation = "screen";
    pen.fillStyle = "#fff";
    const random = seeded(text.length * 7919);
    for (let i = 0; i < 260; i++) {
      pen.globalAlpha = 0.25 + random() * 0.6;
      const r = size * (0.008 + random() * 0.03);
      pen.fillRect((random() * 2 - 1) * half, (random() * 2 - 1) * size, r * 2.4, r);
    }
    pen.restore();
    pen.globalCompositeOperation = "multiply";
  }

  dispose(): void {
    this.group.removeFromParent();
    this.mesh.geometry.dispose();
    this.mesh.material.dispose();
    this.texture.dispose();
  }
}

/** How far down the page the stamp lands. */
export const STAMP_AT = 0.33;
