// Reconstruct every physics sample, including samples skipped during playback.
import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { readFile } from "node:fs/promises";
import init from "@mujoco/mujoco";

const file = name => readFile(new URL("../../results/compare/" + name, import.meta.url));
const [mj, binary, json] = await Promise.all([init(), file("model.mjb"), file("compare.json")]);
const pair = JSON.parse(json);
assert.equal(pair.version, mj.mj_versionString());
assert.equal(createHash("sha256").update(binary).digest("hex"), pair.model_sha256);
const vfs = new mj.MjVFS();
vfs.addBuffer("model.mjb", binary);
const model = mj.MjModel.mj_loadModel("model.mjb", vfs);
vfs.delete();
const data = new mj.MjData(model);
const boxId = mj.mj_name2id(model, mj.mjtObj.mjOBJ_GEOM.value, "box");
const tipId = mj.mj_name2id(model, mj.mjtObj.mjOBJ_SITE.value, "gripperframe");
assert.ok(boxId >= 0 && tipId >= 0);
assert.deepEqual(pair.episodes.map(e => e.outcome), ["success", "failure"]);
for (const { episode_id, frames, elapsed_s, events, outcome } of pair.episodes) {
  let boxError = 0, tipError = 0;
  assert.equal(events.at(-1).outcome, outcome);
  assert.equal(frames.at(-1).t, elapsed_s);
  for (const [i, { qpos, t, box, tip }] of frames.entries()) {
    assert.equal(qpos.length, model.nq);
    assert.ok(Math.abs(t - i * model.opt.timestep) < 1e-9);
    data.qpos.set(qpos);
    data.time = t;
    mj.mj_forward(model, data);
    for (let k = 0; k < 3; k++) {
      boxError = Math.max(boxError, Math.abs(data.geom_xpos[3 * boxId + k] - box[k]));
      tipError = Math.max(tipError, Math.abs(data.site_xpos[3 * tipId + k] - tip[k]));
    }
  }
  assert.ok(Math.max(boxError, tipError) < 1e-6);
  console.log(episode_id, frames.length, "samples, max error (m)", {boxError, tipError});
}
const [success, failure] = pair.episodes;
const stopped = failure.frames.at(-1);
const carried = success.frames.find(frame => frame.t === stopped.t);
assert.equal(carried.stage, "carry");
assert.equal(stopped.stage, "carry");
assert.equal(carried.jaws, 2);
assert.ok(stopped.jaws < 2);
console.log("PASS MuJoCo WASM", pair.version, "grip at", stopped.t, carried.jaws, stopped.jaws);
data.delete();
model.delete();
