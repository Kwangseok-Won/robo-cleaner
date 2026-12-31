// A desk with an arm that goes up and a red box, instead of the robot, for the pages that draw poses in 3D.
import initialize from "@mujoco/mujoco";
import { PerspectiveCamera, Vector3 } from "three";

export const ARM = `<mujoco><option timestep=".05"/><worldbody>
  <geom type="box" size=".45 .5 .02" pos=".126 0 .38" rgba=".9 .9 .9 1"/>
  <body pos="0 0 .45"><joint type="slide" axis="0 0 1"/><geom type="cylinder" size=".02 .05" rgba=".2 .3 .8 1"/><site name="gripperframe" pos="0 0 .06"/></body>
  <body><freejoint/><geom name="box" type="box" size=".03 .02 .02" rgba="1 0 0 1"/></body>
</worldbody></mujoco>`;
export const mujoco = initialize();
// Where every view looks from, see VIEWS in src/robot_view.js
export const EYES = { 비스듬히: [0.765, -0.316, 0.967], 위에서: [0.126, -0.001, 1.36], 옆에서: [0.126, -0.84, 0.62], 앞에서: [0.97, 0, 0.62] };

// The middle of all that is red in a drawing, in its pixels, how much that is, and how its longer side is turned.
export async function redIn(page, drawing) {
  const picture = (await drawing.screenshot({ animations: "disabled" })).toString("base64");
  return page.evaluate(async (data) => {
    const image = await createImageBitmap(await (await fetch(`data:image/png;base64,${data}`)).blob());
    const pen = new OffscreenCanvas(image.width, image.height).getContext("2d");
    pen.drawImage(image, 0, 0);
    const { data: rgb } = pen.getImageData(0, 0, image.width, image.height);
    const all = [];
    for (let i = 0; i < rgb.length; i += 4) if (rgb[i] > 110 && rgb[i + 1] < 70 && rgb[i + 2] < 70) all.push([(i / 4) % image.width, Math.floor(i / 4 / image.width)]);
    const mean = (of) => all.reduce((sum, one) => sum + of(...one), 0) / all.length, x = mean((u) => u), y = mean((_, v) => v);
    const turned = Math.atan2(2 * mean((u, v) => (u - x) * (y - v)), mean((u) => (u - x) ** 2) - mean((_, v) => (v - y) ** 2)) / 2;
    return { count: all.length, x, y, turned, width: image.width, height: image.height };
  }, picture);
}
// Where a point has to appear when somebody looks from there.
export function seenFrom(eye, [x, y, z], { width, height }) {
  const camera = new PerspectiveCamera(40, width / height, 0.01, 5);
  camera.up.set(0, 0, 1);
  camera.position.set(...eye);
  camera.lookAt(0.126, 0, 0.496);
  camera.updateMatrixWorld();
  const there = new Vector3(x, y, z).project(camera);
  return [(there.x + 1) / 2 * width, (1 - there.y) / 2 * height];
}
