// What a run left behind beside its events: its photographs, and its poses when it ran with --record.
// Only the server for development has them, see plugins.js.
import { lazy, Suspense, useEffect, useState } from "react";
import { Boundary } from "../boundary.jsx";
import { said } from "./words.js";

const Poses = lazy(() => import("./poses.jsx"));
const PHOTO = /^(top|rescan_(\d)|settled)$/;
const titleOf = (name) => ({ top: "집기 전, 위에서", settled: "놓은 뒤, 비스듬히" }[name] ?? `다시 찍은 ${PHOTO.exec(name)[2]}번째, 위에서`);
const clock = new Intl.DateTimeFormat("ko-KR", { month: "long", day: "numeric", hour: "2-digit", minute: "2-digit", second: "2-digit", hourCycle: "h23" });

// The record of this episode, and nothing of another one: a photograph in it belongs to the same run, or it is left out.
// A run that broke off has no record. Then only the files tell which photographs there are, and when they were stored.
async function load(id, signal) {
  const answer = await fetch(`./runs/${id}`, { signal });
  if (!answer.ok) throw new Error((await answer.text()) || answer.status);
  const { record, files, recorded, lost } = await answer.json(); // lost: a part of the recording, if the run made one
  signal.throwIfAborted(); // the record has changed in the meantime
  if (record === undefined) return { broken: true, photos: files.filter(([name]) => PHOTO.test(name)).map(([name, saved]) => ({ name, saved })).sort((a, b) => a.saved - b.saved) };
  const { episode_id, photos } = JSON.parse(record) ?? {};
  if (episode_id !== id) throw new Error("Record of another episode");
  const own = Object.entries(photos ?? {}).filter(([name, photo]) => PHOTO.test(name) && photo?.path === `${id}/${name}.png`);
  if (own.some(([, { sim_time_s, captured_at }]) => !Number.isFinite(sim_time_s) || Number.isNaN(Date.parse(captured_at)))) throw new Error("Photograph without a time");
  // Nothing else in the record may say which photograph it is.
  return { recorded, lost, photos: own.map(([name, { sim_time_s, captured_at }]) => ({ name, sim_time_s, captured_at })).sort((a, b) => a.sim_time_s - b.sim_time_s) };
}

// stamp: another one when the record has changed. A browser keeps a picture by its address, and would show the old one.
function Photo({ id, name, sim_time_s, captured_at, saved, stamp }) {
  const [lost, setLost] = useState(false), title = titleOf(name), file = `./runs/${id}/${name}.png?${encodeURIComponent(saved ?? stamp)}`;
  return (
    <figure>
      {lost ? <p role="alert">사진을 읽지 못했습니다.</p> : <a href={file} target="_blank" rel="noreferrer"><img src={file} alt={`${title} 찍은 사진`} onError={() => setLost(true)} /></a>}
      <figcaption>{title}<br />{saved !== undefined ? `${clock.format(new Date(saved))}에 저장함` : `시뮬레이션 ${sim_time_s.toFixed(3)}초 · ${clock.format(new Date(captured_at))}에 찍음`}</figcaption>
    </figure>
  );
}

// one: the episode of the log, with what its record says once it is there. at: when something went wrong.
export default function Run({ one: { id, state, word, record }, at, back }) {
  const [{ broken, recorded, lost, photos, error }, setLeft] = useState({});
  const over = Boolean(record) && word !== "진행 중";
  useEffect(() => {
    setLeft({}); // the record may have changed, and what belongs to it as well
    if (!over) return;
    const quit = new AbortController();
    load(id, quit.signal).then(setLeft, ({ message }) => { if (!quit.signal.aborted) setLeft({ error: message }); });
    return () => quit.abort();
  }, [id, over, record?.status, record?.stamp]);
  let what, none;
  if (broken) none = <>기록(<code>episode.json</code>)이 없습니다. 도중에 끝났거나 결과를 저장하지 못한 실행입니다.{photos.length > 0 && " 남은 사진만 보입니다."}</>;
  else if (lost) none = <><code>{lost}</code> 파일이 없어서 자세를 그리지 않습니다. 에피소드를 다시 기록해 주세요.</>;
  else if (state === "stop") none = "팔이 움직이기 전에 멈춰서 자세가 없습니다.";
  else if (state === "error") none = "저장한 자세가 없습니다.";
  else none = <>자세를 저장하지 않은 에피소드입니다. <code>uv run --locked robo-cleaner --record</code>로 실행하면 여기에서 돌려 볼 수 있습니다.</>;
  if (!over && word === "진행 중") what = <p className="none">에피소드가 끝나면 사진과 자세가 나옵니다.</p>;
  else if (!over) what = <p className="none">이 에피소드가 <code>results/runs</code>에 남긴 것이 없습니다. 방금 끝났다면 곧 나옵니다.</p>;
  else if (error) what = <p className="none" role="alert">사진과 자세를 읽지 못했습니다({said(error)}).</p>;
  else if (!photos) what = <p className="none">사진과 자세를 불러오는 중입니다.</p>;
  else {
    const wait = <p className="none">3D 화면을 불러오는 중입니다.</p>, failed = <p className="none" role="alert">3D 화면을 불러오지 못했습니다. 새로 고침을 눌러 다시 시도해 주세요.</p>;
    what = (
      <>
        {broken || lost || !recorded ? <p className="none">{none}</p> : <Boundary fallback={failed}><Suspense fallback={wait}><Poses id={id} at={at} back={back} /></Suspense></Boundary>}
        <div className="photos">{photos.map((photo) => <Photo key={photo.name} id={id} stamp={record.stamp} {...photo} />)}</div>
      </>
    );
  }
  return <section className="run" id="run" aria-label="사진과 자세">{what}</section>;
}
