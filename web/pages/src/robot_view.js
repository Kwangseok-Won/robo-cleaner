// The robot and its desk in 3D, on every page that has its poses. Where the parts are at a pose, MuJoCo works out
// here, with the very model that the robot used.
import initialize from "@mujoco/mujoco";
import engine from "@mujoco/mujoco/mujoco.wasm?url";
import { PerspectiveCamera, Scene, Vector3, WebGLRenderer, PCFSoftShadowMap } from "three";
import { lights, objects, place } from "../../compare/shapes.js";
import { orbit } from "./orbit.js";

let started;
export function mujoco() {
  started ??= initialize({ locateFile: () => engine });
  started.catch(() => { started = undefined; }); // the next one tries again
  return started;
}

// A model has some 70 MB. MjVFS.addBuffer() would take them byte by byte, for many seconds.
export function modelOf(mj, bytes) {
  const file = "/model.mjb", none = new mj.MjVFS();
  mj.FS.writeFile(file, new Uint8Array(bytes), { canOwn: true });
  try { return mj.MjModel.mj_loadModel(file, none); } finally { none.delete(); mj.FS.unlink(file); }
}

const MIDDLE = new Vector3(0.126, 0, 0.496); // of what happens on the desk, in metres
// From above it looks as in the photographs: ahead of the robot is on the right.
export const VIEWS = { 비스듬히: [0.765, -0.316, 0.967], 위에서: [0.126, -0.001, 1.36], 옆에서: [0.126, -0.84, 0.62], 앞에서: [0.97, 0, 0.62] };
export const FIRST = Object.keys(VIEWS)[0];

export function viewOf(canvas) {
  const renderer = new WebGLRenderer({ canvas, alpha: true, antialias: true });
  renderer.setPixelRatio(Math.min(devicePixelRatio, 2));
  renderer.shadowMap.enabled = true;
  renderer.shadowMap.type = PCFSoftShadowMap;
  const scene = new Scene();
  scene.add(...lights(MIDDLE));
  const camera = new PerspectiveCamera(40, 1, 0.01, 5);
  camera.up.set(0, 0, 1);
  const { controls, end } = orbit(camera, canvas);
  controls.minDistance = 0.15;
  controls.maxDistance = 2;
  controls.target.copy(MIDDLE);
  const draw = () => {
    const { clientWidth, clientHeight } = canvas;
    if (!clientWidth || !clientHeight) return;
    renderer.setSize(clientWidth, clientHeight, false);
    camera.aspect = clientWidth / clientHeight;
    camera.updateProjectionMatrix();
    renderer.render(scene, camera);
  };
  controls.addEventListener("change", draw);
  canvas.addEventListener("webglcontextrestored", draw); // the graphics driver has started again
  const watch = new ResizeObserver(() => requestAnimationFrame(draw)); // drawing gives the canvas another size
  watch.observe(canvas);
  let mj, model, data, parts, box, tip;
  const clear = () => {
    if (parts) scene.remove(parts);
    for (const { geometry, material } of parts?.children ?? []) { geometry.dispose(); material.map?.dispose(); material.dispose(); }
    data?.delete();
    model?.delete();
    model = data = parts = undefined;
  };
  return {
    // Take another scene in place of the last one. The view deletes its model when it needs it no more.
    set(library, next) {
      clear();
      [mj, model] = [library, next];
      data = new mj.MjData(model);
      parts = objects(mj, model);
      parts.visible = false; // without a pose all of them would lie in one heap
      scene.add(parts);
      const { mjOBJ_GEOM, mjOBJ_SITE } = mj.mjtObj;
      box = 3 * mj.mj_name2id(model, mjOBJ_GEOM.value, "box");
      tip = 3 * mj.mj_name2id(model, mjOBJ_SITE.value, "gripperframe");
    },
    from(name) { camera.position.set(...VIEWS[name]); controls.update(); draw(); },
    // Where the box and the fingertip are at a pose, without drawing it. One with fewer numbers is no pose of this model,
    // and would leave a part of the last one.
    placesAt(qpos) {
      if (qpos?.length !== model.nq) return {};
      data.qpos.set(qpos);
      mj.mj_kinematics(model, data);
      return { box: [...data.geom_xpos.subarray(box, box + 3)], tip: [...data.site_xpos.subarray(tip, tip + 3)] };
    },
    show(qpos) {
      data.qpos.set(qpos);
      mj.mj_kinematics(model, data);
      place(parts, data);
      parts.visible = true;
      draw();
    },
    end() {
      watch.disconnect();
      end();
      clear();
      renderer.dispose();
      renderer.forceContextLoss(); // a browser allows only some of them at once
    },
  };
}
