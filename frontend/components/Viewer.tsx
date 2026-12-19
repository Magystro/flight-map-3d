"use client";

import { useEffect, useRef } from "react";
import * as THREE from "three";
import { OrbitControls } from "three/examples/jsm/controls/OrbitControls.js";

export type PartData = { name: string; color: string; positions: string; indices: string };

function decode(b64: string): ArrayBuffer {
  const bin = atob(b64);
  const bytes = new Uint8Array(bin.length);
  for (let i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i);
  return bytes.buffer;
}

export default function Viewer({ parts, size, height }: { parts: PartData[]; size: number; height: number }) {
  const ref = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const el = ref.current;
    if (!el) return;

    const scene = new THREE.Scene();
    scene.background = new THREE.Color(0xdfe4e6);
    const camera = new THREE.PerspectiveCamera(38, 1, 1, 5000);
    camera.up.set(0, 0, 1); // l'asse Z del modello è l'altezza
    camera.position.set(size * 0.5, -size * 0.95, size * 0.75 + height);

    const renderer = new THREE.WebGLRenderer({ antialias: true });
    renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
    el.appendChild(renderer.domElement);

    const controls = new OrbitControls(camera, renderer.domElement);
    controls.target.set(size / 2, size / 2, height * 0.3);
    controls.enableDamping = true;

    scene.add(new THREE.HemisphereLight(0xffffff, 0x8a9096, 1.2));
    const sun = new THREE.DirectionalLight(0xffffff, 1.8);
    sun.position.set(size * 0.3, -size * 0.5, size);
    scene.add(sun);

    const geoms: THREE.BufferGeometry[] = [];
    const mats: THREE.Material[] = [];
    for (const p of parts) {
      const g = new THREE.BufferGeometry();
      g.setAttribute("position", new THREE.BufferAttribute(new Float32Array(decode(p.positions)), 3));
      g.setIndex(new THREE.BufferAttribute(new Uint32Array(decode(p.indices)), 1));
      const m = new THREE.MeshStandardMaterial({ color: p.color, flatShading: true, roughness: 0.85, metalness: 0 });
      scene.add(new THREE.Mesh(g, m));
      geoms.push(g);
      mats.push(m);
    }

    const resize = () => {
      const w = el.clientWidth;
      const h = el.clientHeight;
      renderer.setSize(w, h);
      camera.aspect = w / Math.max(h, 1);
      camera.updateProjectionMatrix();
    };
    const ro = new ResizeObserver(resize);
    ro.observe(el);
    resize();

    let raf = 0;
    const loop = () => {
      controls.update();
      renderer.render(scene, camera);
      raf = requestAnimationFrame(loop);
    };
    loop();

    return () => {
      cancelAnimationFrame(raf);
      ro.disconnect();
      controls.dispose();
      geoms.forEach((g) => g.dispose());
      mats.forEach((m) => m.dispose());
      renderer.dispose();
      if (renderer.domElement.parentNode === el) el.removeChild(renderer.domElement);
    };
  }, [parts, size, height]);

  return <div ref={ref} className="viewer" />;
}
