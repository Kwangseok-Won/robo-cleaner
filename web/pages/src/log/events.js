// What a run writes to logs/events.jsonl, as lines for a person. docs/spec/logger.md has the fields.
// The tables have no prototype, so a word like "constructor" is not found in them.
const STAGES = {
  __proto__: null, SCAN: "촬영", SELECT: "수납장 선택", standby: "대기", unfold: "팔 펴기", prepare: "준비", approach: "접근",
  descend: "하강", close: "집기", hold: "유지", lift: "들기", carry: "운반", lower: "내리기", release: "놓기",
  retreat: "후퇴", settle: "안착 확인", retry: "다시 집기", CHECK: "다시 확인", check: "다시 확인", STOP: "정지", FINISH: "종료",
};
const EVENTS = {
  __proto__: null, selected: "고름", checked: "확인", rejected: "쓰지 않음", started: "시작", stopped: "멈춤", transition: "넘어감",
  requested: "판정 요청", unconfirmed: "답 없음", judged: "판정", error: "오류",
};
const OUTCOMES = { __proto__: null, success: "성공", failure: "실패", indeterminate: "판정 불가" };
const SAFETY = { __proto__: null, clear: "안전 위반 없음", violation: "안전 위반", unknown: "안전 확인 못 함" };
export const nameOf = (stage) => STAGES[stage] ?? stage;

// What is shown must be of its kind. A field that is no text would break the whole page.
const isWord = (value) => typeof value === "string", isNumber = (value) => Number.isFinite(value);
const isList = (fits) => (value) => Array.isArray(value) && value.every(fits);
const NEEDED = { episode_id: isWord, stage: isWord, event: isWord, sim_time_s: isNumber };
const OPTIONAL = {
  reason: isWord, outcome: isWord, safety: isWord, next_stage: isWord, fault_stage: isWord,
  seq: isNumber, bin_id: isNumber, attempt: isNumber, requests: isNumber, empty: isList(isNumber), fallen: isList(isWord),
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
    events.push({ ...(isEvent(event) ? event : { episode_id, sim_time_s, broken: true }), line });
  }
  return events;
}

// How an episode ended, as far as its events tell.
function ending(events) {
  const last = events.findLast(({ broken }) => !broken) ?? {};
  const { event, reason, stage, next_stage } = last;
  if (event === "judged") return { state: last.outcome, word: OUTCOMES[last.outcome] ?? last.outcome, reason };
  if (event === "error") return { state: "error", word: EVENTS.error, reason };
  if (event === "stopped" && stage !== "SELECT") return { state: "failure", word: "움직이다 멈춤", reason };
  if (event === "stopped" || next_stage === "FINISH") return { state: "stop", word: "집기 전에 멈춤", reason };
  return { state: "", word: "진행 중", reason: "" };
}
// The robot gives every episode a UUID. Its first eight signs are enough for a person.
const shortOf = (id) => /^[0-9a-f]{8}(?=(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}$)/.exec(id)?.[0] ?? id;
export function episodesOf(events) {
  const all = new Map();
  for (const event of events.filter(({ episode_id }) => episode_id)) {
    if (!all.has(event.episode_id)) all.set(event.episode_id, []);
    all.get(event.episode_id).push(event);
  }
  const ids = [...all.keys()], alone = (start) => ids.filter((id) => id.startsWith(start)).length === 1;
  return [...all].map(([id, own]) => ({ id, short: alone(shortOf(id)) ? shortOf(id) : id, events: own, ...ending(own) }));
}

// Where an episode went wrong: the line that says so, the stage and when, and the last stage that was finished.
export function troubleOf({ events, reason }) {
  // The robot stops, or goes to STOP, and what comes after repeats the reason. A try before may have failed
  // for the same one, but that was not the end.
  const says = (event) => event.reason === reason;
  const stop = events.findLastIndex((event) => says(event) && (event.event === "stopped" || event.next_stage === "STOP"));
  const at = stop < 0 ? events.findLastIndex(says) : stop, before = events.slice(0, at);
  const { stage: here, sim_time_s: time } = events[at], known = events.filter(({ broken }) => !broken);
  const stage = known.at(-1).fault_stage || here; // the judge names the stage that failed
  // The stages before it, each until the next one began.
  const starts = before.flatMap((event, i) => (event.event === "started" ? [{ ...event, i }] : []));
  const runs = starts.map(({ i, stage, sim_time_s }, k) => ({ i, stage, time: [sim_time_s, starts[k + 1]?.sim_time_s ?? time] }));
  if (here !== stage) {
    // Only the judge saw it, and the robot went on. So the log tells no more than when that stage ran, after
    // the last try that failed for this reason.
    const since = before.findLastIndex(says), may = runs.filter((run) => run.stage === stage && run.i > since);
    return { at, stage, times: may.map((run) => run.time), done: runs[runs.indexOf(may[0]) - 1]?.stage };
  }
  // The robot does not finish the stage in which it stops.
  const stopped = known.findLast(({ event }) => event === "stopped")?.stage;
  const last = [stage, stopped].includes(runs.at(-1)?.stage) ? runs.pop() : undefined;
  return {
    at, stage, times: [[time]], after: last?.stage === stage ? time - last.time[0] : undefined, done: runs.at(-1)?.stage,
    still: !starts.length && known.at(-1).seq === known.length, // no line is missing, so the arm has not moved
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
function detail({ event, reason, bin_id, empty, next_stage, attempt, requests, outcome, safety, fault_stage, fallen }) {
  const chosen = ["selected", "checked", "transition"].includes(event);
  return [
    next_stage && `→ ${nameOf(next_stage)}`,
    chosen && bin_id && `${bin_id}번`,
    chosen && empty && (empty.length ? `빈 곳 ${empty.join(", ")}번` : "빈 곳 없음"),
    event === "started" && attempt > 1 && `${attempt}번째 시도`,
    event === "requested" && `${requests}번째`,
    outcome && (OUTCOMES[outcome] ?? outcome), reason,
    outcome && (SAFETY[safety] ?? safety),
    fault_stage && `실패한 단계 ${nameOf(fault_stage)}`,
    fallen?.length > 0 && `떨어진 상자 ${fallen.join(", ")}`,
  ].filter(Boolean);
}

// The lines of the screen, with a title above every episode. A narrow screen has the details below.
export function linesOf(events, raw, narrow) {
  const numbers = new Map(); // of the last event in each episode. The robot counts them, so a lost one is noticed
  return events.flatMap((one, i) => {
    const { episode_id, seq, sim_time_s, stage, event, outcome, broken, line } = one;
    const title = episode_id === (events[i - 1]?.episode_id ?? "") ? [] : [...(i ? [""] : []), paint(BOLD, `에피소드 ${shortOf(episode_id)}`)];
    const next = (numbers.get(episode_id) ?? 0) + 1;
    if (seq > next) title.push(paint(YELLOW, `기록에 없는 사건 · 순번 ${next}${seq - 1 > next ? `–${seq - 1}` : ""}`));
    if (seq >= next) numbers.set(episode_id, seq);
    if (raw) return [...title, plain(line)];
    if (broken) return [...title, paint(YELLOW, `읽을 수 없는 줄 · ${line}`)];
    const colour = COLOURS[outcome] ?? COLOURS[event] ?? (one.reason ? YELLOW : 0), parts = detail(one), more = parts.join(" · ");
    const start = paint(GREY, `${sim_time_s.toFixed(3)}초 `.padStart(10)) + paint(CYAN, pad(nameOf(stage), 13));
    if (narrow) return [...title, start + paint(colour, EVENTS[event] ?? event), ...(cells(more) > 34 ? parts : [more]).filter(Boolean).map((part) => paint(colour, `  ${part}`))];
    return [...title, start + paint(colour, more ? pad(EVENTS[event] ?? event, 11) + more : EVENTS[event] ?? event)];
  });
}
