import * as THREE from "three";
import { lights, objects, place } from "/shapes.js";
import { OrbitControls } from "/vendor/OrbitControls.js";

function setupView(panel, episode, assets, camera, target, redraw) {
  const canvas = panel.querySelector("canvas");
  const tag = panel.querySelector(".target");
  const renderer = new THREE.WebGLRenderer({ canvas, alpha: true, antialias: true });
  renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
  renderer.shadowMap.enabled = true;
  renderer.shadowMap.type = THREE.PCFSoftShadowMap;
  const scene = new THREE.Scene();
  const group = assets.clone();
  scene.add(group, ...lights(target));

  const trace = new THREE.BufferGeometry().setFromPoints(
    episode.frames.map(({box}) => new THREE.Vector3(...box))
  );
  const path = new THREE.Line(trace, new THREE.LineBasicMaterial({
    color: episode.outcome === "success" ? 0x006b59 : 0xb6370e,
    depthTest: false, transparent: true,
  }));
  scene.add(path);
  const controls = new OrbitControls(camera, canvas);
  controls.enablePan = false;
  controls.minDistance = 0.15;
  controls.maxDistance = 2;
  controls.maxPolarAngle = Math.PI * 0.49;
  controls.target.copy(target);
  controls.update();
  controls.saveState();
  controls.addEventListener("change", redraw);
  const label = new THREE.Vector3();
  new ResizeObserver(redraw).observe(canvas);

  return {
    controls,
    update(data, marker, index) {
      place(group, data);
      label.fromArray(data.geom_xpos, marker * 3);
      trace.setDrawRange(0, index + 1);
    },
    render(showPath) {
      const w = canvas.clientWidth, h = canvas.clientHeight;
      if (!w || !h) return;
      const ratio = renderer.getPixelRatio();
      if (canvas.width !== Math.floor(ratio * w) || canvas.height !== Math.floor(ratio * h)) {
        renderer.setSize(w, h, false);
      }
      camera.aspect = w / h;
      camera.updateProjectionMatrix();
      path.visible = showPath;
      renderer.render(scene, camera);
      const p = label.clone().project(camera);
      tag.hidden = Math.abs(p.z) > 1;
      tag.style.left = (1 + p.x) * 50 + "%";
      tag.style.top = (1 - p.y) * 50 + "%";
    },
  };
}

export function replay(mj, model, entries, checkbox) {
  const data = new mj.MjData(model);
  const assets = objects(mj, model);
  const marker = mj.mj_name2id(model, mj.mjtObj.mjOBJ_GEOM.value, "marker_8");
  const box = mj.mj_name2id(model, mj.mjtObj.mjOBJ_GEOM.value, "box");
  const tip = mj.mj_name2id(model, mj.mjtObj.mjOBJ_SITE.value, "gripperframe");
  if (Math.min(marker, box, tip) < 0) throw Error("Missing SO-101 or bin geometry");
  const target = new THREE.Vector3(0.126, 0, 0.496);
  const camera = new THREE.PerspectiveCamera(40, 1, 0.01, 5);
  camera.up.set(0, 0, 1);
  camera.position.set(0.765, -0.316, 0.967);
  const draw = () => views.forEach(view => view.render(checkbox.checked));
  const views = entries.map(({panel, episode}) => setupView(panel, episode, assets, camera, target, draw));
  const previous = [];
  checkbox.addEventListener("change", draw);

  return {
    reset() { views[0].controls.reset(); },
    show(indices) {
      for (const [i, index] of indices.entries()) {
        if (previous[i] === index) continue;
        const frame = entries[i].episode.frames[index];
        data.qpos.set(frame.qpos);
        data.time = frame.t;
        mj.mj_forward(model, data);
        // Check both positions before drawing the actual WASM transforms.
        for (let j = 0; j < 3; j++) {
          if (!(Math.abs(data.geom_xpos[box*3+j] - frame.box[j]) < 1e-6 &&
                Math.abs(data.site_xpos[tip*3+j] - frame.tip[j]) < 1e-6)) {
            throw Error("Recorded and reconstructed poses differ at " + frame.t + " s");
          }
        }
        views[i].update(data, marker, index);
        views[i].render(checkbox.checked);
        previous[i] = index;
      }
    },
  };
}
