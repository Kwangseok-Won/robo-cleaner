// The poses of a recorded run in 3D. The record has the angles of the joints.
import { useEffect, useRef, useState } from "react";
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
  const [mj, record, ...parts] = await Promise.all([mujoco(), get("recording.json"), ...PARTS.map(get)]), { sha256 } = JSON.parse(textOf(record));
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

// at: when to begin, in seconds. back: the words of the button that leads there again.
export default function Poses({ id, at, back }) {
  const canvas = useRef(null), view = useRef(null);
  const [poses, setPoses] = useState(null), [fault, setFault] = useState("");
  const [now, setNow] = useState(0), [playing, setPlaying] = useState(false), [from, setFrom] = useState(FIRST);
  // The last pose until then. Between two of them nobody knows more.
  const until = (all, time) => Math.max(0, all.findLastIndex(({ t }) => t <= time + 1e-9));
  useEffect(() => {
    const quit = new AbortController();
    load(id, quit.signal).then((run) => {
      try { view.current = viewOf(canvas.current); } catch (error) { run.model.delete(); throw error; }
      view.current.set(run.mj, run.model);
      view.current.from(FIRST);
      setPoses(run.poses);
      setNow(until(run.poses, at));
    }).catch(({ message }) => { if (!quit.signal.aborted) setFault(message); });
    return () => {
      quit.abort();
      view.current?.end();
      view.current = null;
    };
  }, [id]);
  useEffect(() => {
    if (!poses) return;
    // The record also has the places of the box and of the fingertip. Another model would put them elsewhere.
    const { t, qpos, ...told } = poses[now], near = (own, there) => there.every((value, i) => Math.abs(own[i] - value) < 1e-6);
    const { box, tip } = view.current.show(qpos);
    if (near(box, told.box) && near(tip, told.tip)) return;
    setFault(`Pose at ${t} s does not fit the model`);
    setPlaying(false);
  }, [poses, now]);
  useEffect(() => {
    if (!playing) return;
    const begun = performance.now() - 1000 * poses[now].t;
    let next = requestAnimationFrame(function step(time) {
      const index = until(poses, (time - begun) / 1000);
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
