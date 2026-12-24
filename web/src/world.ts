import * as THREE from "three";
import { calm, clamp, mix, runTasks } from "./tween";

export const COBALT = 0x1f35d1;
export const FLOOR = -2.25;

export type Place = "home" | "read" | "spike" | "till";

/** The whole app is one room. These are the spots the camera can stand on. */
const PLACES: Record<Place, { from: [number, number, number]; at: [number, number, number] }> = {
  home: { from: [0, 0.35, 9.2], at: [0, 0.05, 0] },
  read: { from: [0, -0.15, 8.5], at: [0, -0.42, 0] },
  spike: { from: [9, 0.5, 7.4], at: [9, -0.7, 0] },
  till: { from: [18, 0.5, 8.8], at: [18, -0.3, 0] },
};

export class World {
  readonly scene = new THREE.Scene();
  readonly camera = new THREE.PerspectiveCamera(34, 1, 0.1, 80);
  readonly renderer: THREE.WebGLRenderer;
  readonly pointer = new THREE.Vector2();
  private readonly raycaster = new THREE.Raycaster();
  private readonly position = new THREE.Vector3(0, 2.4, 13);
  private readonly look = new THREE.Vector3(0, 0.3, 0);
  private readonly goalPosition = new THREE.Vector3();
  private readonly goalLook = new THREE.Vector3();
  private readonly sun = new THREE.DirectionalLight(0xffffff, 2.1);
  private readonly frames = new Set<(time: number, delta: number) => void>();
  private place: Place = "home";
  /** Moves the subject aside so that the side panel does not cover it. */
  private aside = 0;
  private zoom: { at: THREE.Vector3; distance: number } | null = null;
  private shake = 0;
  private last = 0;
  private slow = 0;

  constructor(canvas: HTMLCanvasElement) {
    this.renderer = new THREE.WebGLRenderer({ canvas, antialias: true, powerPreference: "high-performance" });
    this.renderer.setPixelRatio(Math.min(devicePixelRatio, 2));
    this.renderer.shadowMap.enabled = true;
    this.renderer.shadowMap.type = THREE.PCFShadowMap;
    this.renderer.toneMapping = THREE.NeutralToneMapping;
    this.scene.background = new THREE.Color(COBALT);
    this.scene.fog = new THREE.Fog(COBALT, 13, 26);

    // Floor and wall are one curved sweep, like a photographer's paper backdrop.
    const profile: THREE.Vector2[] = [new THREE.Vector2(9, FLOOR)];
    for (let i = 0; i <= 14; i++) {
      const a = (i / 14) * (Math.PI / 2);
      profile.push(new THREE.Vector2(-3 - Math.sin(a) * 3, FLOOR + 3 - Math.cos(a) * 3));
    }
    profile.push(new THREE.Vector2(-6, 16));
    const sweep = new THREE.BufferGeometry();
    const points: number[] = [];
    const index: number[] = [];
    profile.forEach((p, i) => {
      points.push(-26, p.y, p.x, 44, p.y, p.x);
      if (i) index.push(i * 2 - 2, i * 2 - 1, i * 2, i * 2 - 1, i * 2 + 1, i * 2);
    });
    sweep.setAttribute("position", new THREE.Float32BufferAttribute(points, 3));
    sweep.setIndex(index);
    sweep.computeVertexNormals();
    const backdrop = new THREE.Mesh(sweep, new THREE.MeshStandardMaterial({ color: COBALT, roughness: 0.95, side: THREE.DoubleSide }));
    backdrop.receiveShadow = true;
    this.scene.add(backdrop);

    this.scene.add(new THREE.HemisphereLight(0xffffff, 0x8f9bff, 1.55));
    this.sun.castShadow = true;
    this.sun.shadow.mapSize.set(2048, 2048);
    this.sun.shadow.radius = 7;
    this.sun.shadow.bias = -0.0006;
    this.sun.shadow.normalBias = 0.03;
    Object.assign(this.sun.shadow.camera, { left: -6, right: 6, top: 6, bottom: -5, near: 1, far: 24 });
    this.scene.add(this.sun, this.sun.target);
    // A soft light from the camera side keeps paper that faces the viewer white.
    const front = new THREE.DirectionalLight(0xffffff, 0.75);
    front.position.set(-1.5, 1.5, 9);
    this.scene.add(front);
    const rim = new THREE.DirectionalLight(0xbfd0ff, 0.9);
    rim.position.set(-6, 3, -2);
    this.scene.add(rim);

    addEventListener("pointermove", (e) => {
      this.pointer.set((e.clientX / innerWidth) * 2 - 1, 1 - (e.clientY / innerHeight) * 2);
    });
    addEventListener("resize", () => this.resize());
    this.resize();
  }

  onFrame(fn: (time: number, delta: number) => void): () => void {
    this.frames.add(fn);
    return () => this.frames.delete(fn);
  }

  start(): void {
    this.renderer.setAnimationLoop((now) => this.tick(now));
  }

  go(place: Place, aside = false): void {
    this.place = place;
    this.zoom = null;
    this.setAside(aside);
  }

  setAside(aside: boolean): void {
    this.aside = aside ? 1 : 0;
  }

  /** Lean in on a point, or stand back with `null`. */
  focus(at: THREE.Vector3 | null, distance = 4.6): void {
    this.zoom = at && !calm ? { at, distance } : null;
  }

  jolt(amount = 1): void {
    if (!calm) this.shake = amount;
  }

  hit(objects: THREE.Object3D[]): THREE.Intersection | undefined {
    this.raycaster.setFromCamera(this.pointer, this.camera);
    return this.raycaster.intersectObjects(objects, true)[0];
  }

  /** Screen position of a point in the room, in CSS pixels. */
  project(point: THREE.Vector3): { x: number; y: number } {
    const p = point.clone().project(this.camera);
    return { x: ((p.x + 1) / 2) * innerWidth, y: ((1 - p.y) / 2) * innerHeight };
  }

  private get narrow(): boolean {
    return innerWidth < 820 || innerWidth / innerHeight < 1;
  }

  private resize(): void {
    this.renderer.setSize(innerWidth, innerHeight, false);
    this.camera.aspect = innerWidth / innerHeight;
    this.camera.updateProjectionMatrix();
  }

  private tick(now: number): void {
    const delta = Math.min((now - this.last) / 1000, 0.05);
    // On a slow graphics chip, draw fewer pixels instead of fewer frames.
    if (this.last && now - this.last > 34) this.slow++;
    else this.slow = Math.max(0, this.slow - 0.5);
    if (this.slow > 45 && this.renderer.getPixelRatio() > 0.75) {
      this.renderer.setPixelRatio(Math.max(0.75, this.renderer.getPixelRatio() * 0.75));
      this.resize();
      this.slow = 0;
    }
    this.last = now;
    const time = now / 1000;
    runTasks(now);

    const spot = PLACES[this.place];
    const back = this.narrow ? 1 + clamp(1.15 - this.camera.aspect, 0, 0.8) * 0.9 : 1;
    this.goalLook.set(...spot.at);
    this.goalPosition.set(spot.from[0], spot.from[1], spot.from[2] * back);
    if (this.zoom) {
      this.goalLook.copy(this.zoom.at);
      this.goalPosition.set(this.zoom.at.x * 0.7 + spot.at[0] * 0.3 + 0.5, this.zoom.at.y + 0.15, this.zoom.distance * back);
    }
    if (this.aside) {
      // Looking to one side puts the subject on the other.
      const shift = this.narrow ? 0 : 1.75;
      const rise = this.narrow ? -1.5 : 0;
      this.goalLook.x += shift;
      this.goalPosition.x += shift;
      this.goalLook.y += rise;
      this.goalPosition.y += rise;
    }
    if (!calm) {
      this.goalPosition.x += this.pointer.x * 0.45;
      this.goalPosition.y += this.pointer.y * 0.25;
    }
    const follow = calm ? 1 : 1 - Math.exp(-delta * 3.4);
    this.position.lerp(this.goalPosition, follow);
    this.look.lerp(this.goalLook, follow);
    this.shake *= Math.exp(-delta * 9);
    this.camera.position.copy(this.position);
    this.camera.position.x += Math.sin(time * 71) * this.shake * 0.09;
    this.camera.position.y += Math.cos(time * 83) * this.shake * 0.12;
    this.camera.lookAt(this.look);

    // The light and its shadow travel with the camera.
    const x = mix(this.sun.target.position.x, this.look.x, 1);
    this.sun.target.position.set(x, 0, 0);
    this.sun.position.set(x + 3.4, 6.4, 6.2);

    for (const frame of this.frames) frame(time, delta);
    this.renderer.render(this.scene, this.camera);
  }
}
