// The poses of a recorded run in 3D. The record has the angles of the joints.
import { useEffect, useLayoutEffect, useRef, useState } from "react";
import { FIRST, modelOf, mujoco, viewOf, VIEWS } from "../robot_view.js";
import { nameOf } from "./events.js";
import { said } from "./words.js";

const hex = (bytes) => Array.from(new Uint8Array(bytes), (one) => one.toString(16).padStart(2, "0")).join("");
// The recording, just as the robot stored it. If a pose were lost, or a file came from another episode, what went
// wrong would stand beside the pose of another moment.
async function load(id, signal) {
  const get = async (name) => {
    const answer = await fetch(`./runs/${id}/${name}`, { signal });
    if (!answer.ok) throw new Error(`${name} ${answer.status}`);
    return answer.arrayBuffer();
  };
  const PARTS = ["model.mjb", "frames.jsonl", "summary.json"], textOf = (bytes) => new TextDecoder().decode(bytes);
  const [mj, record, ...parts] = await Promise.all([mujoco(), get("recording.json"), ...PARTS.map(get)]), { sha256 = {} } = JSON.parse(textOf(record)) ?? {};
  for (const [i, name] of PARTS.entries()) {
    if (hex(await crypto.subtle.digest("SHA-256", parts[i])) !== sha256[name]) throw new Error(`${name} is not as it was stored`);
  }
  const [bytes, lines, summary] = parts;
  for (const [name, text] of [["recording.json", record], ["summary.json", summary]]) {
    if (JSON.parse(textOf(text)).episode_id !== id) throw new Error(`${name} belongs to another episode`);
  }
  signal.throwIfAborted();
  return { poses: textOf(lines).trimEnd().split("\n").map((line) => JSON.parse(line)), mj, model: modelOf(mj, bytes) };
}

// The record also has the places of the box and of the fingertip, and another model would put them elsewhere. All
// poses are compared before the first one is drawn, because nobody sees each of them while a run plays.
function compare(poses, view) {
  const near = (own, there) => own?.length === 3 && own.every((value, i) => Math.abs(value - there?.[i]) < 1e-6);
  let before = 0;
  for (const [i, { t, qpos, box, tip }] of poses.entries()) {
    if (!Number.isFinite(t) || t < before) throw new Error(`Pose ${i + 1} has a wrong time`); // a replay would never end
    const own = view.placesAt(qpos);
    if (!near(own.box, box) || !near(own.tip, tip)) throw new Error(`Pose at ${t} s does not fit the model`);
    before = t;
  }
}

// at: when to begin, in seconds. back: the words of the button that leads there again.
export default function Poses({ id, at, back }) {
  const canvas = useRef(null), view = useRef(null), begin = useRef(at);
  begin.current = at; // an event that comes late may still change it while the poses are loading
  const [poses, setPoses] = useState(null), [fault, setFault] = useState("");
  const [now, setNow] = useState(0), [playing, setPlaying] = useState(false), [from, setFrom] = useState(FIRST);
  // The last pose until then. Between two of them nobody knows more.
  const until = (all, time) => Math.max(0, all.findLastIndex(({ t }) => t <= time + 1e-9));
  // It ends the drawing while the canvas is still in the page, where the controls have a listener as well.
  useLayoutEffect(() => {
    const quit = new AbortController();
    const end = () => { view.current?.end(); view.current = null; }; // it keeps the model, and one of few drawings
    load(id, quit.signal).then((run) => {
      try { view.current = viewOf(canvas.current); } catch (error) { run.model.delete(); throw error; }
      view.current.from(FIRST);
      view.current.set(run.mj, run.model);
      compare(run.poses, view.current);
      const first = until(run.poses, begin.current);
      view.current.show(run.poses[first].qpos); // or the first picture would have all parts in one heap
      setPoses(run.poses);
      setNow(first);
    }).catch(({ message }) => {
      if (quit.signal.aborted) return;
      end();
      setFault(message);
    });
    return () => { quit.abort(); end(); };
  }, [id]);
  useEffect(() => { if (poses) view.current.show(poses[now].qpos); }, [poses, now]);
  useEffect(() => {
    if (!playing) return;
    const begun = performance.now() - 1000 * poses[now].t;
    let next = requestAnimationFrame(function step(time) {
      const index = Math.max(now, until(poses, (time - begun) / 1000)); // the first picture may have begun before the press
      setNow(index);
      if (index < poses.length - 1) next = requestAnimationFrame(step);
      else setPlaying(false);
    });
    return () => cancelAnimationFrame(next);
  }, [playing]);
  if (fault) return <p className="none" role="alert">자세를 그리지 못했습니다({said(fault)}).</p>;
  const last = poses && poses.length - 1, { t, stage, jaws } = poses?.[now] ?? {};
  const go = (index) => { setPlaying(false); setNow(index); };
  const told = poses ? `${t.toFixed(3)}초, ${nameOf(stage)} 단계. 상자에 닿은 턱 ${jaws}개` : "자세를 불러오는 중입니다.";
  return (
    <div className="poses">
      <canvas ref={canvas} role="img" aria-label={`3D로 그린 로봇과 책상. ${told}`} />
      <p>{told}</p>
      <input type="range" aria-label="시각" aria-valuetext={told} min="0" max={last ?? 0} value={now} disabled={!poses} onChange={(event) => go(Number(event.target.value))} />
      <div className="tools">
        <button type="button" disabled={!poses} onClick={() => { if (now === last) setNow(0); setPlaying(!playing); }}>{playing ? "멈춤" : "재생"}</button>
        <button type="button" disabled={!poses} onClick={() => go(until(poses, at))}>{back}</button>
        <label>보는 곳{" "}
          <select value={from} disabled={!poses} onChange={({ target: { value } }) => { setFrom(value); view.current.from(value); }}>
            {Object.keys(VIEWS).map((name) => <option key={name}>{name}</option>)}
          </select>
        </label>
      </div>
    </div>
  );
}
