import * as THREE from "three";
import { RoundedBoxGeometry } from "three/addons/geometries/RoundedBoxGeometry.js";
import { FLOOR } from "./world";
import { animate, ease, mix, seeded } from "./tween";

const white = new THREE.MeshStandardMaterial({ color: 0xf4f5f8, roughness: 0.45 });
const yellow = new THREE.MeshStandardMaterial({ color: 0xf0ff3a, roughness: 0.5 });
const red = new THREE.MeshStandardMaterial({ color: 0xf0371b, roughness: 0.4 });
const steel = new THREE.MeshStandardMaterial({ color: 0xdfe4f2, roughness: 0.22, metalness: 0.55 });

function shadows<T extends THREE.Object3D>(object: T): T {
  object.traverse((o) => {
    if (o instanceof THREE.Mesh) o.castShadow = o.receiveShadow = true;
  });
  return object;
}

/** A canvas texture drawn once by `draw`. */
export function painted(width: number, height: number, draw: (pen: CanvasRenderingContext2D) => void): THREE.CanvasTexture {
  const canvas = document.createElement("canvas");
  canvas.width = width;
  canvas.height = height;
  draw(canvas.getContext("2d")!);
  const texture = new THREE.CanvasTexture(canvas);
  texture.colorSpace = THREE.SRGBColorSpace;
  texture.anisotropy = 8;
  return texture;
}

/** Wooden-handled rubber stamp that waits above the page. */
export class Stamp {
  readonly group = new THREE.Group();

  constructor() {
    const profile = [
      [0, 0.16], [0.3, 0.16], [0.3, 0.26], [0.13, 0.36], [0.11, 0.62], [0.2, 0.84], [0.24, 1.0], [0.18, 1.16], [0, 1.22],
    ].map(([x, y]) => new THREE.Vector2(x, y));
    const handle = new THREE.Mesh(new THREE.LatheGeometry(profile, 36), red);
    const plate = new THREE.Mesh(new RoundedBoxGeometry(1.5, 0.18, 0.56, 3, 0.05), white);
    plate.position.y = 0.1;
    this.group.add(handle, plate);
    this.group.rotation.x = Math.PI / 2;
    this.group.visible = false;
    shadows(this.group);
  }

  async slam(at: THREE.Vector3, onHit: () => void): Promise<void> {
    this.group.visible = true;
    const start = at.clone().add(new THREE.Vector3(1.2, 2.6, 4.4));
    const above = at.clone().add(new THREE.Vector3(0, 0.1, 1.5));
    this.group.rotation.z = 0.16;
    await animate(420, (t) => this.group.position.lerpVectors(start, above, t), ease.out);
    await animate(150, (t) => this.group.position.lerpVectors(above, at, t), ease.in);
    onHit();
    await animate(170, () => {}, ease.linear);
    await animate(460, (t) => this.group.position.lerpVectors(at, start, t), ease.inOut);
    this.group.visible = false;
  }
}

/** The desk spindle that filed receipts are pushed onto. */
export class Spike {
  readonly group = new THREE.Group();
  readonly tip = new THREE.Vector3(9, 0.65, 0);

  constructor() {
    const base = new THREE.Mesh(new THREE.CylinderGeometry(0.72, 0.82, 0.2, 48), red);
    base.position.y = FLOOR + 0.1;
    const rod = new THREE.Mesh(new THREE.CylinderGeometry(0.022, 0.03, 2.7, 16), steel);
    rod.position.y = FLOOR + 1.5;
    const point = new THREE.Mesh(new THREE.ConeGeometry(0.022, 0.2, 16), steel);
    point.position.y = FLOOR + 2.95;
    this.group.add(base, rod, point);
    this.group.position.x = 9;
    shadows(this.group);
  }

  /** Where the sheet with this position in the pile rests. */
  slot(index: number): { position: THREE.Vector3; rotation: THREE.Euler } {
    const random = seeded(index * 97 + 13);
    const height = FLOOR + 0.42 + Math.min(index * 0.2, 2.1);
    return {
      position: new THREE.Vector3(9, height, 0),
      rotation: new THREE.Euler(-Math.PI / 2 + 0.34 + (random() - 0.5) * 0.2, (random() - 0.5) * 0.14, (random() - 0.5) * 1.5),
    };
  }
}

/** Till with keys that can be pressed and a slot the report prints from. */
export class Till {
  readonly group = new THREE.Group();
  readonly keys: THREE.Mesh[] = [];
  readonly slot = new THREE.Vector3(18, -0.62, 0.16);

  constructor() {
    const body = new THREE.Mesh(new RoundedBoxGeometry(3.3, 1.15, 1.7, 5, 0.16), white);
    body.position.set(0, FLOOR + 0.6, 0.1);
    const back = new THREE.Mesh(new RoundedBoxGeometry(3.3, 0.72, 0.95, 5, 0.16), white);
    back.position.set(0, FLOOR + 1.3, -0.2);
    const lip = new THREE.Mesh(new RoundedBoxGeometry(2.3, 0.09, 0.34, 3, 0.03), red);
    lip.position.set(0, FLOOR + 1.66, 0.02);
    const drawer = new THREE.Mesh(new RoundedBoxGeometry(2.9, 0.34, 0.1, 3, 0.04), yellow);
    drawer.position.set(0, FLOOR + 0.3, 0.95);
    const deck = new THREE.Group();
    deck.position.set(0, FLOOR + 1.2, 0.62);
    deck.rotation.x = 0.5;
    const cap = new RoundedBoxGeometry(0.24, 0.13, 0.2, 3, 0.04);
    for (let row = 0; row < 2; row++)
      for (let column = 0; column < 9; column++) {
        const key = new THREE.Mesh(cap, column === 8 ? red : (row + column) % 5 === 0 ? yellow : steel);
        key.position.set((column - 4) * 0.31, 0.03, (row - 0.5) * 0.27);
        deck.add(key);
        this.keys.push(key);
      }
    this.group.add(body, back, lip, drawer, deck);
    this.group.position.x = 18;
    shadows(this.group);
  }

  press(key: THREE.Object3D): void {
    void animate(170, (t) => (key.position.y = mix(-0.05, 0.03, t)), ease.out);
  }
}

/** An endless strip of printed paper that loops through the back of the room. */
export function ribbon(): { mesh: THREE.Mesh; advance: (time: number) => void } {
  const curve = new THREE.CatmullRomCurve3(
    [
      [-15, 3.4, -4], [-8.4, -0.2, -3.4], [-5.2, 0.5, -2.2], [-3.1, -1.05, -1.3], [-0.6, -0.95, -2.6], [0.9, 0.25, -3.4],
      [-0.7, 0.75, -2.7], [-1.0, -0.5, -1.5], [1.7, -1.0, -1.0], [4.4, 0.5, -2.4], [7.2, 2.6, -3.8], [11, 1.4, -3.6],
      [14.4, 2.9, -4.2], [18.5, 3.5, -4.5], [24, 2.2, -3.4], [33, 5, -4],
    ].map(([x, y, z]) => new THREE.Vector3(x, y, z)),
  );
  const steps = 420;
  const half = 0.46;
  const points: number[] = [];
  const uv: number[] = [];
  const index: number[] = [];
  const length = curve.getLength();
  for (let i = 0; i <= steps; i++) {
    const t = i / steps;
    const p = curve.getPointAt(t);
    const tangent = curve.getTangentAt(t);
    const twist = Math.sin(t * 23) * 0.8;
    const side = new THREE.Vector3(-tangent.y, tangent.x, 0).normalize().multiplyScalar(half * Math.cos(twist));
    side.z = half * Math.sin(twist);
    points.push(p.x - side.x, p.y - side.y, p.z - side.z, p.x + side.x, p.y + side.y, p.z + side.z);
    uv.push((t * length) / 4.2, 0, (t * length) / 4.2, 1);
    if (i) index.push(i * 2 - 2, i * 2, i * 2 - 1, i * 2 - 1, i * 2, i * 2 + 1);
  }
  const geometry = new THREE.BufferGeometry();
  geometry.setAttribute("position", new THREE.Float32BufferAttribute(points, 3));
  geometry.setAttribute("uv", new THREE.Float32BufferAttribute(uv, 2));
  geometry.setIndex(index);
  geometry.computeVertexNormals();
  const texture = painted(1024, 256, (pen) => {
    pen.fillStyle = "#f7f8fb";
    pen.fillRect(0, 0, 1024, 256);
    pen.fillStyle = "#26283a";
    pen.font = '500 30px "Martian Mono Variable", monospace';
    ["SUBTOTAL 34.40   SST 2.06   ROUNDING -0.01", "TOTAL 36.45   CASH 50.00   CHANGE 13.55", "50.00 - 13.55 = 36.45   IT ADDS UP", "KEEP THIS RECEIPT   KEEP THIS RECEIPT"].forEach(
      (line, i) => pen.fillText(line, 24, 62 + i * 52),
    );
  });
  texture.wrapS = THREE.RepeatWrapping;
  const mesh = new THREE.Mesh(geometry, new THREE.MeshStandardMaterial({ map: texture, roughness: 0.85, side: THREE.DoubleSide }));
  mesh.castShadow = true;
  return { mesh, advance: (time) => void (texture.offset.x = -(time * 0.035) % 1) };
}

/** Little scraps thrown up when the stamp lands. */
export class Confetti {
  readonly mesh: THREE.InstancedMesh;
  private readonly velocity: THREE.Vector3[] = [];
  private readonly at: THREE.Vector3[] = [];
  private age = 9;

  constructor(private readonly count = 90) {
    const material = new THREE.MeshStandardMaterial({ side: THREE.DoubleSide, roughness: 0.8 });
    this.mesh = new THREE.InstancedMesh(new THREE.PlaneGeometry(0.07, 0.045), material, count);
    this.mesh.visible = false;
    this.mesh.frustumCulled = false;
    for (let i = 0; i < count; i++) {
      this.velocity.push(new THREE.Vector3());
      this.at.push(new THREE.Vector3());
    }
  }

  burst(from: THREE.Vector3, colors: string[]): void {
    this.age = 0;
    this.mesh.visible = true;
    for (let i = 0; i < this.count; i++) {
      const angle = Math.random() * Math.PI * 2;
      const speed = 1.4 + Math.random() * 3.4;
      this.at[i]!.copy(from).add(new THREE.Vector3(Math.cos(angle) * 0.7, Math.sin(angle) * 0.3, 0.05));
      this.velocity[i]!.set(Math.cos(angle) * speed, Math.sin(angle) * speed + 1.6, 0.5 + Math.random() * 2.2);
      this.mesh.setColorAt(i, new THREE.Color(colors[i % colors.length]));
    }
    if (this.mesh.instanceColor) this.mesh.instanceColor.needsUpdate = true;
  }

  frame(time: number, delta: number): void {
    if (!this.mesh.visible) return;
    this.age += delta;
    const dummy = new THREE.Object3D();
    for (let i = 0; i < this.count; i++) {
      const v = this.velocity[i]!;
      v.multiplyScalar(Math.exp(-delta * 1.5));
      v.y -= 5.2 * delta;
      const p = this.at[i]!.addScaledVector(v, delta);
      if (p.y < FLOOR + 0.02) {
        p.y = FLOOR + 0.02;
        v.set(0, 0, 0);
      }
      dummy.position.copy(p);
      const spin = v.lengthSq() > 0 ? time * 6 + i : i;
      dummy.rotation.set(v.lengthSq() > 0 ? spin : -Math.PI / 2, spin * 0.7, spin * 0.4);
      dummy.scale.setScalar(Math.max(0, Math.min(1, (3.4 - this.age) * 2)));
      dummy.updateMatrix();
      this.mesh.setMatrixAt(i, dummy.matrix);
    }
    this.mesh.instanceMatrix.needsUpdate = true;
    if (this.age > 3.4) this.mesh.visible = false;
  }
}
