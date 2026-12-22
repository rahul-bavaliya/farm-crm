import { useEffect, useRef, useState } from "react";
import * as THREE from "three";

export type Phase = "seed" | "grow" | "harvest" | "sell";
export type Moment = { phase: Phase; growth: number };

/** One season in 26 seconds, for places that show the whole cycle. */
export function seasonAt(t: number): Moment {
  const s = t % 26;
  if (s < 5) return { phase: "seed", growth: 0.02 };
  if (s < 15) return { phase: "grow", growth: 0.02 + 0.98 * ((s - 5) / 10) };
  if (s < 21) return { phase: "harvest", growth: 1 };
  return { phase: "sell", growth: 1 };
}

const FIELD = { w: 16, d: 9 };
const YOUNG = new THREE.Color("#6fae3f"), RIPE = new THREE.Color("#e0b04a");
const box = (w: number, h: number, d: number, color: string, x = 0, y = 0, z = 0) => {
  const m = new THREE.Mesh(new THREE.BoxGeometry(w, h, d), new THREE.MeshLambertMaterial({ color, flatShading: true }));
  m.position.set(x, y, z); m.castShadow = true;
  return m;
};
const wheel = (r: number, x: number, z: number) => {
  const m = new THREE.Mesh(new THREE.CylinderGeometry(r, r, 0.28, 14), new THREE.MeshLambertMaterial({ color: "#23282a" }));
  m.rotation.x = Math.PI / 2; m.position.set(x, r, z); m.castShadow = true;
  return m;
};
const group = (...parts: THREE.Object3D[]) => { const g = new THREE.Group(); g.add(...parts); return g; };

const tractor = () => group(box(1.1, 0.45, 0.6, "#2f7d4f", 0.25, 0.65), box(0.6, 0.7, 0.62, "#dfeee4", -0.35, 1), box(0.66, 0.08, 0.7, "#2f7d4f", -0.35, 1.38),
  wheel(0.45, -0.4, 0.45), wheel(0.45, -0.4, -0.45), wheel(0.27, 0.6, 0.4), wheel(0.27, 0.6, -0.4), box(0.35, 0.25, 3.4, "#c9582f", -1.25, 0.4), box(0.6, 0.08, 0.1, "#23282a", -0.9, 0.4));
const combine = () => group(box(1.7, 0.9, 1.1, "#c9582f", -0.2, 1), box(0.6, 0.65, 0.95, "#dfeee4", 0.75, 1.35), box(0.9, 0.25, 0.9, "#8f3d20", -0.4, 1.55),
  wheel(0.5, 0.4, 0.62), wheel(0.5, 0.4, -0.62), wheel(0.3, -0.8, 0.5), wheel(0.3, -0.8, -0.5), box(0.5, 0.35, 3.2, "#e0b04a", 1.35, 0.35));
const truck = () => group(box(0.8, 0.85, 0.95, "#2f7d4f", 1.35, 0.85), box(2.1, 0.8, 1, "#e9e3d2", -0.2, 0.95), box(1.9, 0.12, 0.85, "#e0b04a", -0.2, 1.38),
  wheel(0.3, 1.35, 0.5), wheel(0.3, 1.35, -0.5), wheel(0.3, -0.8, 0.5), wheel(0.3, -0.8, -0.5), wheel(0.3, -0.1, 0.5), wheel(0.3, -0.1, -0.5));

function bins() {
  const g = new THREE.Group();
  for (const [x, z, s] of [[-6.6, -6.1, 1], [-5, -6.5, 0.8]]) {
    const body = new THREE.Mesh(new THREE.CylinderGeometry(0.75 * s, 0.75 * s, 1.9 * s, 16), new THREE.MeshLambertMaterial({ color: "#cfd6d3" }));
    body.position.set(x, 0.95 * s, z);
    const roof = new THREE.Mesh(new THREE.ConeGeometry(0.85 * s, 0.6 * s, 16), new THREE.MeshLambertMaterial({ color: "#9fb0aa" }));
    roof.position.set(x, 2.2 * s, z);
    body.castShadow = roof.castShadow = true;
    g.add(body, roof);
  }
  g.add(box(2.4, 1.3, 1.6, "#a8452a", 5.6, 0.65, -6.2));
  const roof = new THREE.Mesh(new THREE.ConeGeometry(1.75, 0.9, 4), new THREE.MeshLambertMaterial({ color: "#5d2d1f", flatShading: true }));
  roof.position.set(5.6, 1.75, -6.2); roof.rotation.y = Math.PI / 4; roof.scale.set(1.05, 1, 0.75); roof.castShadow = true;
  g.add(roof);
  return g;
}

/** Stalks grow, sway and disappear as the combine passes, all in the shader, so thousands stay cheap. */
function crop(uniforms: Record<string, { value: number }>) {
  const stem = new THREE.ConeGeometry(0.035, 1, 4, 1); stem.translate(0, 0.5, 0);
  const head = new THREE.SphereGeometry(0.085, 5, 4); head.scale(1, 2.1, 1); head.translate(0, 1, 0);
  const count = 34 * 74, m = new THREE.Matrix4(), out = new THREE.Group();
  const spots = Array.from({ length: count }, (_, i) => {
    const row = i % 34, n = Math.floor(i / 34);
    return [-FIELD.w / 2 + 0.2 + n * (FIELD.w / 74) + Math.random() * 0.12, -FIELD.d / 2 + 0.2 + row * (FIELD.d / 34), 0.8 + Math.random() * 0.4];
  });
  const material = (isHead: boolean) => {
    const mat = new THREE.MeshLambertMaterial({ color: YOUNG });
    mat.onBeforeCompile = (s) => {
      Object.assign(s.uniforms, uniforms);
      s.vertexShader = "uniform float uTime, uGrow, uCut;\n" + s.vertexShader.replace("#include <begin_vertex>", `
        vec3 transformed = vec3(position);
        vec4 root = instanceMatrix * vec4(0., 0., 0., 1.);
        float standing = step(uCut, root.x);
        float size = uGrow * mix(.1, 1., standing);
        ${isHead ? "transformed = vec3(0., 1., 0.) + (transformed - vec3(0., 1., 0.)) * smoothstep(.45, .8, uGrow) * standing;" : ""}
        transformed.y *= size;
        transformed.x += sin(uTime * 1.6 + root.x * .7 + root.z * .5) * .13 * transformed.y * transformed.y;`);
    };
    return mat;
  };
  const meshes = [stem, head].map((g, k) => {
    const mesh = new THREE.InstancedMesh(g, material(k === 1), count);
    spots.forEach(([x, z, s], i) => mesh.setMatrixAt(i, m.makeScale(1, s, 1).setPosition(x, 0.02, z)));
    mesh.frustumCulled = false;
    out.add(mesh);
    return mesh;
  });
  return { group: out, mats: meshes.map((x) => x.material as THREE.MeshLambertMaterial) };
}

/** A small 3D farm. Decoration only, so it is hidden from screen readers and stands still for people who prefer less motion. */
export default function Field3D({ moment, className }: { moment?: Moment; className?: string }) {
  const host = useRef<HTMLDivElement>(null);
  const now = useRef(moment);
  now.current = moment;
  const redraw = useRef<() => void>(() => {});
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    const el = host.current!;
    let renderer: THREE.WebGLRenderer;
    try { renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true }); } catch { setFailed(true); return; }
    renderer.setPixelRatio(Math.min(devicePixelRatio, 1.5));
    renderer.shadowMap.enabled = true;
    el.append(renderer.domElement);
    const scene = new THREE.Scene();
    const camera = new THREE.PerspectiveCamera(32, 1, 0.1, 100);
    const sky = new THREE.HemisphereLight("#eaf4ff", "#7c6a45", 1.7);
    const sun = new THREE.DirectionalLight("#fff0cf", 2.4);
    sun.castShadow = true; sun.shadow.mapSize.set(1024, 1024);
    Object.assign(sun.shadow.camera, { left: -12, right: 12, top: 12, bottom: -12 });
    scene.add(sky, sun);
    const land = new THREE.Mesh(new THREE.CylinderGeometry(13, 12.4, 0.9, 48), new THREE.MeshLambertMaterial({ color: "#9cb86f", flatShading: true }));
    land.position.y = -0.5; land.receiveShadow = true;
    const soil = box(FIELD.w + 0.5, 0.12, FIELD.d + 0.4, "#6b4a2f", 0, -0.02); soil.receiveShadow = true; soil.castShadow = false;
    const road = box(22, 0.05, 1.5, "#cbb68c", 0, -0.02, 6.1); road.receiveShadow = true; road.castShadow = false;
    scene.add(land, soil, road, bins());
    for (let i = 0; i < 34; i += 2) scene.add(Object.assign(box(FIELD.w, 0.05, 0.12, "#573b25", 0, 0.05, -FIELD.d / 2 + 0.2 + i * (FIELD.d / 34)), { castShadow: false }));
    const uniforms = { uTime: { value: 0 }, uGrow: { value: 0 }, uCut: { value: -99 } };
    const plants = crop(uniforms);
    const cars: Record<string, THREE.Group> = { seed: tractor(), harvest: combine(), sell: truck() };
    scene.add(plants.group, ...Object.values(cars));

    const still = matchMedia("(prefers-reduced-motion: reduce)");
    let frame = 0, visible = true, start = performance.now(), last: string | undefined, since = 0, grow = 0;
    const draw = () => {
      const t = (performance.now() - start) / 1000;
      const quiet = still.matches;
      const m = now.current ?? (quiet ? { phase: "grow" as Phase, growth: 1 } : seasonAt(t));
      if (m.phase !== last) { last = m.phase; since = t; }
      const drive = quiet ? 0.45 : ((t - since) % 6) / 6;
      grow += (m.growth - grow) * (quiet ? 1 : 0.06);
      uniforms.uTime.value = quiet ? 0 : t;
      uniforms.uGrow.value = Math.max(0.001, grow * 1.15);
      const x = -11 + drive * 22;
      uniforms.uCut.value = m.phase === "harvest" ? x + 1.4 : m.phase === "sell" ? 99 : -99;
      plants.mats.forEach((mat) => mat.color.lerpColors(YOUNG, RIPE, THREE.MathUtils.smoothstep(grow, 0.6, 0.95)));
      for (const [k, car] of Object.entries(cars)) {
        car.visible = k === m.phase;
        car.position.set(x, 0.03 + (quiet ? 0 : Math.sin(t * 18) * 0.012), k === "sell" ? 6.1 : 0);
      }
      const day = quiet ? 0.6 : t * 0.06;
      sun.position.set(Math.cos(day) * 9, 11, 5 + Math.sin(day) * 4);
      const turn = quiet ? 0.5 : 0.5 + Math.sin(t * 0.12) * 0.22;
      camera.position.set(Math.sin(turn) * 25, 13, Math.cos(turn) * 25);
      camera.lookAt(0, 0.4, 0);
      renderer.render(scene, camera);
    };
    const loop = () => { draw(); frame = visible && !still.matches ? requestAnimationFrame(loop) : 0; };
    const wake = () => { cancelAnimationFrame(frame); loop(); };
    redraw.current = () => { if (!frame) draw(); };
    const size = new ResizeObserver(() => {
      const { clientWidth: w, clientHeight: h } = el;
      if (!w || !h) return;
      renderer.setSize(w, h);
      camera.aspect = w / h;
      camera.fov = w / h < 1.3 ? 46 : 32;
      camera.updateProjectionMatrix();
      if (!frame) draw();
    });
    size.observe(el);
    const seen = new IntersectionObserver(([e]) => { visible = e.isIntersecting; if (visible) wake(); });
    seen.observe(el);
    still.addEventListener("change", wake);
    return () => {
      cancelAnimationFrame(frame); size.disconnect(); seen.disconnect(); still.removeEventListener("change", wake);
      scene.traverse((o) => { if (o instanceof THREE.Mesh) { o.geometry.dispose(); (o.material as THREE.Material).dispose(); } });
      renderer.dispose(); renderer.domElement.remove();
    };
  }, []);
  useEffect(() => redraw.current(), [moment?.phase, moment?.growth]);
  return <div ref={host} className={`field3d ${className ?? ""}${failed ? " flat" : ""}`} aria-hidden="true" />;
}
