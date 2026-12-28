import * as THREE from "three";
import { OrbitControls } from "/vendor/OrbitControls.js";

// The MJB contains the compiled mesh coordinates and local triangle indices.
function robotMesh(m, id) {
  const v = 3 * m.mesh_vertadr[id];
  const f = 3 * m.mesh_faceadr[id];
  const vertices = m.mesh_vert.slice(v, v + 3 * m.mesh_vertnum[id]);
  const faces = m.mesh_face.slice(f, f + 3 * m.mesh_facenum[id]);
  const geometry = new THREE.BufferGeometry();
  geometry.setAttribute("position", new THREE.BufferAttribute(vertices, 3));
  geometry.setIndex(new THREE.BufferAttribute(new Uint32Array(faces), 1));
  geometry.computeVertexNormals();
  return geometry;
}

function markerTexture(m, id) {
  const width = m.tex_width[id], height = m.tex_height[id];
  const rgba = new Uint8Array(4 * width * height);
  const pixels = m.tex_data;
  let offset = m.tex_adr[id];
  for (let i = 0; i < rgba.length; i += 4) {
    rgba.set(pixels.subarray(offset, offset + 3), i);
    rgba[i + 3] = 255;
    offset += m.tex_nchannel[id];
  }
  const map = new THREE.DataTexture(rgba, width, height);
  map.flipY = true;
  map.generateMipmaps = true;
  map.minFilter = THREE.LinearMipmapLinearFilter;
  map.needsUpdate = true;
  return map;
}

function objects(mj, model) {
  const types = mj.mjtGeom;
  const roles = mj.mjtTextureRole;
  const objects = new THREE.Group();
  for (let i = 0; i < model.ngeom; i++) {
    // SO-101 collision proxies (3, 4) and the room floor are outside this view.
    const type = model.geom_type[i];
    if (model.geom_group[i] > 2 || type === types.mjGEOM_PLANE.value) continue;
    const [x, y, z] = model.geom_size.subarray(3 * i, 3 * i + 3);
    let geometry;
    if (type === types.mjGEOM_MESH.value) geometry = robotMesh(model, model.geom_dataid[i]);
    else if (type === types.mjGEOM_BOX.value) geometry = new THREE.BoxGeometry(2*x, 2*y, 2*z);
    else if (type === types.mjGEOM_CYLINDER.value) {
      geometry = new THREE.CylinderGeometry(x, x, 2*y, 32).rotateX(Math.PI / 2);
    } else if (type === types.mjGEOM_SPHERE.value) geometry = new THREE.SphereGeometry(x);
    else throw Error("Unsupported visual geometry " + type);

    const mat = model.geom_matid[i];
    const color = new THREE.Color().fromArray(mat < 0 ? model.geom_rgba : model.mat_rgba, 4 * (mat < 0 ? i : mat));
    color.convertSRGBToLinear();
    const rgb = roles.mjNTEXROLE.value * mat + roles.mjTEXROLE_RGB.value;
    const texture = mat < 0 ? -1 : model.mat_texid[rgb];
    const mesh = new THREE.Mesh(geometry, new THREE.MeshPhongMaterial({
      color, map: texture < 0 ? null : markerTexture(model, texture),
      specular: 0x151a20, shininess: 26,
    }));
    mesh.userData.id = i;
    mesh.castShadow = z > 0.001 || type === types.mjGEOM_MESH.value;
    mesh.receiveShadow = true;
    objects.add(mesh);
  }
  return objects;
}

function setupView(panel, episode, assets, camera, target, redraw) {
  const canvas = panel.querySelector("canvas");
  const tag = panel.querySelector(".target");
  const renderer = new THREE.WebGLRenderer({ canvas, alpha: true, antialias: true });
  renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
  renderer.shadowMap.enabled = true;
  renderer.shadowMap.type = THREE.PCFSoftShadowMap;
  const scene = new THREE.Scene();
  const group = assets.clone();
  const lamp = new THREE.DirectionalLight(0xfff6e6, 2.6);
  lamp.position.set(0.5, -0.35, 1.4);
  lamp.target.position.copy(target);
  lamp.castShadow = true;
  lamp.shadow.mapSize.set(1024, 1024);
  lamp.shadow.normalBias = 0.0007;
  lamp.shadow.bias = -0.0003;
  Object.assign(lamp.shadow.camera, { left: -0.55, right: 0.55, bottom: -0.55, top: 0.55, near: 0.1, far: 2 });
  lamp.shadow.camera.updateProjectionMatrix();
  scene.add(group, lamp, lamp.target, new THREE.HemisphereLight(0xf6fbff, 0x9eafc2, 1.7));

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
      const positions = data.geom_xpos, rotations = data.geom_xmat;
      for (const mesh of group.children) {
        const id = mesh.userData.id;
        const a = id * 9, r = rotations;
        // MuJoCo stores row-major rotations, Matrix4.set accepts row-major arguments.
        mesh.matrixAutoUpdate = false;
        mesh.matrix.set(r[a], r[a+1], r[a+2], positions[3*id],
                        r[a+3], r[a+4], r[a+5], positions[3*id+1],
                        r[a+6], r[a+7], r[a+8], positions[3*id+2],
                        0, 0, 0, 1);
        mesh.matrixWorldNeedsUpdate = true;
      }
      label.fromArray(positions, marker * 3);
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
