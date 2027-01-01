import { lazy, Suspense, useEffect, useMemo, useRef, useState } from "react";
import { Boundary } from "../boundary.jsx";
import { Handle } from "../handle.jsx";
import { mount } from "../mount.js";
import { episodesOf, linesOf, nameOf, parse, spotOf, troubleOf, wentWell } from "./events.js";
import { placesOf } from "./places.js";
import { said } from "./words.js";

const Screen = lazy(() => import("./screen.jsx"));
const Run = import.meta.env.DEV && lazy(() => import("./run.jsx"));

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
  const [, source, episode] = location.hash.match(/^#([^/]*)\/?(.*)$/) ?? [];
  try {
    if (SOURCES[source]) return [source, decodeURIComponent(episode)];
  } catch { /* half a sign, as in %2 */ }
  return ["bin8", ""];
}

// The events of a stored log at once, or those of a run as they come.
function useEvents(source) {
  const [state, setState] = useState({});
  useEffect(() => {
    if (import.meta.env.DEV && source === "now") {
      const own = (old) => (old.source === source ? old : {}); // and nothing of the record before
      let stream, first;
      // A browser opens six connections to a server at most. A page that nobody sees keeps none, or a few of them would
      // leave none to the next page that somebody opens.
      const listen = () => {
        stream?.close();
        if (document.hidden) return;
        stream = new EventSource("./events");
        stream.onopen = () => { first = true; };
        stream.onmessage = ({ data }) => {
          // What comes first on a connection tells the whole log and of every run that has ended, and not only the news.
          const { start, lines = [], error, ended, quiet } = JSON.parse(data), all = first;
          first = false;
          setState((old) => {
            const { run = 0, events: told = [], ended: known, still } = own(old);
            // The terminal may have those lines already. Then they stay, and so does the place of its reader.
            const same = start && told.length > 0 && told.every(({ line }, i) => line === lines[i]), anew = start && !same;
            const before = anew ? [] : told, events = [...before, ...parse(same ? lines.slice(told.length) : lines, before.at(-1))];
            return { source, error, run: run + (anew ? 1 : 0), ended: { __proto__: null, ...(!all && known), ...ended }, events, still: quiet ? events.length : anew ? 0 : still };
          });
        };
        stream.onerror = () => setState((old) => ({ ...own(old), source, lost: true }));
      };
      listen();
      document.addEventListener("visibilitychange", listen);
      return () => { document.removeEventListener("visibilitychange", listen); stream?.close(); };
    }
    let wanted = true;
    const show = (next) => { if (wanted) setState({ source, ...next }); };
    const load = async () => STORED[`../../../../docs/demo/${SOURCES[source][1]}.jsonl`](); // it may not be there
    // Every line ends with its own sign. Any other empty line does not belong there, so it is shown.
    load().then((text) => show({ events: parse(text ? text.replace(/\n$/, "").split("\n") : []) }), () => show({ failed: true }));
    return () => { wanted = false; };
  }, [source]);
  return state.source === source ? state : {};
}

const RUNBOOK = "https://github.com/Kwangseok-Won/robo-cleaner/blob/main/docs/runbook.md";
// The first table of "멈추거나 실패하면" is about safety. What it says counts whatever else is told.
const HELP = { failure: "움직이다가-실패했을-때", stop: "집기-전에-멈췄을-때", indeterminate: "실행이-안-될-때", cut: "실행이-안-될-때" }, FIRST = "멈추거나-실패하면";
// A line that cannot be read is shown, but it is no event. Nor is one that stands there a second time.
function countOf(lines, events) {
  const broken = lines.filter((line) => line.broken).length, again = lines.length - broken - events.length;
  return `사건 ${events.length}건${broken ? `, 읽을 수 없는 줄 ${broken}개` : ""}${again ? `, 겹친 줄 ${again}개` : ""}`;
}
function Summary({ state: { source, events, lost, failed, error }, episodes, one }) {
  if (failed) return <p role="alert">기록을 불러오지 못했습니다. 새로 고침을 눌러 다시 시도해 주세요.</p>;
  if (lost) return <p role="status">개발 서버와 끊겼습니다. 다시 켜지면 이어집니다.</p>;
  if (error) return <p role="status"><code>logs/events.jsonl</code>을 읽지 못했습니다({said(error)}). 읽을 수 있게 되면 이어집니다.</p>;
  if (!events) return <p role="status">기록을 불러오는 중입니다.</p>;
  if (!events.length && source !== "now") return <p role="status">기록이 비어 있습니다.</p>;
  if (!events.length) return <p role="status">아직 기록이 없습니다. 다른 터미널에서 <code>uv run --locked robo-cleaner</code>를 실행하면 여기에 나옵니다.</p>;
  if (!one) {
    const number = (one) => episodes.filter(({ state, word }) => state === one || (!state && word === one)).length, unsafe = episodes.filter((episode) => episode.unsafe).length;
    const states = [["success", "성공"], ["failure", "실패"], ["indeterminate", "판정 불가"], ["error", "오류"], ["stop", "집기 전에 멈춤"], ["halt", "멈춤"], ["cut", "기록이 끊김"], ["끝남", "끝남"], ["진행 중", "진행 중"]]
      .filter(([state]) => number(state)).map(([state, name]) => `${name} ${number(state)}`).join(", ");
    return <p role="status">에피소드 {episodes.length}개, {countOf(events, episodes.flatMap(({ order }) => order))}.{states && ` ${states}.`}{unsafe > 0 && ` 안전 위반 ${unsafe}.`}</p>;
  }
  return <p role="status">{countOf(one.events, one.order)}, {one.order.at(-1).sim_time_s}초. <b data-state={one.unsafe ? "failure" : one.state}>{one.word}{one.unsafe && " · 안전 위반"}</b></p>;
}

// The log is there to find where something went wrong, so this tells when, at which stage and why, and where to look.
function Trouble({ one, onShow }) {
  const { event, stage, first, times, after, done, still } = troubleOf(one), { reason } = event, places = placesOf(reason);
  // What only the record of a run says stands in the same table as a program that broke off.
  const { told } = one, why = one.reason ? <code>{one.reason}</code> : "까닭은 기록에 없습니다.", title = `${troubleIn(one)} 곳`, help = (!one.unsafe && HELP[told ? "cut" : one.state]) || FIRST;
  const todo = <a href={`${RUNBOOK}#${help}`}>할 일</a>;
  // The log ends as if nothing had happened, and only the record of the run says that something went wrong.
  if (told && wentWell({ ...one, ...told })) {
    return (
      <section className="trouble" aria-label={title}>
        <p><strong>{title}</strong> 로봇이 끝낸 뒤 결과를 저장할 때입니다. 로그에 남은 결과는 ‘{told.word}’입니다.</p>
        <p>{why} {todo}</p>
      </section>
    );
  }
  // The runbook and the code call a stage as the robot does.
  const own = nameOf(stage) !== stage && <>(<code>{stage}</code>)</>;
  const when = times.map((ends) => `${ends.map((time) => time.toFixed(3)).join("–")}초`).join(" 또는 ") + (times[0]?.length > 1 ? " 사이" : "");
  return (
    <section className="trouble" aria-label={title}>
      <p>
        <strong>{title}</strong> {when && `${when}, `}<b>{nameOf(stage)}</b>{own} 단계{after === undefined ? "" : `를 시작하고 ${after.toFixed(3)}초 뒤`}입니다.{" "}
        {done ? `${nameOf(done)} 단계까지는 마쳤습니다.` : still ? "팔은 움직이기 전입니다." : "마친 단계는 기록에 없습니다."}
        {one.unsafe && " 안전 위반이 있었습니다."}
      </p>
      {first && <p>로봇은 {first.sim_time_s.toFixed(3)}초, {nameOf(first.stage)} 단계에서 멈췄습니다{first.reason && <>(<code>{first.reason}</code>)</>}.</p>}
      {told && <p>{told.state === "cut" ? "프로그램이 도중에 끝났습니다." : "이어서 결과를 저장하지 못했습니다."} {why}</p>}
      <p>
        {reason ? <><code>{reason}</code> <button type="button" onClick={() => onShow(event)}>그 줄 보기</button></> : told ? "" : "까닭은 기록에 없습니다."}{" "}
        {todo}
        {places.length > 0 && (
          <span>
            이 까닭을 적는 코드
            {places.map(({ name, link }) => (link ? <a key={name} href={link}><code>{name}</code></a> : <span key={name}><code>{name}</code> (이 PC의 파일)</span>))}
          </span>
        )}
      </p>
    </section>
  );
}

const troubleIn = (one) => ({ stop: "멈춘", halt: "멈춘", cut: "기록이 끊긴" }[(one.told ?? one).state] ?? "문제가 난"); // to stop before the grasp is often right
// Where the 3D view of a run begins, and the name of the button that leads back there. For a failure that only the
// judge saw, the log knows no more than its stage. If the start of that is lost as well, there is no time at all.
function beginOf(one) {
  const [from, until] = (!wentWell(one) && troubleOf(one).times.at(-1)) || [0, 0], known = until === undefined;
  return { at: from, back: known ? `${troubleIn(one)} 때` : from ? "그 단계의 처음" : "처음" };
}
// How often a replay has started and when, and how many events are there by now.
const ALL = { count: 0, from: 0, shown: Infinity };
const LONGEST = 2 ** 31 - 1; // ms. A longer wait would end at once
// When each event comes in a replay. Every episode has a clock of its own that begins at zero.
function timesOf(events) {
  const clocks = new Map();
  let sum = 0;
  return events.map(({ episode_id, sim_time_s }) => {
    const before = clocks.get(episode_id) ?? 0;
    sum += Math.max(0, sim_time_s - before) * 1000;
    clocks.set(episode_id, Math.max(sim_time_s, before)); // an event may come late, and the clock does not go back
    return sum;
  });
}

function Log() {
  const [[source, wanted], choose] = useState(fromAddress);
  const [raw, setRaw] = useState(false);
  const [replay, setReplay] = useState(ALL);
  const [sought, setSought] = useState(""), [found, setFound] = useState("");
  const find = useRef(null);
  const state = useEvents(source);
  const episodes = useMemo(() => episodesOf(state.events ?? [], source === "now", state.ended, state.still), [state.events, state.ended, state.still]);
  // An address may have only the beginning of an ID. If more than one begins like that, it opens none.
  const begin = wanted ? episodes.filter(({ id }) => id.startsWith(wanted)) : [];
  const one = begin.find(({ id }) => id === wanted) ?? (begin.length === 1 ? begin[0] : undefined);
  const troubled = episodes.map((episode, i) => ({ ...episode, number: i + 1 })).filter((episode) => !wentWell(episode));
  const events = one?.events ?? state.events ?? [];
  const { count, shown } = replay, playing = shown < events.length, follow = source === "now" || count > 0;
  // A narrow screen gets other lines, but not while somebody reads: a phone that is turned keeps its lines.
  const narrow = useMemo(() => matchMedia("(max-width: 560px)").matches, [source, one?.id, raw, count]);
  const names = useMemo(() => new Map(episodes.map(({ id, short }) => [id, short])), [episodes]);
  const lines = useMemo(() => linesOf(events.slice(0, shown), raw, narrow, names), [events, shown, raw, narrow, names]);
  // An episode that was asked for stays in the address until the record is there without it. A run may still bring it.
  const named = one?.short ?? (state.events && source !== "now" ? "" : wanted), address = `#${source}${named && `/${encodeURIComponent(named)}`}`;
  useEffect(() => { if (location.hash !== address) history.replaceState(null, "", address); }); // somebody may have typed another one
  const go = (next) => { setReplay(ALL); choose(next); };
  // The choice stays when another episode comes that begins like this one.
  useEffect(() => { if (one && one.id !== wanted) choose([source, one.id]); }, [one?.id, wanted]);
  useEffect(() => {
    const open = () => go(fromAddress());
    addEventListener("hashchange", open);
    return () => removeEventListener("hashchange", open);
  }, []);
  useEffect(() => {
    if (!playing) return;
    const times = timesOf(events), passed = () => performance.now() - replay.from;
    const timer = setTimeout(() => setReplay({ ...replay, shown: times.findLastIndex((time) => time <= passed()) + 1 }), Math.min(times[shown] - passed(), LONGEST));
    return () => clearTimeout(timer);
  }, [replay, events]);
  // Titles that are there already change when another ID comes that begins like theirs. Then all is written again.
  const screen = [source, state.run, one?.id, one?.short ?? episodes.filter(({ twin }) => twin).length, raw, narrow, count].join();
  // What is asked before the terminal has loaded waits for it.
  const seek = (...what) => { if (typeof find.current === "function") find.current(...what); else find.current = what; };
  // The line of an event. A replay may not have come to it, so it ends first.
  const show = (event) => {
    const { lines, words } = spotOf(events, event, raw, narrow);
    setReplay((now) => ({ ...now, shown: Infinity }));
    setSought(words);
    setTimeout(() => seek(words, false, true, lines, screen));
  };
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
          <select id="episode" value={one?.id ?? ""} onChange={(event) => go([source, event.target.value])}>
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
      {one && !wentWell(one) && <Trouble one={one} onShow={show} />}
      {!one && troubled.length > 0 && (
        <p className="troubled">
          멈추거나 실패한 에피소드{" "}
          {troubled.map((episode) => (
            <button key={episode.id} type="button" onClick={() => go([source, episode.id])} title={episode.reason}>{episode.number}번 · {nameOf(troubleOf(episode).stage)}</button>
          ))}
        </p>
      )}
      <div className="beside">
        {Run && source === "now" && one && (
          <Boundary key={one.id} fallback={<p className="none" role="alert">사진과 자세를 불러오지 못했습니다. 새로 고침을 눌러 다시 시도해 주세요.</p>}>
            <Suspense fallback={<p className="none">사진과 자세를 불러오는 중입니다.</p>}><Run one={one} {...beginOf(one)} /></Suspense>
          </Boundary>
        )}
        {Run && source === "now" && one && <Handle kind="share" name="사진과 자세의 너비" pane="run" keep="log.share" />}
        <div>
          <Suspense fallback={<p className="wait">터미널을 불러오는 중입니다.</p>}>
            <Screen id={screen} lines={lines} follow={follow} find={find} onFound={setFound} />
          </Suspense>
          <p className="spoken" role="status">{follow && linesOf(events.slice(0, shown).slice(-1), raw).at(-1)?.replace(/\x1b\[\d+m/g, "")}</p>
          <form className="tools" role="search" onSubmit={(event) => { event.preventDefault(); seek(sought); }}>
            <label htmlFor="sought">찾기</label>
            <input id="sought" type="search" value={sought} onChange={(event) => { setSought(event.target.value); seek(event.target.value, false, true); }} />
            <button type="button" disabled={!sought} onClick={() => seek(sought, true)}>이전</button>
            <button disabled={!sought}>다음</button>
            <output>{sought && found}</output>
          </form>
        </div>
      </div>
    </>
  );
}

mount("#log",
  <Boundary fallback={<p className="wait" role="alert">터미널을 불러오지 못했습니다. 새로 고침을 눌러 다시 시도해 주세요.</p>}><Log /></Boundary>,
);
