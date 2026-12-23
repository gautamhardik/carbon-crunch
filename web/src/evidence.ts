import * as THREE from "three";
import type { Layout } from "./api";
import type { Paper } from "./paper";
import { animate, clamp, ease } from "./tween";

const agree = new THREE.MeshStandardMaterial({ color: 0xf3ff3d, roughness: 0.5, emissive: 0x7d8400 });
const differ = new THREE.MeshStandardMaterial({ color: 0xf0371b, roughness: 0.5, emissive: 0x5a0d00 });

/** Every recognised word, cut out of the page as its own little card that can lift off. */
export class Words {
  readonly mesh: THREE.InstancedMesh;
  private readonly home: THREE.Vector3[] = [];
  private readonly size: [number, number][] = [];
  private readonly delay: number[] = [];

  constructor(paper: Paper, layout: Layout) {
    const words = layout.words.slice(0, 260);
    const geometry = new THREE.PlaneGeometry(1, 1);
    const cut = new Float32Array(words.length * 4);
    words.forEach(({ box }, i) => {
      const xs = box.map((p) => p[0]);
      const ys = box.map((p) => p[1]);
      const pad = (Math.max(...ys) - Math.min(...ys)) * 0.14;
      const [x0, x1] = [Math.max(0, Math.min(...xs) - pad), Math.min(layout.width, Math.max(...xs) + pad)];
      const [y0, y1] = [Math.max(0, Math.min(...ys) - pad), Math.min(layout.height, Math.max(...ys) + pad)];
      cut.set([x0 / layout.width, 1 - y1 / layout.height, (x1 - x0) / layout.width, (y1 - y0) / layout.height], i * 4);
      this.home.push(paper.toLocal([(x0 + x1) / 2, (y0 + y1) / 2], layout, 0.03));
      this.size.push([((x1 - x0) / layout.width) * paper.width, ((y1 - y0) / layout.height) * paper.height]);
      this.delay.push((y0 / layout.height) * 0.55 + (x0 / layout.width) * 0.08);
    });
    geometry.setAttribute("cut", new THREE.InstancedBufferAttribute(cut, 4));
    const material = new THREE.MeshStandardMaterial({ map: paper.mesh.material.map, roughness: 0.8, side: THREE.DoubleSide });
    material.onBeforeCompile = (shader) => {
      shader.vertexShader = shader.vertexShader
        .replace("#include <common>", "#include <common>\nattribute vec4 cut;")
        .replace("#include <uv_vertex>", "#include <uv_vertex>\nvMapUv = cut.xy + uv * cut.zw;");
    };
    this.mesh = new THREE.InstancedMesh(geometry, material, words.length);
    this.mesh.castShadow = true;
    this.mesh.frustumCulled = false;
    this.place(0);
  }

  /** The cards rise, hang in the air as a cloud of words, and settle back. */
  async peel(): Promise<void> {
    await animate(2600, (t) => this.place(t), ease.linear);
    this.mesh.removeFromParent();
    this.mesh.geometry.dispose();
    (this.mesh.material as THREE.Material).dispose();
  }

  private place(t: number): void {
    const dummy = new THREE.Object3D();
    this.home.forEach((home, i) => {
      const k = clamp((t * 1.63 - this.delay[i]!) / 1);
      const lift = Math.sin(ease.inOut(k) * Math.PI);
      const side = i % 2 ? 1 : -1;
      dummy.position.copy(home);
      dummy.position.x += lift * (home.x * 1.5 + side * 0.35);
      dummy.position.y += lift * (0.12 + Math.sin(i * 2.4) * 0.22);
      dummy.position.z += lift * (0.8 + (i % 5) * 0.34);
      dummy.rotation.set(lift * 0.25, lift * side * 0.5, lift * Math.sin(i * 1.7) * 0.14);
      const [w, h] = this.size[i]!;
      dummy.scale.set(w * (1 + lift * 0.16), h * (1 + lift * 0.16), 1);
      dummy.updateMatrix();
      this.mesh.setMatrixAt(i, dummy.matrix);
    });
    this.mesh.instanceMatrix.needsUpdate = true;
  }
}

/** Pins and string, as on an investigator's board, from the proof to the total. */
export class Threads {
  readonly group = new THREE.Group();

  constructor(
    private readonly paper: Paper,
    private readonly layout: Layout,
  ) {}

  private anchor(id: number, left: boolean): THREE.Vector3 {
    const [a, b, c, d] = this.layout.marks[id]!.box;
    const [p, q] = left ? [a!, d!] : [b!, c!];
    const gap = this.layout.width * 0.035 * (left ? -1 : 1);
    return this.paper.toLocal([(p[0] + q[0]) / 2 + gap, (p[1] + q[1]) / 2], this.layout);
  }

  private pin(at: THREE.Vector3, material: THREE.Material): void {
    const head = new THREE.Mesh(new THREE.SphereGeometry(0.052, 20, 14), material);
    head.castShadow = true;
    this.group.add(head);
    const from = at.clone().add(new THREE.Vector3(0, 0.1, 1.1));
    void animate(190, (t) => head.position.lerpVectors(from, at, t), ease.in);
  }

  async connect(ids: number[], total: number, agrees: boolean, onPin: () => void): Promise<void> {
    const material = agrees ? agree : differ;
    const others = ids.filter((id) => id !== total).slice(0, 8);
    // Conflicts run down the left edge and support down the right, so both stay readable.
    const goal = this.anchor(total, !agrees);
    this.pin(goal, material);
    await Promise.all(
      others.map(async (id, i) => {
        await animate(90 * i, () => {}, ease.linear);
        const start = this.anchor(id, !agrees);
        this.pin(start, material);
        onPin();
        const out = (0.35 + 0.09 * i + Math.abs(start.y - goal.y) * 0.22) * (agrees ? 1 : -1);
        const curve = new THREE.CubicBezierCurve3(
          start,
          start.clone().add(new THREE.Vector3(out, 0, 0.45)),
          goal.clone().add(new THREE.Vector3(out, 0, 0.45)),
          goal,
        );
        const string = new THREE.Mesh(new THREE.TubeGeometry(curve, 40, 0.012, 8), material);
        string.castShadow = true;
        const full = string.geometry.index!.count;
        string.geometry.setDrawRange(0, 0);
        this.group.add(string);
        await animate(620, (t) => string.geometry.setDrawRange(0, Math.round((full * t) / 6) * 6), ease.inOut);
      }),
    );
  }

  dispose(): void {
    this.group.removeFromParent();
    this.group.traverse((o) => {
      if (o instanceof THREE.Mesh) o.geometry.dispose();
    });
  }
}
