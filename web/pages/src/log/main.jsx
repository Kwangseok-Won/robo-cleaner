import { lazy, Suspense, useEffect, useMemo, useRef, useState } from "react";
import { Boundary } from "../boundary.jsx";
import { mount } from "../mount.js";
import { episodesOf, linesOf, nameOf, parse, troubleOf } from "./events.js";
import { placesOf } from "./places.js";

const Screen = lazy(() => import("./screen.jsx"));

const STORED = import.meta.glob("../../../../docs/demo/{day11/logs/events,bin8_events,recheck,ros2_events,day12/events}.jsonl", { query: "?raw", import: "default" });
const SOURCES = {
  __proto__: null, // an address may ask for any word
  bin8: ["8번에 넣은 에피소드와 운반하다 놓친 에피소드", "bin8_events"],
  day11: ["11일차 · 실행기로 돌린 한 에피소드", "day11/logs/events"],
  recheck: ["집기 전에 세 번 찍고 멈춘 에피소드", "recheck"],
  ros2: ["ROS 2 판정 서비스를 시험한 여섯 에피소드", "ros2_events"],
  day12: ["12일차 · 고치기 전(v0.9)의 30회 평가", "day12/events"],
  // Only the server for development can follow a run. See plugins.js.
  ...(import.meta.env.DEV && { now: ["지금 실행하는 기록 · logs/events.jsonl"] }),
};

// The address keeps the choice, so a link can lead to one episode: #ros2/5728bb99
function fromAddress() {
  const [source, episode = ""] = location.hash.slice(1).split("/");
  return SOURCES[source] ? [source, episode] : ["bin8", ""];
}

// The events of a stored log at once, or those of a run as they come.
function useEvents(source) {
  const [state, setState] = useState({});
  useEffect(() => {
    if (import.meta.env.DEV && source === "now") {
      const stream = new EventSource("./events");
      stream.onmessage = ({ data }) => {
        const { start, lines } = JSON.parse(data);
        setState((old) => {
          const before = start || !old.events ? [] : old.events;
          return { source, run: (old.run ?? 0) + (start ? 1 : 0), events: [...before, ...parse(lines, before.at(-1))] };
        });
      };
      stream.onerror = () => setState((old) => ({ ...old, source, lost: true }));
      return () => stream.close();
    }
    let wanted = true;
    const show = (next) => { if (wanted) setState({ source, ...next }); };
    STORED[`../../../../docs/demo/${SOURCES[source][1]}.jsonl`]().then(
      (text) => show({ events: parse(text.trimEnd().split("\n")) }), () => show({ failed: true }));
    return () => { wanted = false; };
  }, [source]);
  return state.source === source ? state : {};
}

const REPOSITORY = "https://github.com/Kwangseok-Won/robo-cleaner/blob/main", RUNBOOK = `${REPOSITORY}/docs/runbook.md`;
const HELP = { failure: "움직이다가-실패했을-때", stop: "집기-전에-멈췄을-때", indeterminate: "실행이-안-될-때", error: "멈추거나-실패하면" };
function Summary({ state: { events, lost, failed }, episodes, one }) {
  if (failed) return <p role="alert">기록을 불러오지 못했습니다. 새로 고침을 눌러 다시 시도해 주세요.</p>;
  if (lost) return <p role="status">개발 서버와 끊겼습니다. 다시 켜지면 이어집니다.</p>;
  if (!events) return <p role="status">기록을 불러오는 중입니다.</p>;
  if (!events.length) return <p role="status">아직 기록이 없습니다. 다른 터미널에서 <code>uv run --locked robo-cleaner</code>를 실행하면 여기에 나옵니다.</p>;
  if (!one) {
    const number = (state) => episodes.filter((episode) => episode.state === state).length;
    return (
      <p role="status">
        에피소드 {episodes.length}개, 사건 {events.length}건.{" "}
        {[["success", "성공"], ["failure", "실패"], ["indeterminate", "판정 불가"], ["error", "오류"], ["stop", "집기 전에 멈춤"], ["", "진행 중"]]
          .filter(([state]) => number(state)).map(([state, name]) => `${name} ${number(state)}`).join(", ")}.
      </p>
    );
  }
  return <p role="status">사건 {one.events.length}건, {one.events.at(-1).sim_time_s}초. <b data-state={one.state}>{one.word}</b></p>;
}

// The log is there to find where something went wrong, so this tells when, at which stage and why, and where to look.
function Trouble({ one, onShow }) {
  const { stage, time, after, done } = troubleOf(one), places = placesOf(one.reason);
  const title = one.state === "stop" ? "멈춘 곳" : "문제가 난 곳"; // to stop before the grasp is often right
  return (
    <section className="trouble" aria-label={title}>
      <p>
        <strong>{title}</strong> {time.toFixed(3)}초, <b>{nameOf(stage)}</b> 단계{after === undefined ? "" : `를 시작하고 ${after.toFixed(3)}초 뒤`}입니다.{" "}
        {done ? `${nameOf(done)} 단계까지는 마쳤습니다.` : "팔은 움직이기 전입니다."}
      </p>
      <p>
        <code>{one.reason}</code> <button type="button" onClick={onShow}>그 줄 보기</button> <a href={`${RUNBOOK}#${HELP[one.state]}`}>할 일</a>
        {places.length > 0 && (
          <span>이 까닭을 적는 코드{places.map((place) => <a key={place} href={`${REPOSITORY}/${place.replace(":", "#L")}`}><code>{place}</code></a>)}</span>
        )}
      </p>
    </section>
  );
}

// How often a replay has started and when, and how many events are there by now.
const ALL = { count: 0, from: 0, shown: Infinity };
// When each event comes in a replay. A new episode starts at zero again, right after the one before.
function timesOf(events) {
  let sum = 0;
  return events.map(({ sim_time_s }, i) => (sum += Math.max(0, sim_time_s - (events[i - 1]?.sim_time_s ?? 0)) * 1000));
}

function Log() {
  const [[source, wanted], choose] = useState(fromAddress);
  const [raw, setRaw] = useState(false);
  const [replay, setReplay] = useState(ALL);
  const [sought, setSought] = useState(""), [found, setFound] = useState("");
  const find = useRef(null);
  const state = useEvents(source);
  const episodes = useMemo(() => episodesOf(state.events ?? []), [state.events]);
  const one = episodes.find(({ id }) => wanted && id.startsWith(wanted));
  const troubled = episodes.map((episode, i) => ({ ...episode, number: i + 1 })).filter(({ reason }) => reason);
  const events = one?.events ?? state.events ?? [];
  const { count, shown } = replay, playing = shown < events.length, follow = source === "now" || count > 0;
  // A narrow screen gets other lines, but not while somebody reads: a phone that is turned keeps its lines.
  const narrow = useMemo(() => matchMedia("(max-width: 560px)").matches, [source, one?.id, raw, count]);
  const lines = useMemo(() => linesOf(events.slice(0, shown), raw, narrow), [events, shown, raw, narrow]);
  const address = `#${source}${one ? `/${one.short}` : ""}`;
  useEffect(() => { history.replaceState(null, "", address); }, [address]);
  const go = (next) => { setReplay(ALL); choose(next); };
  useEffect(() => {
    const open = () => go(fromAddress());
    addEventListener("hashchange", open);
    return () => removeEventListener("hashchange", open);
  }, []);
  useEffect(() => {
    if (!playing) return;
    const times = timesOf(events), passed = () => performance.now() - replay.from;
    const timer = setTimeout(() => setReplay({ ...replay, shown: times.findLastIndex((time) => time <= passed()) + 1 }), times[shown] - passed());
    return () => clearTimeout(timer);
  }, [replay, events]);
  const seek = (text, back = false, typing = false) => find.current?.(text, back, typing);
  return (
    <>
      <div className="pick">
        <span>
          <label htmlFor="source">기록</label>{" "}
          <select id="source" value={source} onChange={(event) => go([event.target.value, ""])}>
            {Object.entries(SOURCES).map(([id, [name]]) => <option key={id} value={id}>{name}</option>)}
          </select>
        </span>
        <span>
          <label htmlFor="episode">에피소드</label>{" "}
          <select id="episode" value={one?.id ?? ""} onChange={(event) => go([source, event.target.value.slice(0, 8)])}>
            <option value="">모두</option>
            {episodes.map(({ id, short, word, reason }, i) => <option key={id} value={id}>{[`${i + 1}. ${short}`, word, reason].filter(Boolean).join(" · ")}</option>)}
          </select>
        </span>
      </div>
      <div className="tools">
        <Summary state={state} episodes={episodes} one={one} />
        {source !== "now" && (
          <button type="button" disabled={!events.length} onClick={() => setReplay({ count: playing ? count : count + 1, from: performance.now(), shown: playing ? Infinity : 0 })}>
            {playing ? "한꺼번에 보기" : "실제 속도로 보기"}
          </button>
        )}
        <label><input type="checkbox" checked={raw} onChange={(event) => setRaw(event.target.checked)} /> 원문 보기</label>
      </div>
      {one?.reason && <Trouble one={one} onShow={() => { setSought(one.reason); find.current?.(one.reason, false, true, true); }} />}
      {!one && troubled.length > 0 && (
        <p className="troubled">
          멈추거나 실패한 에피소드{" "}
          {troubled.map(({ id, short, number, reason, ...episode }) => (
            <button key={id} type="button" onClick={() => go([source, short])} title={reason}>{number}번 · {nameOf(troubleOf({ reason, ...episode }).stage)}</button>
          ))}
        </p>
      )}
      <Suspense fallback={<p className="wait">터미널을 불러오는 중입니다.</p>}>
        <Screen id={[source, state.run, one?.id, raw, narrow, count].join()} lines={lines} follow={follow} find={find} onFound={setFound} />
      </Suspense>
      <p className="spoken" role="status">{follow && lines.at(-1)?.replace(/\x1b\[\d+m/g, "")}</p>
      <form className="tools" role="search" onSubmit={(event) => { event.preventDefault(); seek(sought); }}>
        <label htmlFor="sought">찾기</label>
        <input id="sought" type="search" value={sought} onChange={(event) => { setSought(event.target.value); seek(event.target.value, false, true); }} />
        <button type="button" disabled={!sought} onClick={() => seek(sought, true)}>이전</button>
        <button disabled={!sought}>다음</button>
        <output>{sought && found}</output>
      </form>
    </>
  );
}

mount("#log",
  <Boundary fallback={<p className="wait" role="alert">터미널을 불러오지 못했습니다. 새로 고침을 눌러 다시 시도해 주세요.</p>}><Log /></Boundary>,
);
