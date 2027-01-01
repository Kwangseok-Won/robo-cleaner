// What a run writes to logs/events.jsonl, as lines for a person. docs/spec/logger.md has the fields.
// The tables have no prototype, so a word like "constructor" is not found in them.
import { said } from "./words.js";

const STAGES = {
  __proto__: null, SCAN: "촬영", SELECT: "수납장 선택", standby: "대기", unfold: "팔 펴기", prepare: "준비", approach: "접근",
  descend: "하강", close: "집기", hold: "유지", lift: "들기", carry: "운반", lower: "내리기", release: "놓기",
  retreat: "후퇴", settle: "안착 확인", retry: "빈손 후퇴", CHECK: "다시 확인", check: "다시 확인", STOP: "정지", FINISH: "종료",
};
const EVENTS = {
  __proto__: null, selected: "고름", checked: "확인", rejected: "쓰지 않음", started: "시작", stopped: "멈춤", transition: "넘어감",
  requested: "판정 요청", unconfirmed: "답 없음", judged: "판정", error: "오류",
  paused: "잠깐 멈춤", resumed: "이어서 움직임", interrupted: "중단",
};
// The reasons that scripts/web_control.py gives when a person had a hand in it. That is no failure of the robot.
const BY_HAND = { __proto__: null, operator_stop: "사람이 멈춤", operator_lost: "연결이 끊겨 멈춤", operator_pause: "사람이 끼어듦" };
const OUTCOMES = { __proto__: null, success: "성공", failure: "실패", indeterminate: "판정 불가" };
const SAFETY = { __proto__: null, clear: "안전 위반 없음", violation: "안전 위반", unknown: "안전 확인 못 함" };
export const nameOf = (stage) => STAGES[stage] ?? stage;

// What is shown must be of its kind. A field that is no text would break the whole page.
const isWord = (value) => typeof value === "string", isName = (value) => isWord(value) && value.trim() !== "";
const isId = (value) => isName(value) && !/\p{Cs}/u.test(value); // half of a sign fits in no address
const isNumber = (value) => Number.isFinite(value), isCount = (value) => Number.isInteger(value) && value > 0;
const isList = (fits) => (value) => Array.isArray(value) && value.every(fits);
const NEEDED = { episode_id: isId, seq: isCount, sim_time_s: (value) => isNumber(value) && value >= 0, stage: isName, event: isName, reason: isWord };
const OPTIONAL = {
  outcome: isWord, safety: isWord, next_stage: isWord, fault_stage: isWord,
  bin_id: isNumber, asked_bin: isNumber, attempt: isNumber, requests: isNumber, empty: isList(isNumber), fallen: isList(isWord),
};
const isEvent = (event) => Object.entries(NEEDED).every(([field, fits]) => fits(event?.[field]))
  && Object.entries(OPTIONAL).every(([field, fits]) => (event[field] ?? null) === null || fits(event[field]));
// One line of the file. A line that is not an event stays as it is, in the episode before it.
export function parse(lines, before) {
  const events = [];
  for (const line of lines) {
    let event;
    try { event = JSON.parse(line); } catch { /* shown as it is */ }
    const { episode_id = "", sim_time_s = 0 } = events.at(-1) ?? before ?? {};
    events.push(isEvent(event) ? { ...event, broken: false, line } : { episode_id, sim_time_s, broken: true, line });
  }
  return events;
}

// How an episode ended, as far as its events tell. A robot that has stopped does not go on while the judge is asked.
const stopOf = (order) => order.findLast(({ event, next_stage }) => event === "stopped" || next_stage === "STOP") ?? order.findLast(({ stage }) => stage === "STOP");
// Whether the arm had moved by this event. Nobody knows if an event before it is missing. In row 23 of
// docs/behavior.md the way is refused before the arm moves.
const STILL = ["SCAN", "SELECT", "standby", "STOP"];
function movedBy(order, event) {
  const until = order.slice(0, order.indexOf(event) + 1);
  if (until.some(({ stage, row }) => !STILL.includes(stage) && row !== 23)) return true;
  return until.every(({ seq }, i) => seq === i + 1) ? false : undefined;
}
// The event that tells how it ended. What comes behind that, such as an answer that was late, changes nothing.
const lastOf = (order) => order.findLast(({ event }) => event === "judged" || event === "error") ?? order.at(-1);
// goesOn: whether more events can come.
function ending(order, goesOn) {
  const { event, reason, next_stage, outcome } = lastOf(order), stop = stopOf(order);
  if (["judged", "stopped"].includes(event) && BY_HAND[reason]) return { state: "halt", word: BY_HAND[reason], reason };
  if (event === "judged") return { state: OUTCOMES[outcome] ? outcome : "indeterminate", word: OUTCOMES[outcome] ?? (outcome || OUTCOMES.indeterminate), reason };
  if (event === "error") return { state: "error", word: EVENTS.error, reason };
  if (stop) {
    const moved = movedBy(order, stop), [state, word] = moved ? ["failure", "움직이다 멈춤"] : moved === false ? ["stop", "집기 전에 멈춤"] : ["halt", "멈춤"];
    return { state, word, reason: stop.reason };
  }
  if (next_stage === "FINISH") return { state: "", word: "끝남", reason: "" };
  return goesOn ? { state: "", word: "진행 중", reason: "" } : { state: "cut", word: "기록이 끊김", reason: "" };
}
// The robot calls it clear when the arm has stayed in its place, even if a box fell off the desk.
const isUnsafe = ({ safety, fallen }) => safety === "violation" || fallen?.length > 0;
// The robot gives every episode a UUID. Its first eight signs are enough for a person.
const shortOf = (id) => /^[0-9a-f]{8}(?=(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}$)/.exec(id)?.[0] ?? id;
export const wentWell = ({ state, unsafe }) => !unsafe && (state === "success" || state === ""); // or it still runs
// The log is written before the record of a run. So it cannot tell that the record could not be stored, nor why the
// program broke off. `record` has what the record says, and told what the log says.
const DONE = ["success", "failure", "indeterminate", "stop", "halt"];
const LOST = {
  __proto__: null,
  // The robot writes ERROR for a run without a verdict as well, with the reason of the judge. Nothing was lost there.
  ERROR: ({ state, reason }, why) => state !== "error" && !(state === "indeterminate" && reason === why),
  STOP: ({ state }) => ["success", "cut"].includes(state),
  // Nobody can tell more than the log. If it has no end either, the run goes on or broke off.
  NONE: ({ state }) => DONE.includes(state),
  BROKEN: ({ state }) => DONE.includes(state),
};
function lostOf(own, record) {
  const { status, reason = "" } = record ?? {}, lost = LOST[status]?.(own, reason), why = said(reason);
  return lost ? { state: "error", word: EVENTS.error, reason: status === "BROKEN" ? `episode.json을 읽지 못함(${why})` : why, told: own } : own;
}
// follows: whether a robot may still write to this log. Then its newest episode can go on, and no other one, as
// long as it has no record. ended: what the server tells of the runs, by their names. A run stores its record behind
// the end of its log. So the record may still come, but not when another run has begun since then or when nobody has
// written for a while. still: how many events were there when that was so.
export function episodesOf(events, follows, ended = {}, still = 0) {
  const all = new Map(), last = new Map(), newest = follows ? events.findLast(({ broken }) => !broken)?.episode_id : undefined;
  let over = still; // nothing more comes from a run whose last event stands before this one
  for (const [i, event] of events.entries()) {
    const id = event.episode_id;
    if (!id) continue;
    if (!all.has(id)) {
      all.set(id, []);
      over = Math.max(i, still);
    }
    all.get(id).push(event);
    last.set(id, i);
  }
  const alike = new Map(); // how many IDs begin with the same eight signs
  for (const id of all.keys()) alike.set(id.slice(0, 8), (alike.get(id.slice(0, 8)) ?? 0) + 1);
  return [...all].map(([id, own]) => {
    // The robot counts its events. One that comes late stays where it is in the log, but the count tells what came last.
    // An event that was written twice is still one.
    const order = [...new Map(own.filter(({ broken }) => !broken).map((event) => [event.line, event])).values()].sort((a, b) => a.seq - b.seq);
    const twin = alike.get(id.slice(0, 8)) > 1, record = ended[id]?.status === "NONE" && last.get(id) >= over ? undefined : ended[id];
    // Whatever comes at the end, a violation stays one.
    const goesOn = id === newest && (!record || record.status === "NONE");
    return { id, twin, short: twin ? id : shortOf(id), events: own, order, record, unsafe: order.some(isUnsafe), ...lostOf(ending(order, goesOn), record) };
  });
}

// Where an episode went wrong: the event that says so, the stage and when, and the last stage that was finished.
export function troubleOf(one) {
  const { order, unsafe, told } = one, { reason, state } = told ?? one;
  if (told && wentWell({ state, unsafe })) { // only its record says so, and that has no time
    const event = order.at(-1);
    return { event, stage: "FINISH", times: [[event.sim_time_s]] };
  }
  // The robot stops, or goes to STOP, and what comes after repeats the reason. A try before may have failed
  // for the same one, but that was not the end. A log may also give no reason, and then a stop in another
  // stage than the judge names is not the reason either.
  const named = lastOf(order).fault_stage, says = (one) => (reason ? one.reason === reason : !named || one.stage === named);
  const event = order.findLast((one) => says(one) && (["stopped", "paused"].includes(one.event) || one.next_stage === "STOP"))
    ?? order.find((one) => !reason && isUnsafe(one)) ?? (state === "cut" ? order.at(-1) : order.findLast((one) => one.reason === reason));
  const before = order.slice(0, order.indexOf(event)), time = event.sim_time_s;
  const stage = named || event.stage, stop = stopOf(order), first = stop === event ? undefined : stop; // where the robot stopped, if that is another event
  // The stages before it, each until an event tells of another one or the robot stopped.
  const begun = ({ event, stage, next_stage }) => (event === "started" ? stage : event === "transition" && next_stage && ![...STILL, "FINISH"].includes(next_stage) ? next_stage : undefined);
  const runs = before.flatMap((one, i) => {
    const stage = begun(one), ends = (later) => later.stage !== stage || ["started", "stopped", "transition"].includes(later.event);
    return stage ? [{ i, stage, time: [one.sim_time_s, before.slice(i + 1).find(ends)?.sim_time_s ?? time] }] : [];
  });
  if (event.stage !== stage) {
    // Only the judge saw it, and the robot went on. So the log tells no more than when that stage ran. A run
    // is out of the question if a try failed for this reason before the last one.
    const last = runs.findLast((run) => run.stage === stage)?.i;
    const since = reason ? before.findLastIndex((one, i) => i < last && one.reason === reason) : -1;
    const may = runs.filter((run) => run.stage === stage && run.i > since);
    return { event, stage, first, times: may.map((run) => run.time), done: runs[runs.indexOf(may[0]) - 1]?.stage };
  }
  // The robot does not finish the stage in which it stops.
  const last = [stage, stop?.stage].includes(runs.at(-1)?.stage) ? runs.pop() : undefined;
  return {
    event, stage, first, times: [[time]], after: last?.stage === stage ? time - last.time[0] : undefined, done: runs.at(-1)?.stage,
    still: movedBy(order, event) === false,
  };
}

// What a log says must not move the cursor or clear the screen, so its control characters are written out.
const plain = (text) => String(text).replace(/[\0-\x1f\x7f-\x9f]/g, (one) => `\\x${one.charCodeAt(0).toString(16).padStart(2, "0")}`);
const paint = (code, text) => `\x1b[${code}m${plain(text)}\x1b[0m`;
const [RED, GREEN, YELLOW, CYAN, GREY, BOLD] = [91, 92, 93, 96, 37, 1];
// A Korean letter takes two cells.
const cells = (text) => [...text].reduce((sum, one) => sum + (/[가-힣]/.test(one) ? 2 : 1), 0);
const pad = (text, width) => text + " ".repeat(Math.max(1, width - cells(text)));

const COLOURS = { __proto__: null, stopped: RED, error: RED, rejected: YELLOW, unconfirmed: YELLOW, success: GREEN, failure: RED, indeterminate: YELLOW };
function detail({ event, reason, bin_id, asked_bin, empty, next_stage, attempt, requests, outcome, safety, fault_stage, fallen }) {
  const chosen = ["selected", "checked", "transition"].includes(event);
  return [
    next_stage && `→ ${nameOf(next_stage)}`,
    chosen && bin_id && `${bin_id}번`,
    ["selected", "stopped"].includes(event) && asked_bin && `사람이 ${asked_bin}번을 고름`,
    chosen && empty && (empty.length ? `빈 곳 ${empty.join(", ")}번` : "빈 곳 없음"),
    event === "started" && attempt > 1 && `${attempt}번째 시도`,
    event === "requested" && requests > 0 && `${requests}번째`,
    outcome && (OUTCOMES[outcome] ?? outcome), reason,
    safety && !(safety === "clear" && fallen?.length > 0) && (SAFETY[safety] ?? safety),
    fault_stage && `실패한 단계 ${nameOf(fault_stage)}`,
    fallen?.length > 0 && `떨어진 상자 ${fallen.join(", ")}`,
  ].filter(Boolean);
}

// The line of an event on the screen. A narrow one has the details in rows below, each in its own if together they need
// more than the 33 columns of a small phone. They still belong to this line, so its number is the same on every screen.
function ownLine(one, raw, narrow) {
  const { sim_time_s, stage, event, outcome, broken, line } = one;
  if (raw) return plain(line);
  if (broken) return paint(YELLOW, `읽을 수 없는 줄 · ${line}`);
  const colour = isUnsafe(one) ? RED : COLOURS[outcome] ?? COLOURS[event] ?? (one.reason ? YELLOW : 0), parts = detail(one), more = parts.join(" · ");
  const start = paint(GREY, `${sim_time_s.toFixed(3)}초 `.padStart(10)) + paint(CYAN, pad(nameOf(stage), 13));
  if (narrow) return [start + paint(colour, EVENTS[event] ?? event), ...(cells(more) > 31 ? parts : [more]).filter(Boolean).map((part) => paint(colour, `  ${part}`))].join("\r\n");
  return start + paint(colour, more ? pad(EVENTS[event] ?? event, 11) + more : EVENTS[event] ?? event);
}
// All lines, with a title above every episode. names: the short name of an ID, or all of it when another one begins like it.
export function linesOf(events, raw, narrow, names) {
  const numbers = new Map(); // of the newest event in each episode, to notice when one is left out
  return events.flatMap((one, i) => {
    const { episode_id, seq } = one, next = (numbers.get(episode_id) ?? 0) + 1;
    const title = episode_id === (events[i - 1]?.episode_id ?? "") ? [] : [...(i ? [""] : []), paint(BOLD, `에피소드 ${names?.get(episode_id) ?? shortOf(episode_id)}`)];
    if (seq > next) title.push(paint(YELLOW, `건너뛴 순번 ${next}${seq - 1 > next ? `–${seq - 1}` : ""}`));
    if (seq >= next) numbers.set(episode_id, seq);
    return [...title, ownLine(one, raw, narrow)];
  });
}
// Where the line of one of the events is, and the one behind it. And its reason as it stands there.
export function spotOf(events, one, raw, narrow) {
  const end = linesOf(events.slice(0, events.indexOf(one) + 1), raw, narrow).length;
  return { lines: [end - 1, end], words: plain(raw ? JSON.stringify(one.reason).slice(1, -1) : one.reason) };
}
