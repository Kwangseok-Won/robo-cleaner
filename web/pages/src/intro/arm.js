// The arm as recorded by scripts/record_intro.py. This needs no browser, so tests can use it.
import { Group, MathUtils } from "three";

export function buildArm(links) {
  const root = new Group();
  const bodies = {}, joints = [];
  for (const link of links) {
    const frame = new Group();
    frame.position.fromArray(link.at);
    frame.quaternion.fromArray(link.turn);
    const turned = new Group(); // every joint turns about the z axis of its body
    frame.add(turned);
    (bodies[link.parent] ?? root).add(frame);
    bodies[link.name] = turned;
    if (link.joint !== null) joints[link.joint] = turned;
  }
  const pose = (angles) => angles.forEach((angle, i) => (joints[i].rotation.z = angle));
  return { root, bodies, pose };
}

export const lastSecond = (move) => (move.joints.length - 1) * move.step_s;

export function anglesAt(move, seconds) {
  const place = MathUtils.clamp(seconds / move.step_s, 0, move.joints.length - 1);
  const before = Math.floor(place);
  const after = Math.min(before + 1, move.joints.length - 1);
  return move.joints[before].map((angle, i) =>
    MathUtils.lerp(angle, move.joints[after][i], place - before));
}

export const stageAt = (move, seconds) => move.stages.findLast(([, start]) => start <= seconds)[0];
