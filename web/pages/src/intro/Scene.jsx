import { useFrame, useLoader, useThree } from "@react-three/fiber";
import { CuboidCollider, Physics, RigidBody, useBeforePhysicsStep, useRapier } from "@react-three/rapier";
import { memo, useEffect, useLayoutEffect, useMemo, useRef } from "react";
import {
  BufferGeometry, CanvasTexture, Color, DoubleSide, Euler, Float32BufferAttribute, MathUtils,
  Matrix4, Mesh, MeshStandardMaterial, Quaternion, SRGBColorSpace, Vector3,
} from "three";
import { OrbitControls } from "three/addons/controls/OrbitControls.js";
import { STLLoader } from "three/addons/loaders/STLLoader.js";
import { anglesAt, buildArm, lastSecond, stageAt } from "./arm.js";
import scene from "./scene.json";
import { BINS } from "./state.js";

// Seconds, as in the experiment. With the usual 1/60 s, falling boxes went through the thin
// floors of the bins. AHEAD is how far a box looks for what it will hit, in metres. Without
// it, the next box pushes the tower aside.
const STEP = 0.005, AHEAD = 0.03;
const LOOK = 0.9, HOME = 1.5; // the photograph and the way back, which are not recorded
const NEAR = 0.015; // the jaws hold only a box whose middle is this near to the fingertip
const PART = {
  standby: "reach", unfold: "reach", prepare: "reach", approach: "reach", descend: "reach",
  close: "grip", hold: "grip", lift: "grip", carry: "carry", lower: "carry",
  release: "place", retreat: "place", settle: "place",
};
const BLUE = "#155cb3";
const paint = (rgb) => new Color().setRGB(...rgb, SRGBColorSpace);
const TEAL = paint(scene.boxes[1].colour);
const FOLDER = "../../../../models/robotstudio_so101/assets/";
const MESHES = import.meta.glob([
  "../../../../models/robotstudio_so101/assets/*.stl",
  "!../../../../models/robotstudio_so101/assets/*_part?_v1.stl", // shapes for collisions only
  "!../../../../models/robotstudio_so101/assets/moving_jaw_so101_gripper_v1.stl",
], { query: "?url", import: "default", eager: true });

const size = (half) => half.map((x) => 2 * x);
const top = scene.desk.at[2] + scene.desk.half[2];
const markers = Object.fromEntries(scene.markers.map((marker) => [marker.number, marker]));

// Black and white cells on paper. The first row is the upper edge.
function print(rows, paper = 1) {
  const cell = 32;
  const side = Math.round(rows.length * cell * paper);
  const edge = (side - rows.length * cell) / 2;
  const canvas = document.createElement("canvas");
  canvas.width = canvas.height = side;
  const pen = canvas.getContext("2d");
  pen.fillStyle = "#e9e9e6";
  pen.fillRect(0, 0, side, side);
  pen.fillStyle = "#16181a";
  rows.forEach((row, y) => [...row].forEach((bit, x) => {
    if (bit === "0") pen.fillRect(edge + x * cell, edge + y * cell, cell, cell);
  }));
  const texture = new CanvasTexture(canvas);
  texture.colorSpace = SRGBColorSpace;
  texture.anisotropy = 8;
  return texture;
}

function Paper({ rows, side, black = side, at }) {
  const texture = useMemo(() => print(rows, side / black), [rows, side, black]);
  return (
    <mesh position={at} receiveShadow>
      <planeGeometry args={[side, side]} />
      <meshStandardMaterial map={texture} roughness={0.9} polygonOffset polygonOffsetFactor={-2} />
    </mesh>
  );
}

const Marker = ({ number }) => {
  const { cells, paper, black, at } = markers[number];
  return <Paper rows={cells} side={paper} black={black} at={at} />;
};

function Solid({ at, half, color }) {
  return (
    <>
      <mesh position={at} castShadow receiveShadow>
        <boxGeometry args={size(half)} />
        <meshStandardMaterial color={color} roughness={0.7} />
      </mesh>
      <CuboidCollider args={half} position={at} friction={scene.boxes[0].friction} />
    </>
  );
}

function Desk() {
  const { at, half } = scene.desk;
  const legs = [[-1, -1], [-1, 1], [1, -1], [1, 1]];
  return (
    <RigidBody type="fixed" colliders={false}>
      <Solid at={at} half={half} color="#d8b98f" />
      {legs.map(([x, y]) => (
        <mesh key={`${x}${y}`} position={[at[0] + x * (half[0] - 0.03), at[1] + y * (half[1] - 0.03), 0.02]}>
          <boxGeometry args={[0.03, 0.03, 0.71]} />
          <meshStandardMaterial color="#8c98a3" roughness={0.6} />
        </mesh>
      ))}
      {scene.markers.filter((marker) => marker.on === "world").map(({ number }) => <Marker key={number} number={number} />)}
    </RigidBody>
  );
}

// Dark first, as in grid() of scripts/multi_bin.py: a cell is white when x + y is odd.
const FLOOR = Array.from({ length: scene.floor.cells }, (_, row) =>
  Array.from({ length: scene.floor.cells }, (_, x) => (x + scene.floor.cells - 1 - row) % 2).join(""));

function Bin({ number, chosen, dragged, onPress }) {
  const { at, parts } = scene.bins[number];
  const canvas = useThree((three) => three.gl.domElement);
  const point = (shape) => () => { canvas.style.cursor = shape; };
  return (
    <RigidBody type="fixed" colliders={false} position={at}>
      <group
        // A drag that turns the view also ends with a click, even where it began.
        onClick={(event) => { event.stopPropagation(); if (!dragged.current) onPress(number); }}
        onPointerOver={point("pointer")}
        onPointerOut={point("")}
      >
        {parts.map((part, i) => <Solid key={i} {...part} color={chosen ? "#7fb2ee" : "#d3d6dc"} />)}
        <Paper rows={FLOOR} side={scene.floor.cells * scene.floor.cell} at={[0, 0, scene.floor.top + 0.0001]} />
        <Marker number={number} />
      </group>
    </RigidBody>
  );
}

// Boxes from the visitor come down a little askew, each in its own way.
function begin({ id, place, falls }) {
  if (place === "lower" || place === "top") {
    const { at: [x, y, z], turn } = scene.boxes[place === "top" ? 1 : 0];
    return { at: [x, y, z + (falls ? 0.05 : 0)], turn };
  }
  const [x, y, z] = scene.bins[place].at;
  const tilt = 0.18 * Math.sin(1.7 * id);
  const turn = new Quaternion().setFromEuler(new Euler(tilt, -tilt / 2, 2.4 * id, "ZYX"));
  return { at: [x + 0.012 * Math.sin(id), y + 0.012 * Math.cos(1.3 * id), z + 0.17], turn: turn.toArray() };
}

const Box = memo(function Box({ box, marked, bodies }) {
  const body = useRef(null);
  const first = useMemo(() => begin(box), []); // the physics engine moves it from here on
  const { half, mass, friction } = scene.boxes[1];
  useEffect(() => {
    bodies.set(box.id, body.current);
    return () => { bodies.delete(box.id); };
  }, []);
  return (
    <RigidBody ref={body} colliders={false} position={first.at} quaternion={first.turn} softCcdPrediction={AHEAD}>
      <CuboidCollider args={half} mass={mass} friction={friction} />
      <mesh castShadow receiveShadow>
        <boxGeometry args={size(half)} />
        <meshStandardMaterial color={TEAL} roughness={0.6} />
      </mesh>
      {marked && <Marker number={5} />}
    </RigidBody>
  );
});

function Arm({ arm }) {
  const names = useMemo(() => [...new Set(scene.links.flatMap((link) => link.parts.map((part) => part.mesh)))], []);
  const shapes = useLoader(STLLoader, names.map((name) => MESHES[`${FOLDER}${name}.stl`]));
  useLayoutEffect(() => {
    const materials = {}; // one for each colour
    for (const { name, parts } of scene.links) {
      for (const part of parts) {
        const material = (materials[part.colour] ??= new MeshStandardMaterial({ color: paint(part.colour), roughness: 0.55 }));
        const mesh = new Mesh(shapes[names.indexOf(part.mesh)], material);
        mesh.position.fromArray(part.at);
        mesh.quaternion.fromArray(part.turn);
        mesh.castShadow = mesh.receiveShadow = true;
        arm.bodies[name].add(mesh);
      }
    }
  }, [shapes]);
  return <primitive object={arm.root} position={scene.arm.at} quaternion={scene.arm.turn} />;
}

const standby = scene.moves[BINS[0]].joints[0];
const still = { x: 0, y: 0, z: 0 };
const spot = new Vector3(), heading = new Quaternion(), scale = new Vector3(), pose = new Matrix4();

// On the floor of the bin. The physics engine lets a box sink in by less than a millimetre.
function isInside(bin, { x, y, z }) {
  const { at, parts: [floor] } = scene.bins[bin];
  const rest = at[2] + scene.floor.top + scene.boxes[1].half[2];
  return Math.abs(x - at[0]) < floor.half[0] && Math.abs(y - at[1]) < floor.half[1] && Math.abs(z - rest) < 0.0015;
}

// Moves the arm in the time of the physics engine, so a slow screen gets the same result.
function Robot({ arm, bodies, state, act, skip }) {
  const { rapier, step } = useRapier();
  const invalidate = useThree((three) => three.invalidate);
  const run = useRef(null);
  const { order } = state;

  useEffect(() => { arm.pose(standby); invalidate(); }, []);

  useBeforePhysicsStep(() => {
    const now = run.current;
    if (!now) return;
    now.seconds += STEP;
    invalidate();
    const show = (part) => {
      if (now.part !== part) act({ type: "step", step: part });
      now.part = part;
    };
    const seconds = now.seconds - LOOK;
    if (seconds < 0) return;
    if (now.bin === null) {
      run.current = null;
      return act({ type: "stopped" });
    }
    const move = scene.moves[now.bin], end = lastSecond(move);
    const box = bodies.get(now.box);
    if (seconds <= end) {
      const stage = stageAt(move, seconds);
      arm.pose(anglesAt(move, seconds));
      show(PART[stage]);
      if (["hold", "lift", "carry", "lower"].includes(stage)) {
        const hand = arm.bodies[scene.tip.on];
        hand.updateWorldMatrix(true, false);
        if (!now.grip) {
          const middle = box.translation();
          if (spot.fromArray(scene.tip.at).applyMatrix4(hand.matrixWorld).distanceTo(middle) > NEAR) return;
          pose.compose(spot.copy(middle), heading.copy(box.rotation()), scale.set(1, 1, 1));
          now.grip = hand.matrixWorld.clone().invert().multiply(pose);
          box.setBodyType(rapier.RigidBodyType.KinematicPositionBased, true);
        }
        pose.multiplyMatrices(hand.matrixWorld, now.grip).decompose(spot, heading, scale);
        box.setNextKinematicTranslation(spot);
        box.setNextKinematicRotation(heading);
      } else if (now.grip) {
        now.grip = null;
        box.setBodyType(rapier.RigidBodyType.Dynamic, true);
        box.setLinvel(still, true);
        box.setAngvel(still, true);
      }
      return;
    }
    if (now.part !== "home") act({ type: "placed", inside: isInside(now.bin, box.translation()) });
    show("home");
    const back = Math.min((seconds - end) / HOME, 1);
    const [first, last] = [move.joints[0], move.joints.at(-1)];
    arm.pose(last.map((angle, i) => MathUtils.lerp(angle, first[i], MathUtils.smoothstep(back, 0, 1))));
    if (back === 1) {
      run.current = null;
      act({ type: "home" });
    }
  });

  const finish = () => {
    for (let i = 0; run.current && i < 20 / STEP; i++) step(STEP);
  };
  useEffect(() => { skip.current = finish; });
  useEffect(() => {
    if (!order) return;
    run.current = { seconds: 0, bin: order.bin, box: state.marked, part: "look", grip: null };
    if (matchMedia("(prefers-reduced-motion: reduce)").matches) finish();
  }, [order]);
  return null;
}

// A phone on a stand at the edge of the desk, and the part of the desk that it sees.
function Phone({ on }) {
  const [x, y, z] = scene.camera.at;
  const [wide, high] = scene.camera.sees;
  const [faces, edges] = useMemo(() => {
    const corners = [[-1, -1], [1, -1], [1, 1], [-1, 1]].map(([a, b]) => [x + a * wide, y + b * high, top + 0.001]);
    const shape = (points) => new BufferGeometry().setAttribute("position", new Float32BufferAttribute(points.flat(), 3));
    const pairs = corners.map((corner, i) => [corner, corners[(i + 1) % 4]]);
    return [
      shape(pairs.flatMap(([a, b]) => [[x, y, z], a, b])),
      shape(pairs.flatMap(([a, b]) => [[x, y, z], a, a, b])),
    ];
  }, []);
  const pole = y + 0.46;
  const metal = <meshStandardMaterial color="#5d6b78" roughness={0.4} metalness={0.3} />;
  return (
    <>
      <mesh geometry={faces} visible={on} renderOrder={2}>
        <meshBasicMaterial color={BLUE} transparent opacity={0.13} side={DoubleSide} depthWrite={false} />
      </mesh>
      <lineSegments geometry={edges} renderOrder={2}>
        <lineBasicMaterial color={BLUE} transparent opacity={on ? 0.9 : 0.16} />
      </lineSegments>
      <mesh position={[x + 0.04, y, z + 0.006]} castShadow>
        <boxGeometry args={[0.15, 0.072, 0.009]} />
        <meshStandardMaterial color="#1d2935" roughness={0.35} />
      </mesh>
      <mesh position={[x, y, z]} rotation-x={Math.PI / 2}>
        <cylinderGeometry args={[0.007, 0.007, 0.004, 24]} />
        <meshStandardMaterial color="#86b6e8" roughness={0.2} />
      </mesh>
      <mesh position={[x + 0.04, (y + pole) / 2, z + 0.018]} castShadow>
        <boxGeometry args={[0.016, pole - y + 0.05, 0.014]} />
        {metal}
      </mesh>
      <mesh position={[x + 0.04, pole, (top + z) / 2]} castShadow>
        <boxGeometry args={[0.018, 0.018, z - top + 0.05]} />
        {metal}
      </mesh>
      <mesh position={[x + 0.04, pole, top + 0.006]} castShadow>
        <boxGeometry args={[0.09, 0.06, 0.012]} />
        {metal}
      </mesh>
    </>
  );
}

// The first view. A new scene comes back to it.
function View({ round, dragged }) {
  const { camera, gl, invalidate, size: { width, height } } = useThree();
  const orbit = useRef(null);
  // A tall scene shows as much from side to side as one of 4:5, or marks at the sides are outside.
  useLayoutEffect(() => {
    camera.zoom = Math.min(1, width / height / 0.8);
    camera.updateProjectionMatrix();
    invalidate();
  }, [camera, width, height]);
  useEffect(() => {
    const controls = (orbit.current = new OrbitControls(camera, gl.domElement));
    controls.enablePan = false;
    controls.maxPolarAngle = 1.5; // never from below the desk
    controls.minDistance = 0.5;
    controls.maxDistance = 4;
    controls.addEventListener("change", () => invalidate());
    // A finger that goes up or down scrolls the page, and one that goes sideways turns the view.
    // The browser needs about 15 pixels to tell, so nothing turns before that.
    const canvas = gl.domElement;
    canvas.style.touchAction = "pan-y";
    let from = null, undecided = false;
    const down = ({ isPrimary, pointerType, clientX, clientY }) => {
      if (!isPrimary) return;
      from = [clientX, clientY];
      dragged.current = false;
      undecided = pointerType === "touch";
      controls.rotateSpeed = undecided ? 0 : 1;
    };
    const move = ({ isPrimary, clientX, clientY }) => {
      if (!isPrimary || !from) return;
      const [right, below] = [Math.abs(clientX - from[0]), Math.abs(clientY - from[1])];
      if (Math.max(right, below) > 5) dragged.current = true;
      if (!undecided || Math.max(right, below) < 16) return;
      undecided = false;
      if (right > below) controls.rotateSpeed = 1;
    };
    canvas.addEventListener("pointerdown", down);
    canvas.addEventListener("pointermove", move, true);
    return () => {
      canvas.removeEventListener("pointerdown", down);
      canvas.removeEventListener("pointermove", move, true);
      controls.dispose();
    };
  }, [camera, gl]);
  useEffect(() => {
    orbit.current.target.set(0.12, 0.05, 0.67);
    camera.position.set(1.14, -0.19, 1.37);
    orbit.current.update();
    invalidate();
  }, [round]);
  return null;
}

// Puts the numbers and explanations of the page above their places in the scene. Who zooms
// in leaves some of them outside. Those are hidden, so the keyboard does not go there.
function Labels({ places, elements, moved }) {
  const { camera, size: { width, height } } = useThree();
  useFrame(() => {
    camera.updateMatrixWorld();
    for (const [name, place] of Object.entries(places)) {
      const element = elements.current[name];
      if (!element) continue;
      spot.fromArray(typeof place === "function" ? place() : place).project(camera);
      element.style.transform = `translate(${(spot.x + 1) * width / 2}px, ${(1 - spot.y) * height / 2}px)`;
      element.style.visibility = Math.abs(spot.x) > 1 || Math.abs(spot.y) > 1 ? "hidden" : "";
    }
    moved.current?.(); // the open explanation
  });
  return null;
}

function Ready({ onReady }) {
  useEffect(onReady, []);
  return null;
}

export default function Scene({ state, act, skip, looking, elements, moved, onReady }) {
  const arm = useMemo(() => buildArm(scene.links), []);
  const bodies = useMemo(() => new Map(), []);
  const dragged = useRef(false); // the last press on the scene moved, so it is no press on a bin
  const places = useMemo(() => {
    const beside = ([x, y, z], [a, b, c]) => [x + a, y + b, z + c];
    const above = (number, offset) => {
      const { on, at } = markers[number];
      return beside(beside(scene.bins[on]?.at ?? [0, 0, 0], at), offset);
    };
    const world = (object, offset) => () => {
      object.updateWorldMatrix(true, false);
      return spot.set(...offset).applyMatrix4(object.matrixWorld).toArray();
    };
    return {
      6: beside(scene.bins[6].at, [0.068, 0, 0]),
      7: beside(scene.bins[7].at, [-0.01, 0.115, 0]), // bin 8 is in front of it
      8: beside(scene.bins[8].at, [0.068, 0, 0]),
      camera: beside(scene.camera.at, [0.09, 0, 0]),
      desk: above(2, [0.034, 0.034, 0]),
      rim: above(6, [-0.02, -0.02, 0]),
      floor: beside(scene.bins[8].at, [0, 0, scene.floor.top]),
      jaws: world(arm.bodies[scene.tip.on], [0, 0, -0.06]),
    };
  }, []);
  const chosen = state.step && state.step !== "look" ? state.order?.bin : null;
  return (
    <>
      <ambientLight intensity={1.25} />
      <directionalLight
        position={[0.7, -0.55, 1.7]} intensity={2.3} color="#fff6e6" castShadow
        shadow-mapSize={[2048, 2048]} shadow-bias={-0.0004} shadow-normalBias={0.004}
        shadow-camera-left={-0.8} shadow-camera-right={0.8} shadow-camera-top={0.8} shadow-camera-bottom={-0.8}
        shadow-camera-near={0.2} shadow-camera-far={3}
      />
      <View round={state.round} dragged={dragged} />
      <Phone on={state.step === "look" || looking} />
      <Arm arm={arm} />
      <Physics
        gravity={[0, 0, -9.81]} timeStep={STEP} lengthUnit={0.05} colliders={false}
        interpolate={false} updateLoop="independent"
      >
        <Desk />
        {BINS.map((bin) => (
          <Bin
            key={bin} number={bin} chosen={bin === chosen} dragged={dragged}
            onPress={(number) => act({ type: "toggle", bin: number })}
          />
        ))}
        <group key={state.round}>
          {state.boxes.map((box) => <Box key={box.id} box={box} marked={box.id === state.marked} bodies={bodies} />)}
          <Robot arm={arm} bodies={bodies} state={state} act={act} skip={skip} />
        </group>
      </Physics>
      <Labels places={places} elements={elements} moved={moved} />
      <Ready onReady={onReady} />
    </>
  );
}
