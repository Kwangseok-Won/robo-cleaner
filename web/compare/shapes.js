// The shapes of a compiled MuJoCo model in three.js. The log page of web/pages draws them as well.
import * as THREE from "three";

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

// As MuJoCo does it: the colour that a shape was given itself comes before that of its material.
function colourOf(model, id) {
  const own = [...model.geom_rgba.subarray(4 * id, 4 * id + 4)], mat = model.geom_matid[id];
  return mat < 0 || own.some((part, i) => part !== [0.5, 0.5, 0.5, 1][i]) ? own : [...model.mat_rgba.subarray(4 * mat, 4 * mat + 4)];
}

// Everything that a camera sees, one mesh for every shape of the model.
export function objects(mj, model) {
  const types = mj.mjtGeom;
  const roles = mj.mjtTextureRole;
  const objects = new THREE.Group();
  for (let i = 0; i < model.ngeom; i++) {
    // SO-101 collision proxies (3, 4) and the room floor are outside this view.
    const type = model.geom_type[i];
    const colour = colourOf(model, i);
    if (model.geom_group[i] > 2 || type === types.mjGEOM_PLANE.value || !colour[3]) continue;
    const [x, y, z] = model.geom_size.subarray(3 * i, 3 * i + 3);
    let geometry;
    if (type === types.mjGEOM_MESH.value) geometry = robotMesh(model, model.geom_dataid[i]);
    else if (type === types.mjGEOM_BOX.value) geometry = new THREE.BoxGeometry(2*x, 2*y, 2*z);
    else if (type === types.mjGEOM_CYLINDER.value) {
      geometry = new THREE.CylinderGeometry(x, x, 2*y, 32).rotateX(Math.PI / 2);
    } else if (type === types.mjGEOM_SPHERE.value) geometry = new THREE.SphereGeometry(x);
    else throw Error("Unsupported visual geometry " + type);

    const mat = model.geom_matid[i];
    const color = new THREE.Color().fromArray(colour).convertSRGBToLinear();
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

// Put them where MuJoCo has them now.
export function place(group, { geom_xpos: positions, geom_xmat: r }) {
  for (const mesh of group.children) {
    const id = mesh.userData.id, a = id * 9;
    // MuJoCo stores row-major rotations, Matrix4.set accepts row-major arguments.
    mesh.matrixAutoUpdate = false;
    mesh.matrix.set(r[a], r[a+1], r[a+2], positions[3*id],
                    r[a+3], r[a+4], r[a+5], positions[3*id+1],
                    r[a+6], r[a+7], r[a+8], positions[3*id+2],
                    0, 0, 0, 1);
    mesh.matrixWorldNeedsUpdate = true;
  }
}

// A lamp above the desk with its shadows, and the light of the room.
export function lights(target) {
  const lamp = new THREE.DirectionalLight(0xfff6e6, 2.6);
  lamp.position.set(0.5, -0.35, 1.4);
  lamp.target.position.copy(target);
  lamp.castShadow = true;
  lamp.shadow.mapSize.set(1024, 1024);
  lamp.shadow.normalBias = 0.0007;
  lamp.shadow.bias = -0.0003;
  Object.assign(lamp.shadow.camera, { left: -0.55, right: 0.55, bottom: -0.55, top: 0.55, near: 0.1, far: 2 });
  lamp.shadow.camera.updateProjectionMatrix();
  return [lamp, lamp.target, new THREE.HemisphereLight(0xf6fbff, 0x9eafc2, 1.7)];
}
