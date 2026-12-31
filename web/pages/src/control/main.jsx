// Start, pause and stop the simulated robot, and turn its joints one by one. Only the server for development has
// this page, because scripts/web_control.py listens to this computer alone.
import { lazy, Suspense, useRef, useState } from "react";
import { Boundary } from "../boundary.jsx";
import { mount } from "../mount.js";
import { useHold, useRobot, useStop } from "./robot.js";
import { endOf, JOINTS, reasonOf, stateOf } from "./words.js";

const RobotView = lazy(() => import("./view.jsx"));
const clock = new Intl.DateTimeFormat("ko-KR", { hour: "2-digit", minute: "2-digit", second: "2-digit", hourCycle: "h23" });
const KEPT = 8; // of the newest commands

// Everything that somebody has asked for here, and what the program answered.
function Commands({ said }) {
  if (!said.length) return null;
  return (
    <section aria-label="보낸 명령">
      <h2>보낸 명령</h2>
      <ol className="said">
        {said.map(({ id, at, words, ok, answer }) => (
          <li key={id} data-refused={!ok || undefined}><time>{clock.format(at)}</time> {words}{answer && ` · ${answer}`}</li>
        ))}
      </ol>
    </section>
  );
}

function Episode({ view, free, tell }) {
  const [seed, setSeed] = useState("0"), [condition, setCondition] = useState("fixed"), [target, setTarget] = useState("");
  const may = (state) => free && view.state === state;
  const start = (event) => {
    event.preventDefault();
    tell(`시드 ${seed} 시작`, { do: "start", seed: Number(seed), condition, target: target ? Number(target) : null });
  };
  return (
    <form onSubmit={start} aria-label="에피소드">
      <h2>에피소드</h2>
      <label>시드 <input type="number" min="0" max="999999" step="1" required value={seed} onChange={({ target: { value } }) => setSeed(value)} /></label>
      <label>배치{" "}
        <select value={condition} onChange={({ target: { value } }) => setCondition(value)}>
          <option value="fixed">늘 같은 자리</option>
          <option value="layout">시드마다 다른 자리</option>
        </select>
      </label>
      <label>목적지{" "}
        <select value={target} onChange={({ target: { value } }) => setTarget(value)}>
          <option value="">로봇이 고름</option>
          {[6, 7, 8].map((bin) => <option key={bin} value={bin}>{bin}번</option>)}
        </select>
      </label>
      <button disabled={!may("ready")}>시작</button>
      {/* Two of them, or a double press would let the robot go on at once. */}
      <button type="button" disabled={!may("moving")} onClick={() => tell("잠깐 멈춤", { do: "pause" })}>잠깐 멈춤</button>
      <button type="button" disabled={!may("paused")} onClick={() => tell("이어서 하기", { do: "go on" })}>이어서 하기</button>
    </form>
  );
}

function ByHand({ view, free, hold }) {
  const able = free && ["ready", "turning"].includes(view.state);
  const key = (press) => ({ key: name, repeat }) => { if ([" ", "Enter"].includes(name) && !repeat) press(); };
  return (
    <section aria-label="조금씩 움직이기" className="hand">
      <h2>조금씩 움직이기</h2>
      <p>단추를 누르고 있는 동안만 움직입니다. 손을 떼면 바로 섭니다.</p>
      <table>
        <tbody>
          {JOINTS.map(([joint, name, ...ways], i) => (
            <tr key={joint}>
              <th scope="row">{name}<br /><code>{joint}</code></th>
              {ways.map(([where, way]) => {
                const press = () => hold(`${name} ${where}`, { joint, way, page: view.page, stops: view.stops });
                return (
                  <td key={where}>
                    <button type="button" disabled={!able} aria-label={`${name} ${where}`} onContextMenu={(event) => event.preventDefault()}
                      onPointerDown={({ button }) => { if (button === 0) press(); }} onKeyDown={key(press)}>{where}</button>
                  </td>
                );
              })}
              <td className="angle">{view?.qpos ? `${(view.qpos[i] * 180 / Math.PI).toFixed(1)}°` : ""}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </section>
  );
}

function Control() {
  const { view, ask } = useRobot(), count = useRef(0);
  const [said, setSaid] = useState([]);
  const tell = async (words, command) => {
    const at = new Date(), id = count.current++, answer = await ask(command);
    setSaid((old) => [{ id, at, words, ok: answer.ok, answer: answer.words }, ...old].slice(0, KEPT));
    return answer;
  };
  const hold = useHold(ask, tell), stop = useStop(() => tell("멈춤", { do: "stop" }));
  const free = Boolean(view?.mine), told = view ? stateOf(view) : "로봇 프로그램에 연결되지 않았습니다.";
  const wait = <p className="none">3D 화면을 불러오는 중입니다.</p>, broken = <p className="none" role="alert">3D 화면을 불러오지 못했습니다. 멈추기와 움직이기는 그대로 됩니다.</p>;
  return (
    <div className="control">
      <div className="seen">
        <Boundary fallback={broken}><Suspense fallback={wait}><RobotView model={view?.model} qpos={view?.qpos} told={told} /></Suspense></Boundary>
      </div>
      <div className="asked">
        <button type="button" className="stop" {...stop}>멈춤 <small>Esc</small></button>
        <p className="now" role="status">
          {told}
          {view && !view.mine && " 다른 화면에서 움직이고 있습니다. 여기서는 멈추기만 할 수 있습니다."}
        </p>
        {said[0] && !said[0].ok && <p className="none refused" role="alert">{said[0].words}: {said[0].answer}</p>}
        {!view && <p className="none">터미널 두 개에서 <code>uv run --locked python scripts/web_control.py</code>와 <code>npm run dev --prefix web/pages</code>를 하나씩 켜 두면 저절로 연결됩니다.</p>}
        {view?.state === "ready" && view.outcome && (
          <p className="end" data-good={view.outcome === "success" || undefined}>
            {endOf(view)}
            {view.episode && <> <a href={`./log.html#now/${view.episode.slice(0, 8)}`} target="_blank" rel="noreferrer">이 에피소드의 기록 보기</a></>}
          </p>
        )}
        {view?.state === "ready" && !view.outcome && view.words && <p className="end">{reasonOf(view.words)}.</p>}
        <Episode view={view} free={free} tell={tell} />
        <ByHand view={view} free={free} hold={hold} />
        <Commands said={said} />
      </div>
    </div>
  );
}

mount("#control", <Control />);
