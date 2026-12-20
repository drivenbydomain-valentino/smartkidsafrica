import * as THREE from "https://cdn.jsdelivr.net/npm/three@0.170.0/build/three.module.js";

export function mountCountdownOrb(canvasId, ratio = 1.0) {
  const canvas = document.getElementById(canvasId);
  if (!canvas || (navigator.deviceMemory && navigator.deviceMemory <= 2)) return;
  try {
    const renderer = new THREE.WebGLRenderer({ canvas, alpha: true, antialias: true });
    renderer.setSize(canvas.clientWidth || 72, canvas.clientHeight || 72, false);
    const scene = new THREE.Scene();
    const camera = new THREE.PerspectiveCamera(45, 1, 0.1, 10);
    camera.position.z = 3;

    const color = ratio > 0.4 ? 0x15803d : ratio > 0.15 ? 0xffd21f : 0xe91e63;
    const ring = new THREE.Mesh(
      new THREE.TorusGeometry(0.9, 0.14, 16, 48),
      new THREE.MeshBasicMaterial({ color })
    );
    scene.add(ring);

    canvas.addEventListener("webglcontextlost", (e) => e.preventDefault(), false);
    let raf;
    const tick = () => {
      ring.rotation.y += 0.025;
      ring.rotation.x += 0.01;
      renderer.render(scene, camera);
      raf = requestAnimationFrame(tick);
    };
    tick();
    return () => cancelAnimationFrame(raf);
  } catch (_) {
    // Graceful CSS fallback on constrained devices
  }
}

export function startPersistentTimer(attemptId, deadlineIso, displayEl, onExpire) {
  const key = `sk_cbt_deadline_${attemptId}`;
  const stored = localStorage.getItem(key);
  const deadlineMs = stored ? Number(stored) : Date.parse(deadlineIso);
  localStorage.setItem(key, String(deadlineMs));

  const interval = setInterval(() => {
    const rem = Math.max(0, Math.floor((deadlineMs - Date.now()) / 1000));
    const h = String(Math.floor(rem / 3600)).padStart(2, "0");
    const m = String(Math.floor((rem % 3600) / 60)).padStart(2, "0");
    const s = String(rem % 60).padStart(2, "0");
    if (displayEl) displayEl.textContent = `${h}:${m}:${s}`;
    if (rem <= 0) {
      clearInterval(interval);
      localStorage.removeItem(key);
      if (typeof onExpire === "function") onExpire();
    }
  }, 500);
  return () => clearInterval(interval);
}