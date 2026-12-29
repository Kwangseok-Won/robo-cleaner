import { Canvas } from "@react-three/fiber";
import { Component, Suspense, useReducer, useRef, useState } from "react";
import { createRoot } from "react-dom/client";
import licence from "../../../../models/robotstudio_so101/LICENSE?raw";
import { Tip } from "../Tip.jsx";
import Scene from "./Scene.jsx";
import scene from "./scene.json";
import { BINS, distance, isFull, nextBin, reduce, say, start } from "./state.js";

const STEPS = { look: "사진", reach: "접근", grip: "집기", carry: "운반", place: "놓기", home: "복귀" };
const height = Math.round(1000 * (scene.camera.at[2] - scene.desk.at[2] - scene.desk.half[2]));
const HINTS = {
  camera: ["카메라", `상판에서 ${height}mm 위에 있습니다. 로봇은 집기 전에 찍은 사진 한 장으로 상자와 수납장의 자리를 구합니다.`],
  desk: ["상판 마커", "자리를 미리 재어 둔 마커가 네 개 있습니다. 사진에 찍힌 모서리를 이 자리와 맞춰 카메라의 위치와 방향을 구합니다."],
  rim: ["수납장 번호", "테두리에 붙인 마커로 번호를 읽습니다. 바닥에 붙이면 담긴 상자에 가려집니다."],
  floor: ["바닥 격자", `흑백 격자 ${scene.floor.cells ** 2}칸이 모두 보여야 빈 곳으로 봅니다. 상자가 가린 곳은 고르지 않습니다.`],
  jaws: ["집게", "맨 위 상자만 집어 수직으로 듭니다. 아래 상자는 건드리지 않습니다."],
};

class Boundary extends Component {
  state = {};
  static getDerivedStateFromError() { return { failed: true }; }
  render() { return this.state.failed ? this.props.fallback : this.props.children; }
}

function Intro() {
  const [state, act] = useReducer(reduce, undefined, start);
  const [ready, setReady] = useState(false);
  const [open, setOpen] = useState(null);
  const skip = useRef(null), elements = useRef({}), moved = useRef(null);
  const label = (name) => (element) => { elements.current[name] = element; };
  const busy = Boolean(state.order);
  const next = busy ? state.order.bin : nextBin(state);
  const go = (event) => {
    if (event.detail > 1) return; // the second press of a double click must not skip the move
    if (busy) skip.current(); else act({ type: "ask" });
  };
  return (
    <>
      <div className="stage" role="group" aria-label="책상 위의 SO-101, 상자와 수납장 세 개">
        <Canvas shadows flat frameloop="demand" dpr={[1, 2]} camera={{ fov: 36, near: 0.1, far: 8, up: [0, 0, 1] }}>
          <Suspense fallback={null}>
            <Scene
              state={state} act={act} skip={skip} elements={elements} moved={moved}
              looking={open === "camera"} onReady={() => setReady(true)}
            />
          </Suspense>
        </Canvas>
        {ready ? (
          <div className="labels">
            {BINS.map((bin) => (
              <div key={bin} ref={label(bin)}>
                <span className="number" aria-hidden="true" data-state={isFull(state, bin) ? "full" : bin === next ? "next" : "empty"}>
                  <b>{bin}</b>{isFull(state, bin) ? "참" : `${Math.round(1000 * distance(bin))}mm`}
                </span>
              </div>
            ))}
            {Object.entries(HINTS).map(([key, [name, text]]) => (
              <div key={key} ref={label(key)} style={{ zIndex: open === key ? 2 : 1 }}>
                <Tip name={name} open={open === key} moved={moved} onOpen={(yes) => setOpen((now) => (yes ? key : now === key ? null : now))}>{text}</Tip>
              </div>
            ))}
          </div>
        ) : <p className="wait">Scene을 불러오는 중입니다.</p>}
      </div>
      <div className="report">
        <p className="say" role="status">{ready && say(state)}</p>
        <ol className="steps" aria-label="진행 단계">
          {Object.entries(STEPS).map(([key, name]) => (
            <li key={key} aria-current={state.step === key ? "step" : undefined}>{name}</li>
          ))}
        </ol>
      </div>
      <div className="bar">
        <button type="button" className="go" disabled={!ready} onClick={go}>
          {busy ? "끝까지 건너뛰기" : "로봇에게 맡기기"}
        </button>
        <span role="group" aria-label="수납장 채우기와 비우기">
          {BINS.map((bin) => (
            <button key={bin} type="button" disabled={!ready || busy} onClick={() => act({ type: "toggle", bin })}>
              {bin}번 {isFull(state, bin) ? "비우기" : "채우기"}
            </button>
          ))}
        </span>
        <button type="button" disabled={!ready} onClick={() => act({ type: "reset" })}>처음으로</button>
      </div>
    </>
  );
}

// The meshes go wherever these pages go, and so must their licence.
document.querySelector(".licence pre").textContent = licence;

const sorry = (text) => <p className="wait" role="alert">{text}</p>;
const drawable = document.createElement("canvas").getContext("webgl2");
createRoot(document.querySelector("#scene")).render(drawable ? (
  <Boundary fallback={sorry("Scene을 불러오지 못했습니다. 새로 고침을 눌러 다시 시도해 주세요.")}><Intro /></Boundary>
) : sorry("이 브라우저에서는 3D Scene을 그릴 수 없습니다. WebGL 2를 지원하는 브라우저로 열어 주세요."));
