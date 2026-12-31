// The robot as it is now. The program sends the angles, and the model once for every scene.
import { useEffect, useRef, useState } from "react";
import { FIRST, modelOf, mujoco, viewOf, VIEWS } from "../robot_view.js";

// model: the number of the scene. qpos: the pose in it.
export default function RobotView({ model: number, qpos, told }) {
  const canvas = useRef(null), view = useRef(null), scene = useRef(0), newest = useRef(null), drawing = useRef(false), side = useRef(FIRST);
  const [shown, setShown] = useState(null), [fault, setFault] = useState(""), [from, setFrom] = useState(FIRST);
  useEffect(() => {
    if (!number) return;
    const quit = new AbortController();
    const load = async () => {
      const [mj, answer] = await Promise.all([mujoco(), fetch(`./robot/model/${number}.mjb`, { signal: quit.signal })]);
      if (!answer.ok) throw new Error(`model ${answer.status}`);
      const bytes = await answer.arrayBuffer();
      if (quit.signal.aborted) return;
      if (!view.current) {
        view.current = viewOf(canvas.current);
        view.current.from(side.current);
      }
      view.current.set(mj, modelOf(mj, bytes)); // the scene before stays until the new one is here
      scene.current = number;
      setShown(number);
      setFault("");
    };
    load().catch(({ message }) => { if (!quit.signal.aborted) setFault(message); });
    return () => quit.abort();
  }, [number]);
  useEffect(() => () => { view.current?.end(); view.current = null; }, []);
  // Only the newest pose is drawn, and for half of the time at most. A slow computer has to hear the stop button at
  // once, and the program has to hear of this page, or it stops the robot.
  useEffect(() => {
    if (shown !== number || !qpos) return;
    newest.current = { number, qpos };
    if (drawing.current) return;
    drawing.current = true;
    const next = () => {
      const asked = performance.now();
      requestAnimationFrame(() => {
        const { number: of, qpos: pose } = newest.current;
        newest.current = null;
        try {
          if (of === scene.current) view.current?.show(pose); // another scene may have come since then
        } finally { // whatever happens, the next pose is drawn
          setTimeout(() => { if (newest.current) next(); else drawing.current = false; }, performance.now() - asked);
        }
      });
    };
    next();
  }, [shown, number, qpos]);
  return (
    <div className="robot">
      {fault && <p className="none" role="alert">로봇을 그리지 못했습니다({fault}).{number && " 멈추기와 움직이기는 그대로 됩니다."}</p>}
      <canvas ref={canvas} hidden={Boolean(fault)} role="img" aria-label={`3D로 그린 로봇과 책상. ${told}`} />
      <label>보는 곳{" "}
        <select value={from} onChange={({ target: { value } }) => { setFrom(side.current = value); view.current?.from(value); }}>
          {Object.keys(VIEWS).map((name) => <option key={name}>{name}</option>)}
        </select>
      </label>
    </div>
  );
}
