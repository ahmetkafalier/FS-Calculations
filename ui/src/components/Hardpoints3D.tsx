/**
 * Sert noktaların 3B görünümü (Three.js). Ayrı parça olarak yüklenir (React.lazy), ana paketi büyütmez.
 *
 * Taşıt koordinatları (x ileri, y sola, z yukarı) Three.js'e (y yukarı) şöyle çevrilir: (x, y, z) → (x, z, −y).
 * Bu dönüşüm bir dönmedir (determinant +1), sağ el kuralı korunur. Sağ köşeler sol köşenin y'ye göre aynasıdır.
 */
import { useEffect, useRef } from 'react';
import * as THREE from 'three';
import { OrbitControls } from 'three/examples/jsm/controls/OrbitControls.js';

import type { AxlePoses, Poses } from '../lib/types';

export interface PickedPoint {
  axle: 'front' | 'rear';
  name: string;
  paramId: string | null;
  position: number[];
}

const C = {
  inboard: 0x8a94a6,
  outboard: 0x1f5fd6,
  steer: 0xd97706,
  rocker: 0x7c3aed,
  damper: 0xca8a04,
  pushrod: 0x16a34a,
  upright: 0x334155,
  wheel: 0x64748b,
  mirror: 0xc0c7d4,
  selected: 0xdc2626,
};

const v3 = (p: number[]) => new THREE.Vector3(p[0], p[2], -p[1]);
const mirror = (p: number[]) => [p[0], -p[1], p[2]];

/** Sabit (şasi) noktaları ve hangi hareketli noktaya bağlandıkları. */
const LINKS: [string, string, number][] = [
  ['lower_front_pivot', 'lower_ball_joint', C.inboard],
  ['lower_rear_pivot', 'lower_ball_joint', C.inboard],
  ['upper_front_pivot', 'upper_ball_joint', C.inboard],
  ['upper_rear_pivot', 'upper_ball_joint', C.inboard],
  ['tie_rod_inner', 'tie_rod_outer', C.steer],
  ['pushrod_inner', 'pushrod_outer', C.pushrod],
];
const MOVING = ['lower_ball_joint', 'upper_ball_joint', 'tie_rod_outer', 'pushrod_outer', 'pushrod_inner', 'damper_rocker'] as const;

interface Props {
  data: Poses;
  /** poses dizisindeki konum (tekerlek yolu). */
  poseIndex: number;
  showMirror: boolean;
  selected: string | null;
  onPick: (p: PickedPoint | null) => void;
  /** Seçili yük durumu: çubuklar çekme (kırmızı) / basma (mavi) renginde, kalınlık |F| ile. */
  loadCase?: string | null;
}

/** Eleman → (iç nokta, dış nokta). Arka köşede rot yerine toe link. */
const MEMBER_LINK: Record<string, [string, string]> = {
  lower_front: ['lower_front_pivot', 'lower_ball_joint'],
  lower_rear: ['lower_rear_pivot', 'lower_ball_joint'],
  upper_front: ['upper_front_pivot', 'upper_ball_joint'],
  upper_rear: ['upper_rear_pivot', 'upper_ball_joint'],
  tie_rod: ['tie_rod_inner', 'tie_rod_outer'],
  toe_link: ['tie_rod_inner', 'tie_rod_outer'],
  pushrod: ['pushrod_inner', 'pushrod_outer'],
};
export const TENSION = 0xdc2626;
export const COMPRESSION = 0x2563eb;

export default function Hardpoints3D({ data, poseIndex, showMirror, selected, onPick, loadCase = null }: Props) {
  const host = useRef<HTMLDivElement>(null);
  const state = useRef<{
    renderer: THREE.WebGLRenderer;
    scene: THREE.Scene;
    camera: THREE.PerspectiveCamera;
    controls: OrbitControls;
    car: THREE.Group;
    pickables: THREE.Object3D[];
    frame: number;
  } | null>(null);
  const pickRef = useRef(onPick);
  pickRef.current = onPick;

  // sahne bir kez kurulur
  useEffect(() => {
    const el = host.current!;
    let renderer: THREE.WebGLRenderer;
    try {
      renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true });
    } catch {
      el.innerHTML =
        '<div style="padding:24px;font-size:13px;color:#64748b">Bu tarayıcıda WebGL kapalı; 3B görünüm açılamıyor.</div>';
      return;
    }
    renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
    el.appendChild(renderer.domElement);
    const scene = new THREE.Scene();
    const camera = new THREE.PerspectiveCamera(35, 1, 0.01, 50);
    camera.position.set(1.4, 1.1, 1.9);
    const controls = new OrbitControls(camera, renderer.domElement);
    controls.enableDamping = true;
    scene.add(new THREE.AmbientLight(0xffffff, 0.8));
    const sun = new THREE.DirectionalLight(0xffffff, 1.4);
    sun.position.set(2, 4, 3);
    scene.add(sun);
    const car = new THREE.Group();
    scene.add(car);
    const s = { renderer, scene, camera, controls, car, pickables: [] as THREE.Object3D[], frame: 0 };
    state.current = s;

    const resize = () => {
      const w = el.clientWidth || 600;
      const h = el.clientHeight || 420;
      renderer.setSize(w, h);
      camera.aspect = w / h;
      camera.updateProjectionMatrix();
    };
    resize();
    const ro = new ResizeObserver(resize);
    ro.observe(el);

    const ray = new THREE.Raycaster();
    let down: { x: number; y: number } | null = null;
    const onDown = (e: PointerEvent) => (down = { x: e.clientX, y: e.clientY });
    const onUp = (e: PointerEvent) => {
      // sürükleme (döndürme) seçim sayılmaz
      if (!down || Math.hypot(e.clientX - down.x, e.clientY - down.y) > 4) return;
      const r = renderer.domElement.getBoundingClientRect();
      const m = new THREE.Vector2(((e.clientX - r.left) / r.width) * 2 - 1, -((e.clientY - r.top) / r.height) * 2 + 1);
      ray.setFromCamera(m, camera);
      const hit = ray.intersectObjects(s.pickables, false)[0];
      pickRef.current(hit ? (hit.object.userData.pick as PickedPoint) : null);
    };
    renderer.domElement.addEventListener('pointerdown', onDown);
    renderer.domElement.addEventListener('pointerup', onUp);

    const loop = () => {
      controls.update();
      renderer.render(scene, camera);
      s.frame = requestAnimationFrame(loop);
    };
    loop();
    return () => {
      cancelAnimationFrame(s.frame);
      ro.disconnect();
      controls.dispose();
      renderer.dispose();
      renderer.domElement.remove();
      state.current = null;
    };
  }, []);

  // ilk veride kamerayı araca göre yerleştir
  const framed = useRef(false);
  useEffect(() => {
    const s = state.current;
    if (!s || framed.current) return;
    const L = data.wheelbase ?? 1.5;
    // sol taraftan, önden ve yukarıdan bak (Three z = −y taşıt; sol köşeler negatif z'de)
    s.controls.target.set(-L / 2, 0.2, -0.3);
    s.camera.position.set(-L / 2 + 1.3, 1.0, -2.0);
    framed.current = true;
  }, [data]);

  // veri, tekerlek yolu, ayna ya da seçim değişince arabayı yeniden çiz
  useEffect(() => {
    const s = state.current;
    if (!s) return;
    s.car.clear();
    s.pickables = [];
    const L = data.wheelbase ?? 1.5;
    s.car.add(ground(L));
    // yük ölçeği: seçili durumda iki akstaki en büyük |F|
    let fmax = 0;
    if (loadCase)
      for (const ax of [data.front, data.rear]) {
        const f = ax.loads?.forces[loadCase] ?? {};
        for (const v of Object.values(f)) fmax = Math.max(fmax, Math.abs(v));
        const fr = ax.rocker?.force_ratio;
        if (fr !== undefined && f.pushrod !== undefined) fmax = Math.max(fmax, Math.abs(fr * f.pushrod));
      }
    for (const [key, ax] of [
      ['front', data.front],
      ['rear', data.rear],
    ] as const) {
      const pose = ax.poses.length ? ax.poses[Math.min(poseIndex, ax.poses.length - 1)] : null;
      const forces = loadCase && fmax > 0 ? (ax.loads?.forces[loadCase] ?? null) : null;
      drawCorner(s.car, s.pickables, key, ax, pose, false, selected, forces, fmax);
      if (showMirror) drawCorner(s.car, s.pickables, key, ax, pose, true, null, null, 0);
    }
  }, [data, poseIndex, showMirror, selected, loadCase]);

  return <div ref={host} className="h-[440px] w-full touch-none overflow-hidden rounded-lg bg-panel-2" />;
}

function ground(L: number): THREE.Object3D {
  const g = new THREE.Group();
  const grid = new THREE.GridHelper(Math.max(4, L + 2), 20, 0xcbd5e1, 0xe2e8f0);
  grid.position.set(-L / 2, 0, 0);
  g.add(grid);
  // araç ekseni ve akslar
  g.add(line([0.4, 0, 0.001], [-L - 0.4, 0, 0.001], 0x94a3b8));
  g.add(line([0, -0.8, 0.001], [0, 0.8, 0.001], 0xcbd5e1));
  g.add(line([-L, -0.8, 0.001], [-L, 0.8, 0.001], 0xcbd5e1));
  // yön oku: ileri (+x)
  const arrow = new THREE.ArrowHelper(new THREE.Vector3(1, 0, 0), new THREE.Vector3(0.45, 0.01, 0), 0.25, 0x1f5fd6, 0.08, 0.05);
  g.add(arrow);
  return g;
}

function line(a: number[], b: number[], color: number, opacity = 1): THREE.Line {
  const geo = new THREE.BufferGeometry().setFromPoints([v3(a), v3(b)]);
  return new THREE.Line(geo, new THREE.LineBasicMaterial({ color, transparent: opacity < 1, opacity }));
}

function tube(a: number[], b: number[], color: number, r = 0.006, opacity = 1): THREE.Object3D {
  const A = v3(a);
  const B = v3(b);
  const len = A.distanceTo(B);
  const m = new THREE.Mesh(
    new THREE.CylinderGeometry(r, r, len, 10),
    new THREE.MeshStandardMaterial({ color, transparent: opacity < 1, opacity, roughness: 0.6 }),
  );
  m.position.copy(A.clone().add(B).multiplyScalar(0.5));
  m.quaternion.setFromUnitVectors(new THREE.Vector3(0, 1, 0), B.clone().sub(A).normalize());
  return m;
}

function ball(p: number[], color: number, r: number, pick: PickedPoint | null, opacity = 1): THREE.Mesh {
  const m = new THREE.Mesh(
    new THREE.SphereGeometry(r, 16, 12),
    new THREE.MeshStandardMaterial({ color, transparent: opacity < 1, opacity, roughness: 0.4 }),
  );
  m.position.copy(v3(p));
  if (pick) m.userData.pick = pick;
  return m;
}

function drawCorner(
  g: THREE.Group,
  pickables: THREE.Object3D[],
  axle: 'front' | 'rear',
  ax: AxlePoses,
  pose: AxlePoses['poses'][number] | null,
  isMirror: boolean,
  selected: string | null,
  forces: Record<string, number> | null,
  fmax: number,
) {
  const tr = (p: number[]) => (isMirror ? mirror(p) : p);
  const op = isMirror ? 0.35 : 1;
  const P = (name: string): number[] | null => {
    const moving = pose && (MOVING as readonly string[]).includes(name) ? (pose as unknown as Record<string, number[]>)[name] : null;
    const p = moving ?? ax.points[name] ?? rk?.points[name];
    return p ? tr(p) : null;
  };
  const rk = ax.rocker && !ax.rocker.error ? ax.rocker : null;
  if (forces) {
    // yük görünümü: eleman kuvvetine göre renk ve kalınlık (statik konum)
    for (const [m, f] of Object.entries(forces)) {
      const [a, b] = MEMBER_LINK[m] ?? [];
      const pa = a && P(a);
      const pb = b && P(b);
      if (!pa || !pb) continue;
      const color = Math.abs(f) < 1e-3 ? C.inboard : f > 0 ? TENSION : COMPRESSION;
      g.add(tube(pa, pb, color, 0.003 + 0.011 * (Math.abs(f) / fmax), 0.95));
    }
  } else {
    for (const [a, b, color] of LINKS) {
      const pa = P(a);
      const pb = P(b);
      if (pa && pb) g.add(tube(pa, pb, isMirror ? C.mirror : color, 0.007, op));
    }
  }
  // rocker (K-021): pivot – pushrod iç ucu – yay-damper ucu plakası, eksen çizgisi, yay-damper
  if (rk) {
    const Cp = P('rocker_pivot');
    const Ax = P('rocker_axis_point');
    const Pi = P('pushrod_inner');
    const Dr = P('damper_rocker');
    const Dc = P('damper_chassis');
    const rc = isMirror ? C.mirror : C.rocker;
    if (Cp && Pi) g.add(tube(Cp, Pi, rc, 0.006, op));
    if (Cp && Dr) g.add(tube(Cp, Dr, rc, 0.006, op));
    if (Pi && Dr) g.add(tube(Pi, Dr, rc, 0.004, op));
    if (Cp && Ax) {
      const d = [Ax[0] - Cp[0], Ax[1] - Cp[1], Ax[2] - Cp[2]];
      const n = Math.hypot(d[0], d[1], d[2]) || 1;
      const e = d.map((x) => (0.03 * x) / n);
      g.add(line([Cp[0] - e[0], Cp[1] - e[1], Cp[2] - e[2]], [Cp[0] + e[0], Cp[1] + e[1], Cp[2] + e[2]], rc, 0.8 * op));
    }
    if (Dr && Dc) {
      const fd = forces && rk.force_ratio !== undefined && forces.pushrod !== undefined ? rk.force_ratio * forces.pushrod : null;
      const color = isMirror ? C.mirror : fd === null ? C.damper : Math.abs(fd) < 1e-3 ? C.inboard : fd > 0 ? TENSION : COMPRESSION;
      const r = fd === null ? 0.011 : 0.003 + 0.011 * Math.min(1, Math.abs(fd) / fmax);
      g.add(tube(Dr, Dc, color, r, isMirror ? op : 0.9));
    }
    for (const [name, pid] of Object.entries(rk.param_ids)) {
      const p = P(name);
      if (!p) continue;
      const key = `${axle}:${name}`;
      const color = isMirror ? C.mirror : key === selected ? C.selected : C.rocker;
      const pick: PickedPoint | null = isMirror ? null : { axle, name, paramId: pid, position: p };
      const m = ball(p, color, key === selected ? 0.018 : 0.011, pick, op);
      g.add(m);
      if (pick) pickables.push(m);
    }
  }
  // upright: alt rotil – üst rotil – rot dış ucu üçgeni
  const L = P('lower_ball_joint');
  const U = P('upper_ball_joint');
  const T = P('tie_rod_outer');
  if (L && U) g.add(tube(L, U, isMirror ? C.mirror : C.upright, 0.012, op));
  if (L && T) g.add(line(L, T, isMirror ? C.mirror : C.upright, 0.5 * op));
  if (U && T) g.add(line(U, T, isMirror ? C.mirror : C.upright, 0.5 * op));
  // noktalar (yalnız sol köşe seçilebilir)
  for (const [name, pid] of Object.entries(ax.param_ids)) {
    const p = P(name);
    if (!p) continue;
    const inboard = name.endsWith('pivot') || name.endsWith('inner');
    const key = `${axle}:${name}`;
    const color = isMirror ? C.mirror : key === selected ? C.selected : inboard ? C.inboard : C.outboard;
    const pick: PickedPoint | null = isMirror ? null : { axle, name, paramId: pid, position: p };
    const m = ball(p, color, key === selected ? 0.02 : 0.014, pick, op);
    g.add(m);
    if (pick) pickables.push(m);
  }
  // teker: yüklü yarıçapta şematik halka (lastik genişliği temsili)
  if (pose && ax.wheel_radius) {
    const c = tr(pose.wheel_center);
    const s = isMirror ? mirror(pose.spin_axis) : pose.spin_axis;
    const ring = new THREE.Mesh(
      new THREE.TorusGeometry(ax.wheel_radius - 0.04, 0.04, 10, 48),
      new THREE.MeshStandardMaterial({ color: C.wheel, transparent: true, opacity: 0.35 * (isMirror ? 0.6 : 1) }),
    );
    ring.position.copy(v3(c));
    ring.quaternion.setFromUnitVectors(new THREE.Vector3(0, 0, 1), v3(s).normalize());
    g.add(ring);
    const hub = ball(c, isMirror ? C.mirror : C.wheel, 0.008, null, op);
    g.add(hub);
  }
}
