import { readFileSync } from "node:fs";
import { devices, expect, test as base } from "@playwright/test";
import { episodesOf, linesOf, parse, spotOf, troubleOf } from "../src/log/events.js";
import { readReasons } from "../plugins.js";
import { contrast } from "./contrast.mjs";
import { git, root } from "./git.mjs";
import { pull } from "./pull.mjs";

const read = (path) => readFileSync(new URL(path, root), "utf8");
const records = {
  bin8: "docs/demo/bin8_events.jsonl", day11: "docs/demo/day11/logs/events.jsonl", recheck: "docs/demo/recheck.jsonl",
  ros2: "docs/demo/ros2_events.jsonl", day12: "docs/demo/day12/events.jsonl",
};
const linesIn = (id) => read(records[id]).trimEnd().split("\n");

const terminal = (page) => page.getByRole("textbox", { name: "실행 로그, 읽기 전용" });
const record = (page) => page.getByRole("combobox", { name: "기록" });
const episode = (page) => page.getByRole("combobox", { name: "에피소드" });
const said = (page) => page.getByRole("status").first();
const press = (page, name) => page.getByRole("button", { name, exact: true }).click();
// The rows of the terminal that a person sees now.
const rows = (page) => page.locator(".xterm-rows > div").evaluateAll((all) => all.map((one) => one.textContent.replaceAll("\u00a0", " ").trimEnd()));
const tidy = (row) => row.replace(/\s+/g, " ").trim();
const words = async (page) => (await rows(page)).filter(Boolean).map(tidy);
// Every number beside the text as the browser draws it, with the rows of its line. Rows without a number go on with that line.
const numbered = (page) => page.locator(".xterm-rows > div").evaluateAll((all) => {
  const lines = [];
  for (const row of all) {
    const number = getComputedStyle(row, "::before").content.split('"')[1], text = row.textContent.replaceAll("\u00a0", " ").trimEnd();
    if (number) lines.push([Number(number), [text]]);
    else if (text) (lines.at(-1) ?? lines[lines.push([0, []]) - 1])[1].push(text);
  }
  return lines;
});
const handle = (page) => page.getByRole("separator", { name: "터미널 높이" });
// Goes to the end of a log with this many lines. While they are still being written, the terminal goes back to its beginning.
const toEnd = (page, count) => expect(async () => {
  await terminal(page).press("End");
  expect((await numbered(page)).at(-1)?.[0]).toBe(count);
}).toPass();
// The terminal draws in the next frame.
const drawn = (page) => page.evaluate(() => new Promise((done) => requestAnimationFrame(() => requestAnimationFrame(done))));

const phone = { ...devices["iPhone 13"], defaultBrowserType: undefined };
// Wide, but without a mouse: the terminal shows all lines at once.
const tablet = { ...devices["iPad Pro 11 landscape"], defaultBrowserType: undefined };

async function open(page, address = "") {
  await page.goto("about:blank");
  await page.goto(`/log.html${address && `#${address}`}`);
  await expect(said(page)).toContainText("사건");
  await expect.poll(() => words(page)).not.toEqual([]);
}
const test = base.extend({
  log: async ({ page }, use) => {
    const problems = [];
    page.on("pageerror", (error) => problems.push(error.message));
    page.on("console", (message) => { if (["error", "warning"].includes(message.type())) problems.push(message.text()); });
    await page.setViewportSize({ width: 1280, height: 860 });
    await open(page);
    await use(page);
    expect(problems).toEqual([]);
  },
});

// The comparison page tells the same stages. Its script has the names.
const STAGES = Object.fromEntries([...read("web/compare/compare.js").split("const label = {")[1].split("}")[0].matchAll(/(\w+): "([^"]+)"/g)].map(([, id, name]) => [id, name]));
Object.assign(STAGES, { SCAN: "촬영", STOP: "정지" });
const EVENTS = { selected: "고름", started: "시작", stopped: "멈춤", judged: "판정", requested: "판정 요청", unconfirmed: "답 없음", error: "오류", transition: "넘어감" };
const OUTCOMES = { success: "성공", failure: "실패", indeterminate: "판정 불가" };
const SAFETY = { clear: "안전 위반 없음", violation: "안전 위반", unknown: "안전 확인 못 함" };
function sentence(event) {
  const empty = event.empty && `빈 곳 ${event.empty.join(", ")}번`;
  const more = {
    selected: [`${event.bin_id}번`, empty],
    transition: [`→ ${STAGES[event.next_stage]}`, event.bin_id && `${event.bin_id}번`, empty, event.reason],
    requested: [`${event.requests}번째`],
    judged: [OUTCOMES[event.outcome], event.reason, SAFETY[event.safety]],
  }[event.event] ?? [event.reason];
  return [`${event.sim_time_s.toFixed(3)}초`, STAGES[event.stage], EVENTS[event.event], more.filter(Boolean).join(" · ")].filter(Boolean).join(" ");
}
// Every row of a record: a title above each episode, and an empty row above each title but the first. raw: as it is in the file.
function rowsOf(id, raw) {
  const all = linesIn(id), events = all.map((line) => JSON.parse(line));
  return events.flatMap((event, i) => {
    const before = events[i - 1]?.episode_id;
    return [...(event.episode_id === before ? [] : [...(before ? [""] : []), `에피소드 ${event.episode_id.slice(0, 8)}`]), raw ? all[i] : sentence(event)];
  });
}

test("every record shows each of its events, in the order of the file", async ({ browser }) => {
  const page = await browser.newPage(tablet);
  for (const id of Object.keys(records)) {
    await open(page, id);
    await expect.poll(async () => (await rows(page)).map(tidy), id).toEqual(rowsOf(id));
    await page.getByLabel("원문 보기").check();
    // A long line goes on in the next row.
    await expect.poll(async () => (await rows(page)).filter((row) => !row.startsWith("에피소드")).join("")).toBe(linesIn(id).join(""));
  }
  await page.close();
});

test("an episode can be chosen, and a link opens it", async ({ log, page }) => {
  await expect(said(log)).toHaveText("에피소드 2개, 사건 27건. 성공 1, 실패 1.");
  expect(await episode(log).locator("option").allTextContents()).toEqual(["모두", "1. 20b1a087 · 성공", "2. 120e231c · 실패 · Lost grip at carry"]);
  await episode(log).selectOption({ index: 2 });
  await expect(said(log)).toHaveText("사건 12건, 5.35초. 실패");
  const own = linesIn("bin8").map((line) => JSON.parse(line)).filter(({ episode_id }) => episode_id.startsWith("120e231c"));
  await expect.poll(() => words(log)).toEqual(["에피소드 120e231c", ...own.map(sentence)]);
  await expect(log.getByRole("link", { name: "할 일" })).toHaveAttribute("href", /runbook\.md#움직이다가-실패했을-때$/);
  expect(new URL(log.url()).hash).toBe("#bin8/120e231c");

  await open(log, "ros2");
  await expect(said(log)).toHaveText("에피소드 6개, 사건 97건. 성공 2, 실패 2, 판정 불가 1, 오류 1.");
  const headings = read("docs/runbook.md").match(/(?<=^#+ ).*$/gm).map((words) => words.replaceAll(" ", "-"));
  for (const [reason, heading] of [["missing_samples", "실행이-안-될-때"], ["judge_unavailable", "멈추거나-실패하면"], ["Lost grip at carry", "움직이다가-실패했을-때"]]) {
    await episode(log).selectOption(await episode(log).locator("option", { hasText: reason }).first().getAttribute("value"));
    await expect(log.getByRole("link", { name: "할 일" })).toHaveAttribute("href", new RegExp(`/runbook\\.md#${heading}$`));
    expect(headings).toContain(heading);
  }
  await open(log, "ros2/5728bb99");
  await expect(said(log)).toHaveText("사건 18건, 8.3초. 성공");
  await log.evaluate(() => { location.hash = "recheck"; });
  await expect(record(log)).toHaveValue("recheck");
  await expect(said(log)).toHaveText("에피소드 1개, 사건 6건. 집기 전에 멈춤 1.");
  await episode(log).selectOption({ index: 1 });
  await expect(log.getByRole("link", { name: "할 일" })).toHaveAttribute("href", /#집기-전에-멈췄을-때$/);
  await record(log).selectOption("day12"); // another record starts with all of its episodes
  await expect(said(log)).toHaveText("에피소드 30개, 사건 382건. 성공 23, 실패 2, 집기 전에 멈춤 5.");
  await record(log).selectOption("recheck"); // and so does the first one, when somebody comes back
  await expect(said(log)).toContainText("에피소드 1개");
  await expect(episode(log)).toHaveValue("");
  for (const wrong of ["nothing/here", "constructor", "__proto__/x", "%", "ros2/%2"]) {
    await open(log, wrong);
    await expect(record(log)).toHaveValue("bin8");
  }
  await open(log, "bin8/nothing");
  await expect(said(log)).toContainText("에피소드 2개");

  await page.goto("/eval.html#day12/layout/107");
  await page.getByRole("region", { name: "고른 배치" }).getByRole("link", { name: "실행 로그" }).click();
  const { episode_id } = Object.fromEntries(read("docs/demo/day12/layout.csv").split("\n").filter((row, i) => !i || row.startsWith("107,")).map((row) => row.split(",")).reduce((names, values) => names.map((name, i) => [name, values[i]])));
  await expect(page).toHaveURL(new RegExp(`/log\\.html#day12/${episode_id.slice(0, 8)}$`));
  await expect(said(page)).toContainText("사건");
  await expect.poll(async () => (await words(page))[0]).toBe(`에피소드 ${episode_id.slice(0, 8)}`);
  await page.goto("/eval.html#day13/v091_same_layout/107"); // no log of it is stored
  await expect(page.getByRole("heading", { name: "시드 107" })).toBeVisible();
  await expect(page.getByRole("region", { name: "고른 배치" }).getByText("실행 로그")).toHaveCount(0);
});

// What went wrong, as the file tells it. The robot stops, and the judge repeats its reason. Before the grasp
// two transitions have it: to STOP, and from there to the end.
const troubles = Object.keys(records).flatMap((id) => {
  const events = linesIn(id).map((line) => JSON.parse(line)), all = [...new Set(events.map(({ episode_id }) => episode_id))];
  return all.flatMap((episode_id, i) => {
    const own = events.filter((event) => event.episode_id === episode_id), { reason, outcome } = own.at(-1);
    if (!reason) return [];
    const at = own.findLastIndex((event) => event.reason === reason && (event.event === "stopped" || event.next_stage === "STOP"));
    const { sim_time_s: time, stage } = own.at(at); // otherwise the last one
    const begun = own.filter(({ event }) => event === "started").map((event) => [event.stage, event.sim_time_s]);
    const own_start = begun.at(-1)?.[0] === stage ? begun.pop()[1] : null, done = begun.at(-1)?.[0];
    return [{ id, number: i + 1, short: episode_id.slice(0, 8), reason, stopped: !done && !outcome, stage: STAGES[stage], words: `${time.toFixed(3)}초, ${STAGES[stage]}(${stage}) 단계`
      + `${own_start === null ? "" : `를 시작하고 ${(time - own_start).toFixed(3)}초 뒤`}입니다. ${done ? `${STAGES[done]} 단계까지는 마쳤습니다.` : "팔은 움직이기 전입니다."}` }];
  });
});

test("an episode that went wrong tells when, at which stage and which line of code says so", async ({ log }) => {
  expect(troubles.length).toBe(13);
  const { commit, found } = readReasons(root, true); // the built page has the code of the commit
  for (const { id, short, reason, words, stopped } of troubles) {
    await open(log, `${id}/${short}`);
    const place = log.getByRole("region", { name: stopped ? "멈춘 곳" : "문제가 난 곳" });
    await expect(place.locator("p").first(), short).toHaveText(`${stopped ? "멈춘 곳" : "문제가 난 곳"} ${words}`);
    await expect(place.locator("p").last()).toContainText(reason);
    await expect(place.locator("p")).toHaveCount(2); // the robot stopped nowhere else
    const names = await place.locator("span code").evaluateAll((all) => all.map((one) => [one.textContent, one.closest("a")?.getAttribute("href"), one.parentElement.textContent]));
    expect(names.length, reason).toBeGreaterThan(0);
    for (const [name, link, words] of names) {
      const [file, line] = name.split(":"), { shared } = Object.values(found).flat().find((place) => place.name === name);
      expect([link, words]).toEqual(shared ? [`https://github.com/Kwangseok-Won/robo-cleaner/blob/${commit}/${file}#L${line}`, name] : [undefined, `${name} (이 PC의 파일)`]);
      // The line of code has the words of the reason, with {…} for what differs from episode to episode.
      const code = git("show", `HEAD:${file}`).split("\n")[line - 1], first = reason.split(/[[\d]| at /)[0].trim();
      expect(code, `${name} ${reason}`).toContain(`"${first}`);
    }
  }
  // Two programs write this reason, and the log does not say which of them did.
  const two = troubles.find(({ reason }) => reason === "missing_samples");
  await open(log, `${two.id}/${two.short}`);
  await expect(log.locator(".trouble span code")).toHaveText([/^scripts\/bin_record\.py:\d+$/, /^docker\/judge_episode\.py:\d+$/]);
  await open(log, "bin8/20b1a087"); // one that went well
  await expect(log.getByRole("region")).toHaveCount(0);
});

test("the button goes to the line with the reason, wherever the search has been", async ({ log }) => {
  await log.setViewportSize({ width: 1000, height: 560 }); // too low for all lines
  await open(log, "ros2/5728bb99".replace("5728bb99", troubles.find(({ id, reason }) => id === "ros2" && reason.startsWith("Lost")).short));
  const marked = () => log.evaluate(() => {
    const mark = document.querySelector(".xterm-selection > div")?.getBoundingClientRect();
    const row = mark && [...document.querySelectorAll(".xterm-rows > div")].find((one) => Math.abs(one.getBoundingClientRect().top - mark.top) < 4);
    return row?.textContent.replaceAll("\u00a0", " ").replace(/\s+/g, " ").trim();
  });
  const first = expect.stringMatching(/운반 멈춤 Lost grip at carry$/);
  for (const before of [null, "종료", "Lost grip at carry"]) {
    if (before) {
      await log.getByLabel("찾기").fill(before);
      await press(log, "다음");
    }
    await press(log, "그 줄 보기");
    await expect.poll(marked, `${before}`).toEqual(first);
    await expect(log.getByLabel("찾기")).toHaveValue("Lost grip at carry");
    await expect(log.getByRole("search").getByRole("status")).toHaveText("2곳 가운데 1번째"); // the judge repeats it
  }
});

test("a record lists the episodes that stopped or failed", async ({ log }) => {
  for (const id of Object.keys(records)) {
    await open(log, id);
    const own = troubles.filter((one) => one.id === id), buttons = log.locator(".troubled button");
    expect(await buttons.allTextContents(), id).toEqual(own.map(({ number, stage }) => `${number}번 · ${stage}`));
    if (!own.length) continue;
    await buttons.last().click();
    await expect(log).toHaveURL(new RegExp(`#${id}/${own.at(-1).short}$`));
    await expect(log.locator(".trouble p").last().locator("code").first()).toHaveText(own.at(-1).reason);
    await expect(log.locator(".troubled")).toHaveCount(0);
  }
});

const bare = (lines) => lines.map((line) => line.replace(/\x1b\[\d+m/g, ""));

test("events of a second try have words too", () => {
  const event = (more) => JSON.stringify({ episode_id: "e", seq: 1, sim_time_s: 1, bin_id: 7, attempt: 1, reason: "", ...more });
  const lines = bare(linesOf(parse([
    event({ stage: "retry", event: "started", reason: "empty_grasp" }),
    event({ stage: "SELECT", event: "rejected", reason: "Missing marker IDs: [8]", empty: null }),
    event({ stage: "SELECT", event: "selected", empty: [7] }),
    event({ stage: "close", event: "started", attempt: 2 }),
    event({ stage: "CHECK", event: "checked", empty: [] }),
    event({ stage: "check", event: "started" }),
    event({ stage: "FINISH", event: "requested", requests: 2 }),
    event({ stage: "FINISH", event: "requested" }), // nobody has counted them
    event({ stage: "FINISH", event: "requested", requests: null }),
    event({ stage: "FINISH", event: "judged", outcome: "failure", safety: "violation", reason: "out_of_bounds", fault_stage: "carry", fallen: ["box", "stored_6"] }),
    event({ stage: "dance", event: "sung" }), // not known yet
    event({ stage: "toString", event: "constructor" }), // every object has these
  ])));
  expect(lines.map((line) => line.replace(/\s+/g, " ").trim())).toEqual([
    "에피소드 e", "1.000초 빈손 후퇴 시작 empty_grasp", "1.000초 수납장 선택 쓰지 않음 Missing marker IDs: [8]", "1.000초 수납장 선택 고름 7번 · 빈 곳 7번",
    "1.000초 집기 시작 2번째 시도", "1.000초 다시 확인 확인 7번 · 빈 곳 없음", "1.000초 다시 확인 시작",
    "1.000초 종료 판정 요청 2번째", "1.000초 종료 판정 요청", "1.000초 종료 판정 요청",
    "1.000초 종료 판정 실패 · out_of_bounds · 안전 위반 · 실패한 단계 운반 · 떨어진 상자 box, stored_6", "1.000초 dance sung", "1.000초 toString constructor",
  ]);
  // The robot calls it clear when the arm has stayed in its place. That must not stand beside a box on the floor.
  for (const [outcome, word] of [["failure", "실패"], ["indeterminate", "판정 불가"]]) { // red, whatever the judge can tell
    const [, fell] = linesOf(parse([event({ stage: "FINISH", event: "judged", outcome, safety: "clear", reason: "Box fell off the desk", fallen: ["stored_6"] })]));
    expect(bare([fell])[0].replace(/\s+/g, " ").trim()).toBe(`1.000초 종료 판정 ${word} · Box fell off the desk · 떨어진 상자 stored_6`);
    expect(fell).toContain("\x1b[91m판정");
  }
});

test("the end of an episode is told in one word", () => {
  const all = (follows, ...events) => episodesOf(parse(events.map((more, i) => JSON.stringify({ episode_id: "e", seq: i + 1, sim_time_s: 1, stage: "carry", event: "started", reason: "", ...more }))), follows);
  const ends = (...events) => all(true, ...events).map(({ word, state }) => [word, state]);
  expect(ends({})).toEqual([["진행 중", ""]]);
  expect(ends({}, { event: "stopped", reason: "Lost grip at carry" })).toEqual([["움직이다 멈춤", "failure"]]);
  expect(ends({ stage: "SELECT", event: "stopped", reason: "No empty bin" })).toEqual([["집기 전에 멈춤", "stop"]]);
  expect(ends({ stage: "STOP", event: "transition", next_stage: "FINISH" })).toEqual([["집기 전에 멈춤", "stop"]]);
  const go = (stage, next_stage) => ({ stage, event: "transition", next_stage }), lost = "Missing marker IDs: [8]";
  expect(ends(go("SCAN", "SELECT"), { ...go("SELECT", "STOP"), reason: lost })).toEqual([["집기 전에 멈춤", "stop"]]); // the log may end here
  expect(ends(go("SELECT", "APPROACH"), { ...go("APPROACH", "STOP"), reason: lost })).toEqual([["움직이다 멈춤", "failure"]]);
  expect(ends(go("SCAN", "SELECT"), go("SELECT", "FINISH"))).toEqual([["끝남", ""]]); // somebody only asked where the box would go
  // The planner may refuse the whole path before the arm moves. After an empty grasp it has moved.
  const chosen = { stage: "SELECT", event: "selected" }, wait = { stage: "standby" };
  expect(ends(chosen, wait, { stage: "standby", event: "stopped", reason: "Unsafe joint goal" })).toEqual([["집기 전에 멈춤", "stop"]]);
  const again = [{ stage: "SELECT", event: "rejected", reason: lost }, { stage: "SELECT", event: "stopped", reason: lost }];
  expect(ends(chosen, wait, { stage: "close" }, { stage: "retry", reason: "empty_grasp" }, ...again)).toEqual([["움직이다 멈춤", "failure"]]);
  // What is missing may tell that it has moved.
  expect(ends(chosen, { ...again[1], seq: 9 })).toEqual([["멈춤", "halt"]]);
  expect(ends(chosen, { stage: "close", seq: 5 }, { ...again[1], seq: 9 })).toEqual([["움직이다 멈춤", "failure"]]);
  expect(ends({ stage: "FINISH", event: "error", reason: "judge_unavailable" })).toEqual([["오류", "error"]]);
  expect(ends({ stage: "FINISH", event: "judged", outcome: "indeterminate" })).toEqual([["판정 불가", "indeterminate"]]);
  expect(ends({ stage: "FINISH", event: "judged" })).toEqual([["판정 불가", "indeterminate"]]); // of what is not told nothing is known
  expect(ends({ stage: "FINISH", event: "judged", outcome: "" })).toEqual([["판정 불가", "indeterminate"]]);
  expect(ends({ stage: "FINISH", event: "judged", outcome: "partial" })).toEqual([["partial", "indeterminate"]]);
  // An event that comes late does not start the episode again.
  expect(ends({}, { seq: 3, stage: "FINISH", event: "judged", outcome: "failure", safety: "violation" }, { seq: 2 })).toEqual([["실패", "failure"]]);
  // A robot that has stopped has failed, also while the judge does not answer.
  const asked = { stage: "FINISH", event: "requested" }, silent = { stage: "FINISH", event: "unconfirmed", reason: "response_timeout" }, stop = { event: "stopped", reason: "Lost grip at carry" };
  expect(ends({}, stop, asked)).toEqual([["움직이다 멈춤", "failure"]]);
  expect(ends({}, stop, asked, silent, asked)).toEqual([["움직이다 멈춤", "failure"]]);
  expect(ends({}, asked, silent)).toEqual([["진행 중", ""]]);
  expect(ends({ broken: true })).toEqual([["진행 중", ""]]); // a field of the file is no word of this page
  // What comes behind the end changes nothing.
  const failed = { stage: "FINISH", event: "judged", outcome: "failure", reason: "Upper box turned" };
  for (const late of [silent, go("CHECK", "FINISH"), { stage: "settle" }]) {
    expect(ends({}, failed, late)).toEqual([["실패", "failure"]]);
    expect(ends({}, { stage: "FINISH", event: "error", reason: "judge_unavailable" }, late)).toEqual([["오류", "error"]]);
  }
  // Only the newest episode can go on, and only while a robot may still write. Any other one was cut off.
  expect(ends({ episode_id: "a" }, { episode_id: "b", stage: "FINISH", event: "judged", outcome: "success" }, { episode_id: "c" }).map(([word]) => word)).toEqual(["기록이 끊김", "성공", "진행 중"]);
  expect(ends({ episode_id: "a" }, { episode_id: "b" }, { episode_id: "a", seq: 2 }).map(([word]) => word)).toEqual(["진행 중", "기록이 끊김"]); // two robots
  expect(all(false, {}).map(({ word, state }) => [word, state])).toEqual([["기록이 끊김", "cut"]]);
  expect(all(false, go("SELECT", "FINISH")).map(({ word }) => word)).toEqual(["끝남"]);
  // In row 23 of docs/behavior.md the way was refused, and the arm has not moved.
  expect(ends(go("SCAN", "SELECT"), go("SELECT", "APPROACH"), { ...go("APPROACH", "SELECT"), row: 23, reason: "x" }, { ...go("SELECT", "STOP"), reason: "x" })).toEqual([["집기 전에 멈춤", "stop"]]);
  // A box that fell off the desk is a violation, whatever the judge says about the arm.
  const unsafe = (more) => all(true, { stage: "FINISH", event: "judged", outcome: "failure", ...more })[0].unsafe;
  for (const safety of ["clear", "unknown", undefined]) expect(unsafe({ safety, fallen: ["stored_6"] }), safety).toBe(true);
  for (const fallen of [[], null, undefined]) expect(unsafe({ safety: "clear", fallen }), `${fallen}`).toBe(false);
});

test("an event that was written twice is one", () => {
  const all = ["SCAN", "SELECT", "SCAN"].map((stage, i) => JSON.stringify({ episode_id: "e", seq: i + 1, sim_time_s: 0, stage, event: "transition", next_stage: i < 2 ? "SELECT" : "STOP", reason: i < 2 ? "" : "Missing marker IDs: [8]" }));
  for (const lines of [all, [all[0], ...all], [...all, all[1]]]) {
    const [one] = episodesOf(parse(lines)), { still } = troubleOf(one);
    expect([one.order.map(({ seq }) => seq), one.events.length, one.word, still]).toEqual([[1, 2, 3], lines.length, "집기 전에 멈춤", true]);
  }
});

test("the lines of every event are known in every view", () => {
  for (const id of Object.keys(records)) for (const raw of [false, true]) for (const narrow of [false, true]) {
    const events = parse(linesIn(id)), lines = bare(linesOf(events, raw, narrow));
    let behind = 0;
    for (const one of events) {
      const { lines: [first, end], words } = spotOf(events, one, raw, narrow), own = lines.slice(first, end).join("\n");
      expect(lines.slice(behind, first).every((line) => /^(에피소드 .*|)$/.test(line))).toBe(true); // between them are only titles
      expect(own.startsWith(raw ? one.line : `${one.sim_time_s.toFixed(3)}초`.padStart(9))).toBe(true);
      expect(own).toContain(words);
      behind = end;
    }
    expect(behind).toBe(lines.length);
  }
});

// One episode from its rows: a stage, its time, and more when it did not only start.
const told = (...rows) => rows.map(([stage, sim_time_s, more], i) => (typeof stage === "string"
  ? JSON.stringify({ episode_id: "e", seq: i + 1, sim_time_s, stage, event: "started", reason: "", ...more }) : stage.line));
function placeIn(...rows) {
  const { event: { seq }, ...place } = troubleOf(episodesOf(parse(told(...rows)))[0]);
  return { seq, ...place };
}
const stop = (reason) => ({ event: "stopped", reason }), end = (reason, fault_stage) => ({ event: "judged", outcome: "failure", reason, fault_stage });

test("the place is where the episode ended, not where a try before had failed", () => {
  const first = [["approach", 2], ["descend", 3], ["close", 4, { attempt: 1 }], ["hold", 4.5], ["retry", 5, { attempt: 1, reason: "empty_grasp" }]];
  const second = [["prepare", 10], ["descend", 11], ["close", 12, { attempt: 2 }], ["hold", 12.5]];
  const again = [["retry", 13, { attempt: 2, reason: "empty_grasp" }], ["CHECK", 17, { event: "checked" }]];
  // Twice nothing was in the hand. The robot takes a last photograph and gives up.
  expect(placeIn(...first, ...second, ...again, ["CHECK", 17, stop("empty_grasp")], ["FINISH", 17, end("empty_grasp", "CHECK")]))
    .toEqual({ seq: 12, stage: "CHECK", times: [[17]], after: undefined, done: "retry", still: false });
  expect(placeIn(...first, ...second, ["retry", 13, { reason: "empty_grasp" }], ["CHECK", 17, stop("empty_grasp")]).seq).toBe(11); // a started retry stops nothing
  // Only the judge says so, and names the stage. That was in the second try, because the first one led to it.
  for (const more of [[], [[{ line: "half of" }]]]) { // the last line may be broken
    expect(placeIn(...first, ...second, ["lift", 13], ["FINISH", 15, end("empty_grasp", "close")], ...more))
      .toEqual({ seq: 11, stage: "close", times: [[12, 12.5]], done: "descend" });
  }
  // The retry after the second try belongs to it as well.
  expect(placeIn(...first, ...second, ...again, ["FINISH", 17, end("empty_grasp", "close")])).toEqual({ seq: 12, stage: "close", times: [[12, 12.5]], done: "descend" });
  // What the judge saw once stays, so this may have been in both tries.
  expect(placeIn(...first, ...second, ["FINISH", 15, end("out_of_bounds", "descend")])).toEqual({ seq: 10, stage: "descend", times: [[3, 4], [11, 12]], done: "approach" });
  expect(placeIn(...first, ...second, ["FINISH", 15, end("out_of_bounds", "hold")])).toMatchObject({ times: [[4.5, 5], [12.5, 15]] });
  // The answer came late, and a line between is broken.
  expect(placeIn(["carry", 5], ["carry", 6, stop("Lost grip at carry")], ["FINISH", 6, { event: "requested" }], [{ line: "half of" }], ["FINISH", 6, { event: "unconfirmed", reason: "response_timeout" }], ["FINISH", 6, end("Lost grip at carry", "carry")]))
    .toMatchObject({ seq: 2, stage: "carry", times: [[6]], after: 1 });
  // An event that comes late is counted where it belongs.
  expect(placeIn(["lift", 4], ["FINISH", 6, { ...end("Lost grip at carry", "carry"), seq: 4 }], ["carry", 6, { ...stop("Lost grip at carry"), seq: 3 }], ["carry", 5, { seq: 2 }]))
    .toMatchObject({ seq: 3, stage: "carry", times: [[6]], after: 1, done: "lift" });
  // Without a reason the stop still tells the place, or the judge does.
  expect(placeIn(["lift", 4], ["carry", 5], ["carry", 6, stop("")], ["FINISH", 6, end("", "carry")])).toMatchObject({ seq: 3, stage: "carry", times: [[6]], after: 1, done: "lift" });
  expect(placeIn(["lift", 4], ["carry", 5], ["carry", 6, stop("Lost grip at carry")], ["FINISH", 6, end("", "")])).toMatchObject({ seq: 3, stage: "carry", times: [[6]], after: 1, done: "lift" });
  expect(placeIn(["lift", 4], ["carry", 5], ["lower", 6], ["FINISH", 8, end("", "carry")])).toEqual({ seq: 4, stage: "carry", times: [[5, 6]], done: "lift" });
  expect(placeIn(...first, ...second, ["FINISH", 15, end("", "descend")])).toMatchObject({ times: [[3, 4], [11, 12]] }); // in either try
  expect(placeIn(["lift", 4], ["carry", 5], ["FINISH", 8, end("", "")])).toMatchObject({ seq: 3, stage: "FINISH", times: [[8]], after: undefined, done: "carry" });
  // The judge names another stage than the one in which the robot stopped. Its reason is not the one of the judge.
  expect(placeIn(["lift", 4], ["carry", 5], ["carry", 6, stop("Lost grip at carry")], ["FINISH", 6, end("", "lift")])).toMatchObject({ seq: 4, stage: "lift", times: [[4, 5]], first: { seq: 3 } });
  expect(placeIn(["lift", 4], ["carry", 5], ["carry", 6, stop("Lost grip at carry")], ["FINISH", 6, end("out_of_bounds", "lift")])).toMatchObject({ seq: 4, stage: "lift", times: [[4, 5]], first: { seq: 3 } });
  expect(placeIn(["lift", 4], ["carry", 5], ["carry", 6, stop("Lost grip at carry")], ["FINISH", 6, end("", "carry")])).toMatchObject({ seq: 3, stage: "carry", times: [[6]], first: undefined });
});

test("where a log was cut off, its last event is the place", () => {
  expect(placeIn(["lift", 4], ["carry", 5.205])).toMatchObject({ seq: 2, stage: "carry", times: [[5.205]], after: undefined, done: "lift" });
  expect(placeIn(["hold", 4], ["retry", 5, { reason: "empty_grasp" }], ["SELECT", 8, { event: "rejected", reason: "Missing marker IDs: [8]" }])).toMatchObject({ seq: 3, stage: "SELECT", times: [[8]], done: "retry" });
  expect(placeIn(["lift", 4], ["carry", 5, { event: "checked", safety: "violation" }], ["lower", 6])).toMatchObject({ seq: 2, stage: "carry" }); // a violation counts more
});

test("a stage ends with the first event of another one", () => {
  // The robot had finished the carry when it asked the judge.
  expect(placeIn(["carry", 5], ["FINISH", 6, { event: "requested" }], ["FINISH", 8, end("out_of_bounds", "carry")])).toMatchObject({ times: [[5, 6]] });
  expect(placeIn(["carry", 5], ["carry", 5.5, { event: "checked" }], ["FINISH", 8, end("out_of_bounds", "carry")])).toMatchObject({ times: [[5, 8]] });
  // A log of the state machine tells the stages by the ways between them.
  const go = (stage, time, next_stage, more) => [stage, time, { event: "transition", next_stage, ...more }], lost = { reason: "Lost grip at carry" };
  const all = [go("SCAN", 0, "SELECT"), go("SELECT", 0, "APPROACH"), go("APPROACH", 3, "GRASP"), go("GRASP", 4.1, "CARRY")];
  expect(placeIn(...all, go("CARRY", 5.35, "STOP", lost))).toMatchObject({ seq: 5, stage: "CARRY", times: [[5.35]], done: "GRASP", still: false });
  expect(placeIn(...all, go("CARRY", 5.2, "CHECK"), go("CHECK", 6, "FINISH"), ["FINISH", 6, end("out_of_bounds", "GRASP")])).toMatchObject({ stage: "GRASP", times: [[3, 4.1]], done: "APPROACH" });
  expect(placeIn(go("SCAN", 0, "SELECT"), go("SELECT", 0, "STOP", lost))).toMatchObject({ done: undefined, still: true });
  expect(placeIn(...all.slice(0, 2), go("APPROACH", 2, "STOP", lost))).toMatchObject({ stage: "APPROACH", done: undefined }); // a photograph is no movement
});

test("only a stage that was finished counts as finished", () => {
  const silent = ["FINISH", 6, { event: "error", reason: "judge_unavailable" }];
  expect(placeIn(["carry", 5], ["carry", 6, stop("Lost grip at carry")], silent)).toMatchObject({ stage: "FINISH", done: undefined, still: false });
  expect(placeIn(["lift", 4], ["carry", 5], ["carry", 6, stop("Lost grip at carry")], silent)).toMatchObject({ stage: "FINISH", after: undefined, done: "lift", first: { seq: 3 } });
  expect(placeIn(["retreat", 4], ["settle", 5], silent)).toMatchObject({ stage: "FINISH", done: "settle" }); // here the arm had done its part
  expect(placeIn(["lift", 4], ["carry", 5], ["carry", 6, { event: "error", reason: "x" }])).toMatchObject({ stage: "carry", after: 1, done: "lift" });
  expect(placeIn(["SELECT", 0, { event: "selected" }], ["SELECT", 0, stop("x")])).toMatchObject({ stage: "SELECT", done: undefined, still: true }); // the arm has not moved
  expect(placeIn(["lift", 6, stop("x")])).toMatchObject({ stage: "lift", done: undefined, still: false }); // here it must have
  expect(placeIn(["SELECT", 0, { event: "selected" }], ["standby", 0], ["standby", 0, stop("x")])).toMatchObject({ stage: "standby", done: undefined, still: true });
  const lost = "Missing marker IDs: [8]"; // in the photograph after an empty grasp
  expect(placeIn(["hold", 4], ["retry", 5, { reason: "empty_grasp" }], ["SELECT", 8, { event: "rejected", reason: lost }], ["SELECT", 8, stop(lost)])).toMatchObject({ seq: 4, stage: "SELECT", done: "retry", still: false });
  // Something is missing in the log, so nobody knows whether the arm had moved.
  for (const numbers of [[2, 3], [2, 2], [1, 3], [1, 1]]) {
    expect(placeIn(["SELECT", 8, { event: "selected", seq: numbers[0] }], ["SELECT", 9, { ...stop("x"), seq: numbers[1] }]), `${numbers}`).toMatchObject({ stage: "SELECT", done: undefined, still: false });
  }
  expect(placeIn(["lift", 4], ["FINISH", 6, end("x", "carry")])).toEqual({ seq: 2, stage: "carry", times: [], done: undefined });
});

test("an event that is not in the log is told", () => {
  const event = (episode_id, seq) => JSON.stringify({ episode_id, seq, sim_time_s: seq, stage: "carry", event: "started", reason: "" });
  const all = [event("e", 1), event("e", 3), event("f", 4), event("e", 4), "half of", event("e", 8), event("e", 6), event("e", 9), event("f", 5)]; // 6 comes late
  const wanted = (rows) => ["에피소드 e", rows(1), "건너뛴 순번 2", rows(3), "", "에피소드 f", "건너뛴 순번 1–3", rows(4), "",
    "에피소드 e", rows(4), rows(0), "건너뛴 순번 5–7", rows(8), rows(6), rows(9), "", "에피소드 f", rows(5)];
  expect(bare(linesOf(parse(all)))).toEqual(wanted((seq) => (seq ? expect.stringMatching(`^ +${seq}\\.000초 운반 +시작$`) : "읽을 수 없는 줄 · half of")));
  expect(bare(linesOf(parse(all), true))).toEqual(wanted((seq) => (seq ? expect.stringContaining(`"seq":${seq}`) : "half of")));
});

test("an ID is cut only when that still tells which episode it is", () => {
  const [one, two] = ["12345678-0000-4000-8000-000000000001", "9abcdef0-0000-4000-8000-000000000002"], twin = `${one.slice(0, -1)}3`;
  const shorts = (...ids) => episodesOf(parse(ids.map((episode_id) => JSON.stringify({ episode_id, seq: 1, sim_time_s: 1, stage: "carry", event: "started", reason: "" })))).map(({ short }) => short);
  expect(shorts(one, two)).toEqual(["12345678", "9abcdef0"]);
  expect(shorts(one, two, twin)).toEqual([one, "9abcdef0", twin]);
  const others = ["12345678a", "12345678b", "ep-1", "ep-10", "tower at noon"]; // these are no UUIDs
  expect(shorts(...others, one)).toEqual([...others, one]);
});

test("a strange line is shown as it is and cannot move the terminal", () => {
  const line = (more) => JSON.stringify({ episode_id: "e", seq: 1, sim_time_s: 1, stage: "carry", event: "stopped", reason: "x", ...more });
  const good = line({ reason: "\x1b[2J\x1b]0;title\x07\x9b31m" }), none = { toString: null }; // it cannot become a text
  const strange = ["not \x1b[2J \x9b31m JSON", "5", "null", "[]", '{"episode_id":"f"}', line({ episode_id: "\ud800" }), line({ episode_id: "e\udc00" }), line({ sim_time_s: "1" }), line().replace('_s":1,', '_s":1e999,'),
    ...["episode_id", "seq", "sim_time_s", "stage", "event", "reason"].map((field) => line({ [field]: undefined })), // every event has these
    ...["episode_id", "stage", "event"].flatMap((field) => [line({ [field]: 7 }), line({ [field]: " " })]),
    line({ seq: 0 }), line({ seq: 1.5 }), line({ sim_time_s: -1 }),
    ...["reason", "outcome", "safety", "next_stage", "fault_stage", "seq", "bin_id", "attempt", "requests", "empty", "fallen"].map((field) => line({ [field]: none })),
    line({ bin_id: "8" }), line({ empty: "7" }), line({ empty: [7, none] }), line({ empty: [null] }), line({ fallen: "box" }), line({ fallen: ["box", none] })];
  const lines = linesOf(parse([strange[0], good, ...strange]));
  expect(bare(lines).join("")).not.toMatch(/[\0-\x1f\x7f-\x9f]/);
  const written = (text) => text.replaceAll("\x1b", "\\x1b").replaceAll("\x9b", "\\x9b");
  expect(bare(lines)).toEqual([
    `읽을 수 없는 줄 · ${written(strange[0])}`, "", "에피소드 e", expect.stringMatching(/멈춤 +\\x1b\[2J\\x1b\]0;title\\x07\\x9b31m$/),
    ...strange.map((one) => `읽을 수 없는 줄 · ${written(one)}`),
  ]);
  expect(bare(linesOf(parse([strange[0]]), true))).toEqual([written(strange[0])]);
  const empty = { bin_id: null, empty: null, fallen: null, attempt: null, outcome: null, fault_stage: null }; // nothing is known of these
  expect(bare(linesOf(parse([line({ reason: "x", ...empty })])))).toEqual(["에피소드 e", expect.stringMatching(/운반 +멈춤 +x$/)]);
});

test("nobody can type anything, and the keyboard gets out again", async ({ log }) => {
  const sent = [];
  log.on("request", (request) => sent.push(request.url()));
  const before = await rows(log);
  await log.getByLabel("원문 보기").focus();
  const troubled = await log.locator(".troubled button").all();
  expect(troubled.length).toBeGreaterThan(0);
  for (const place of [...troubled, terminal(log)]) {
    await log.keyboard.press("Tab");
    await expect(place).toBeFocused();
  }
  await expect(terminal(log)).toHaveAttribute("readonly");
  await log.keyboard.press("End");
  await expect.poll(async () => (await words(log)).at(-1)).toContain("판정 실패");
  await expect(log.locator(".xterm-cursor")).toHaveCount(0); // nobody types here
  await log.keyboard.press("Home");
  await expect.poll(() => rows(log)).toEqual(before);
  await log.keyboard.type("rm -rf\n");
  await log.keyboard.press("Control+d");
  await log.waitForTimeout(200);
  expect(await rows(log)).toEqual(before);
  await expect(log.locator(".screen")).toHaveCSS("outline-style", "solid");
  for (const next of [handle(log), log.getByLabel("찾기")]) { // its lower edge can be moved
    await log.keyboard.press("Tab");
    await expect(next).toBeFocused();
  }
  for (let i = 0; i < 3; i++) await log.keyboard.press("Shift+Tab");
  await expect(troubled.at(-1)).toBeFocused();
  expect(sent).toEqual([]);
});

test("a marked text can be copied", async ({ log, context }) => {
  await context.grantPermissions(["clipboard-read", "clipboard-write"]);
  const wanted = (await rows(log)).slice(1, 4);
  expect(wanted.map((row) => row.includes("번"))).toEqual([true, false, false]); // rows with and without details
  const row = (i) => log.locator(".xterm-rows > div").nth(i).boundingBox();
  const { x, y, width } = await row(1), last = await row(3);
  await log.mouse.move(x + 1, y + 6);
  await log.mouse.down();
  await log.mouse.move(x + width - 1, last.y + 8, { steps: 5 });
  await log.mouse.up();
  await log.keyboard.press("ControlOrMeta+c");
  expect(await log.evaluate(() => navigator.clipboard.readText())).toBe(wanted.join("\n"));
});

test("a record opens at its beginning, also when the terminal learns its size late", async ({ page }) => {
  await page.addInitScript(() => {
    window.ResizeObserver = class extends ResizeObserver {
      constructor(callback) { super((...sizes) => setTimeout(callback, 200, ...sizes)); }
    };
  });
  await page.setViewportSize({ width: 1280, height: 1000 });
  await open(page, "day12");
  await drawn(page);
  expect((await rows(page)).map(tidy)).toEqual(rowsOf("day12").slice(0, (await rows(page)).length));
});

test("the first line stays when the window changes", async ({ log }) => {
  const top = async () => (await rows(log))[0];
  const change = async (width, height) => {
    const before = (await rows(log)).length;
    await log.setViewportSize({ width, height });
    await expect.poll(async () => (await rows(log)).length).not.toBe(before);
    await drawn(log);
    return tidy(await top());
  };
  for (const id of ["day11", "day12"]) { // all of it fits, or only a part
    await log.setViewportSize({ width: 1280, height: 860 });
    await open(log, id);
    for (const [width, height] of [[1280, 640], [1280, 1000], [1100, 700]]) expect(await change(width, height), `${id} ${height}`).toBe(rowsOf(id)[0]);
  }
  await terminal(log).focus();
  for (let i = 0; i < 30; i++) await log.keyboard.press("ArrowDown");
  const read = rowsOf("day12")[30];
  await expect.poll(async () => tidy(await top())).toBe(read);
  for (const [width, height] of [[1280, 900], [1280, 660]]) expect(await change(width, height), `${height}`).toBe(read);

  // A long line needs more rows in a narrow window, also above the first one in sight.
  await log.getByLabel("원문 보기").check();
  await expect.poll(top).toBe(rowsOf("day12")[0]);
  await terminal(log).focus();
  for (const keys of [["PageDown", "PageDown", "PageDown"], ["End", ...Array(6).fill("ArrowUp")]]) {
    for (const key of keys) await log.keyboard.press(key);
    await drawn(log);
    while (!(await top()).startsWith("{")) {
      await log.keyboard.press("ArrowUp");
      await drawn(log);
    }
    const line = (await top()).slice(0, 60);
    for (const [width, height] of [[760, 700], [1280, 860]]) expect((await change(width, height)).slice(0, 60), `${width}`).toBe(line);
    await change(760, 700);
    await log.keyboard.press("ArrowDown"); // the second row of the same line
    await expect.poll(top).not.toContain(line);
    expect((await change(1280, 860)).slice(0, 60)).toBe(line);
  }

  // At the end of a log a higher terminal shows more above that line. A lower one begins with it again.
  await log.getByLabel("원문 보기").uncheck();
  await toEnd(log, 441);
  const last = tidy(await top());
  expect(await change(1280, 1000)).not.toBe(last);
  expect((await numbered(log)).at(-1)[0]).toBe(441);
  expect(await change(1280, 860)).toBe(last);
  expect(await change(1280, 700)).toBe(last);
  // Where somebody was in one record says nothing about the next one.
  await log.setViewportSize({ width: 1280, height: 600 });
  await open(log, "day11");
  await terminal(log).press("End");
  await expect.poll(top).not.toBe(rowsOf("day11")[0]);
  await change(1280, 1000); // all of it is there now
  await record(log).selectOption("day12");
  await expect.poll(top).toBe(rowsOf("day12")[0]);
  expect(await change(1280, 700)).toBe(rowsOf("day12")[0]);
});

test("all rows have room when somebody zooms", async ({ log }) => {
  await open(log, "day12");
  await handle(log).press("ArrowUp"); // a height that is as many pixels of the page as before, while the rows get higher or lower
  const session = await log.context().newCDPSession(log), look = () => log.evaluate(() => {
    const { bottom, height } = [...document.querySelectorAll(".xterm-rows > div")].at(-1).getBoundingClientRect();
    return { row: height, room: (document.querySelector(".screen").getBoundingClientRect().bottom - 10 - bottom) / height };
  });
  for (const deviceScaleFactor of [0.8, 1, 0.67, 1.1, 1]) { // the window gets as many more pixels of the page as they get smaller
    const { row } = await look();
    await session.send("Emulation.setDeviceMetricsOverride", { width: Math.round(1280 / deviceScaleFactor), height: Math.round(860 / deviceScaleFactor), deviceScaleFactor, mobile: false });
    await expect.poll(async () => (await look()).row).not.toBe(row);
    await expect.poll(async () => { const { room } = await look(); return room > -0.05 && room < 1; }, `${deviceScaleFactor}`).toBe(true); // for less than one more
  }
});

// Opens the page with another log in the place of the first record.
async function openWith(page, text) {
  await page.goto("about:blank");
  await page.route(/bin8_events-[^/]*\.js$/, (route) => route.fulfill({ contentType: "text/javascript", body: `export default ${JSON.stringify(text)};` }));
  await page.goto("/log.html#bin8");
}
const small = (seq, sim_time_s, more) => JSON.stringify({ episode_id: "a", seq, sim_time_s, stage: "carry", event: "started", reason: "", ...more });
// A log with this many lines, and every one tells its own number. Each fourth of them needs more than one row.
const long = (count) => Array.from({ length: count - 1 }, (_, i) => small(i + 1, 1, { reason: `line ${i + 2} ${"x".repeat((i + 2) % 4 ? 5 : 170)}` })).join("\n");

// The first row is full of single-column letters. Leave half a letter to spare and 14 pixels for the scroll bar.
async function columns(page, count) {
  await page.locator(".screen").evaluate((box, count) => {
    const row = box.querySelector(".xterm-rows > div"), style = getComputedStyle(box.querySelector(".xterm"));
    const letter = row.clientWidth / row.textContent.length;
    box.style.width = `${Math.round((count + 0.5) * letter) + parseInt(style.paddingLeft) + parseInt(style.paddingRight) + 14}px`;
  }, count);
  await expect.poll(() => page.locator(".xterm-rows > div").first().evaluate((row) => row.textContent.length)).toBe(count);
}

test("the same part of a long line returns to the top after widening and narrowing", async ({ page }) => {
  const line = Array.from({ length: 600 }, (_, i) => String(i).padStart(4, "0")).join("");
  await openWith(page, line);
  await page.getByLabel("원문 보기").check();
  const top = async () => (await rows(page))[0];
  await expect.poll(top).toMatch(/^00000001/);
  await columns(page, 40);
  await terminal(page).press("ArrowDown");
  await terminal(page).press("ArrowDown");
  await expect.poll(top).toBe(line.slice(80, 120));
  await columns(page, 60); // the letter at 80 is now inside the row that begins at 60
  await expect.poll(top).toBe(line.slice(60, 120));
  await columns(page, 40);
  await expect.poll(top).toBe(line.slice(80, 120));
  await columns(page, 60);
  await expect.poll(top).toBe(line.slice(60, 120));
  await terminal(page).press("ArrowDown"); // after scrolling back, the reader is at 60, not 80
  await expect.poll(top).toBe(line.slice(120, 180));
  await terminal(page).press("ArrowUp");
  await expect.poll(top).toBe(line.slice(60, 120));
  await columns(page, 40);
  await expect.poll(top).toBe(line.slice(40, 80));
});

test("spaces at a wrap count towards the selection and the search", async ({ page, context }) => {
  await context.grantPermissions(["clipboard-read", "clipboard-write"]);
  await openWith(page, "needle".padEnd(38, "x") + "  needle" + "y".repeat(200));
  await page.getByLabel("원문 보기").check();
  await expect.poll(async () => (await rows(page))[0]).toMatch(/^needlex/);
  await columns(page, 40); // the second match starts after two spaces at the end of the first row
  await page.getByLabel("찾기").fill("needle");
  await press(page, "다음");
  const found = page.getByRole("search").getByRole("status");
  await expect(found).toHaveText("2곳 가운데 2번째");
  for (const count of [60, 40]) {
    await columns(page, count);
    await page.waitForTimeout(300); // the search looks again after 0.2 seconds
    await expect(found).toHaveText("2곳 가운데 2번째");
    await page.evaluate(() => navigator.clipboard.writeText("nothing"));
    await terminal(page).press("ControlOrMeta+c");
    expect(await page.evaluate(() => navigator.clipboard.readText())).toBe("needle");
  }
});

test("in every picture the numbers belong to their lines, and the first line stays while the size changes", async ({ page }) => {
  await page.setViewportSize({ width: 1280, height: 860 });
  await openWith(page, long(3000));
  await expect.poll(async () => (await numbered(page))[0]).toEqual([1, ["에피소드 a"]]);
  // What the terminal shows in each picture while something is done. The observer that was made last is called behind all
  // that happens before a picture, if its element has another size than in the one before.
  const during = async (act) => {
    await page.evaluate(() => {
      const rows = document.querySelector(".xterm-rows").children, probe = document.body.appendChild(document.createElement("i"));
      const pictures = window.pictures = [];
      probe.style.cssText = "position: fixed; height: 1px";
      new ResizeObserver(() => pictures.push([...rows].map((row) => [row.dataset.line, row.textContent.replaceAll("\u00a0", " ").trim()]))).observe(probe);
      (function next() {
        if (window.pictures !== pictures) return probe.remove();
        probe.style.width = `${1 + pictures.length % 2}px`;
        requestAnimationFrame(next);
      })();
    });
    await act();
    await page.waitForTimeout(100);
    const pictures = await page.evaluate(() => { const all = window.pictures; delete window.pictures; return all; });
    for (const rows of pictures) for (const [number, text] of rows) expect(number, text).toBe(text.match(/line (\d+)/)?.[1] ?? (text.startsWith("에피소드") ? "1" : ""));
    return [...new Set(pictures.map(([[, text]]) => text.match(/line \d+/)?.[0] ?? text))]; // the first line of each
  };
  const press = async (...keys) => { for (const key of keys) await terminal(page).press(key); };
  await during(() => press("PageDown", "PageDown", "ArrowDown", "End", "PageUp", "Home", "PageDown"));
  await page.locator(".screen").hover();
  expect((await during(async () => { for (let i = 0; i < 20; i++) await page.mouse.wheel(0, 500); })).length).toBeGreaterThan(5);
  const [first] = await during(() => drawn(page));
  expect(first).toMatch(/^line \d+$/);
  expect(await during(() => pull(page, handle(page), [0, 130], [0, -200], [0, 40]))).toEqual([first]);
  expect(await during(async () => { for (const width of [1000, 720, 1280]) { await page.setViewportSize({ width, height: 860 }); await drawn(page); await drawn(page); } })).toEqual([first]);
  await press("End");
  await expect.poll(async () => (await numbered(page)).at(-1)[0]).toBe(3000);
});

test("at the end of a long log the wheel is no more work than at its beginning", async ({ page }) => {
  await page.setViewportSize({ width: 1280, height: 860 });
  await openWith(page, long(10_000));
  await expect.poll(async () => (await numbered(page))[0]).toEqual([1, ["에피소드 a"]]);
  const session = await page.context().newCDPSession(page);
  await session.send("Profiler.enable");
  await session.send("Profiler.startPreciseCoverage", { callCount: true, detailed: false });
  // How many functions are called while the wheel turns. The time would depend on the computer.
  const calls = async (down) => {
    await drawn(page);
    await session.send("Profiler.takePreciseCoverage"); // it counts from here
    for (let i = 0; i < 20; i++) { await page.mouse.wheel(0, down); await drawn(page); }
    const { result } = await session.send("Profiler.takePreciseCoverage");
    return result.flatMap(({ functions }) => functions).reduce((sum, { ranges: [{ count }] }) => sum + count, 0);
  };
  await page.locator(".screen").hover();
  const first = await calls(90);
  await toEnd(page, 10_000);
  expect(await calls(-90)).toBeLessThan(1.3 * first);
});

test("every line has one number, and that is the same on a phone and in the view of the file", async ({ browser }) => {
  const wide = await browser.newPage(tablet), narrow = await browser.newPage(phone), plain = (rows) => tidy(rows.join(" ")).replaceAll(" · ", " ");
  for (const id of ["ros2", "bin8"]) { // the second one begins with 1 again
    const count = rowsOf(id).length, all = Array.from({ length: count }, (_, i) => i + 1);
    for (const page of [wide, narrow]) {
      if (page.url() === "about:blank") await open(page, id); else await record(page).selectOption(id);
      await expect.poll(async () => (await numbered(page)).map(([number]) => number), id).toEqual(all);
      expect((await numbered(page)).map(([, rows]) => plain(rows))).toEqual(rowsOf(id).map((row) => row.replaceAll(" · ", " ")));
      await page.getByLabel("원문 보기").check();
      await expect.poll(async () => (await numbered(page)).map(([, rows]) => rows.join("")), id).toEqual(rowsOf(id, true));
      expect((await numbered(page)).map(([number]) => number)).toEqual(all);
      // A row that goes on with a line has no empty box in the place of a number. A phone would be busy with thousands of them.
      expect(await page.locator(".xterm-rows > div").evaluateAll((all) => [...new Set(all.filter((row) => !row.dataset.line).map((row) => getComputedStyle(row, "::before").content))])).toEqual(["none"]);
      await page.getByLabel("원문 보기").uncheck();
    }
  }
  for (const page of [wide, narrow]) await page.close();
  // The smallest phone has room for 33 letters, so no word is broken. Details that need more get rows of their own.
  const tiny = await browser.newPage({ ...phone, viewport: { width: 320, height: 568 } });
  await open(tiny, "ros2");
  const written = bare(linesOf(parse(linesIn("ros2")), false, true)).join("\r\n").split("\r\n").map((row) => row.trimEnd());
  await expect.poll(() => rows(tiny)).toEqual(written);
  const judged = (seq, length) => small(seq, 1, { event: "judged", outcome: "success", reason: "x".repeat(length), safety: "clear" });
  await openWith(tiny, [judged(1, 7), judged(2, 8), judged(3, 10)].join("\n"));
  await expect.poll(async () => (await numbered(tiny)).slice(1).map(([, rows]) => rows.length)).toEqual([2, 4, 4]);
  await tiny.close();
});

test("a mouse marks no number, and none is copied", async ({ log, context }) => {
  await context.grantPermissions(["clipboard-read", "clipboard-write"]);
  await open(log, "day12");
  const shown = await rows(log), clipboard = () => log.evaluate(() => navigator.clipboard.readText()), copy = async () => {
    await log.evaluate(() => navigator.clipboard.writeText("nothing"));
    await log.keyboard.press("ControlOrMeta+c");
    return clipboard();
  };
  const boxes = await log.locator(".xterm-rows > div").evaluateAll((all) => all.map((one) => { const { left, top, height } = one.getBoundingClientRect(); return [left - 16, top + height / 2]; })); // on the numbers
  const drag = async (from, to, right = 0) => {
    await log.mouse.move(...boxes[from]);
    await log.mouse.down();
    await log.mouse.move(boxes[to][0] + right, boxes[to][1], { steps: 5 });
    await log.mouse.up();
  };
  await drag(3, 6); // along the numbers
  expect(await copy()).toBe([...shown.slice(3, 6), ""].join("\n"));
  await drag(3, 6, 1100); // from a number into the text
  expect(await copy()).toBe(shown.slice(3, 7).join("\n"));
  await drag(6, 3); // and up
  expect(await copy()).toBe([...shown.slice(3, 6), ""].join("\n"));
  await log.mouse.dblclick(...boxes[8]);
  expect(shown[8].startsWith(await copy())).toBe(true); // what stands there first, and that is no number
  expect(await clipboard()).not.toMatch(/\d/);
  await log.mouse.click(...boxes[8], { clickCount: 3 });
  expect(await copy()).toBe(shown[8]);
  // All of the page, as the browser marks it. The lines in it are those for a screen reader, which come a moment later.
  await expect(log.locator(".xterm-accessibility-tree")).toContainText(shown[0]);
  await log.locator("h1").click();
  await log.keyboard.press("ControlOrMeta+a");
  const all = (await copy()).split(/\r?\n/).map((line) => line.replaceAll("\u00a0", " ").trimEnd()), at = all.indexOf(shown[0]);
  expect(at).toBeGreaterThan(0);
  expect(all.slice(at).filter(Boolean).slice(0, 20)).toEqual(shown.filter(Boolean).slice(0, 20));
});

test("the wheel moves the lines over their numbers as well", async ({ log }) => {
  await open(log, "day12");
  const { x } = await log.locator(".screen").boundingBox(), first = async () => (await numbered(log))[0][0];
  expect(await first()).toBe(1);
  for (const [right, before] of [[30, 1], [3, 2]]) { // on a number, and at the very edge
    await log.mouse.move(x + right, 500);
    await log.mouse.wheel(0, 300);
    await expect.poll(first).toBeGreaterThan(before);
  }
  await expect.poll(async () => { await log.mouse.wheel(0, -300); return first(); }).toBe(1);
  expect(await log.evaluate(() => scrollY)).toBe(0);
});

test("neither a search nor a screen reader finds a number", async ({ browser }) => {
  for (const device of [{ viewport: { width: 1280, height: 860 } }, phone]) {
    const page = await browser.newPage(device), text = Array.from({ length: 300 }, (_, i) => small(i + 1, 1, { reason: "x" })).join("\n");
    await openWith(page, text);
    await expect.poll(async () => (await numbered(page)).length).toBeGreaterThan(20);
    await toEnd(page, 301);
    // The one of the browser, and that of the page.
    expect(await page.evaluate(() => ["운반", "298"].map((word) => { getSelection().removeAllRanges(); return window.find(word, false, false, true); }))).toEqual([true, false]);
    await page.getByLabel("찾기").fill("298");
    await expect(page.getByRole("search").getByRole("status")).toHaveText("없음");
    const session = await page.context().newCDPSession(page), told = async (part) => {
      const { nodes } = await session.send("Accessibility.getFullAXTree");
      return nodes.filter(({ ignored, name }) => !ignored && name?.value?.includes(part)).map(({ name }) => name.value);
    };
    await expect.poll(async () => (await told("운반")).length).toBeGreaterThan(20); // the lines themselves are read
    for (const number of ["297", "299", "301"]) expect(await told(number)).toEqual([]);
    if (device === phone) { await page.close(); continue; }
    // What a screen reader marks lies on the text, and not on the numbers.
    const [read, seen] = await page.evaluate(() => [".xterm-accessibility-tree", ".xterm-rows"].map((one) => { const { left, top } = document.querySelector(one).firstElementChild.getBoundingClientRect(); return [Math.round(left), Math.round(top)]; }));
    expect(read).toEqual(seen);
    await page.close();
  }
});

test("the numbers look like the text and leave it all of the other room", async ({ page }) => {
  const look = () => page.evaluate(() => {
    const [pane, text] = [".screen", ".xterm-screen"].map((one) => document.querySelector(one).getBoundingClientRect()), rows = [...document.querySelectorAll(".xterm-rows > div")];
    const at = rows.findLastIndex((row) => row.dataset.line), own = getComputedStyle(rows[at]), number = getComputedStyle(rows[at], "::before");
    const full = rows.find((row, i) => rows[i + 1]?.textContent && !rows[i + 1].dataset.line), letter = parseFloat(number.width) / rows[at].dataset.line.length;
    return {
      like: ["fontFamily", "fontSize", "lineHeight", "fontWeight"].every((one) => own[one] === number[one]) && number.lineHeight === own.height,
      size: number.fontSize, level: parseFloat(number.top) - (rows[at].offsetTop), letter,
      left: text.left - pane.left, gap: parseFloat(number.right) - text.width, begins: text.left + parseFloat(number.left) - pane.left, // before the number is still some room
      free: pane.right - text.left - full.textContent.length * letter, wide: document.documentElement.scrollWidth - innerWidth,
    };
  });
  const places = {};
  for (const [width, size, count] of [[1280, "13px", 999], [1280, "13px", 1000], [700, "13px", 999], [400, "12px", 999], [400, "12px", 1000]]) {
    await page.setViewportSize({ width, height: 860 });
    await openWith(page, long(count));
    await page.getByLabel("원문 보기").check(); // lines that need more than one row in every window
    await toEnd(page, count);
    const { like, size: own, level, letter, left, gap, begins, free, wide } = await look(), what = `${width} ${count}`;
    expect([like, own, Math.abs(level) < 1, wide], what).toEqual([true, size, true, 0]);
    expect(gap, what).toBeGreaterThanOrEqual(7);
    expect(begins, what).toBeCloseTo(gap, 0); // no more room than the digits need, with as much before them as behind
    // No letter is cut, or lies below the bar for scrolling, which has 14 pixels. One more would not fit.
    expect(free, what).toBeGreaterThanOrEqual(14);
    expect(free, what).toBeLessThan(14 + 5 + letter);
    places[what] = left / letter;
  }
  // The place for three digits is always there, and a fourth one comes with the thousandth line.
  for (const width of [1280, 400]) expect(places[`${width} 1000`] - places[`${width} 999`]).toBeCloseTo(1, 1);
});

test("what was found or marked stays marked when the terminal gets another size", async ({ log, context }) => {
  await context.grantPermissions(["clipboard-read", "clipboard-write"]);
  const found = log.getByRole("search").getByRole("status"), copied = async () => {
    await log.evaluate(() => navigator.clipboard.writeText("nothing"));
    await terminal(log).press("ControlOrMeta+c");
    return log.evaluate(() => navigator.clipboard.readText());
  };
  const later = () => log.waitForTimeout(300); // the search looks again after 0.2 seconds
  await open(log, "bin8/120e231c");
  await press(log, "그 줄 보기");
  const line = "5.350초 운반 멈춤 Lost grip at carry"; // the judge repeats these words in the next one
  const same = async () => { await later(); expect(await marked(log)).toEqual([line, true]); await expect(found).toHaveText("2곳 가운데 1번째"); };
  await same();
  await pull(log, handle(log), [0, 120, same], [0, -60, same]);
  // In a narrow window the words go on in the next row, where a wide letter does not fit at the end of the first one.
  await open(log, "day12");
  await log.getByLabel("찾기").fill("안전 위반 없음");
  await press(log, "다음");
  await expect(found).toHaveText(/^25곳 가운데 2번째$/);
  const parts = [];
  for (const width of [900, 525, 510, 490, 1280]) {
    await log.setViewportSize({ width, height: 860 });
    await later();
    expect(await copied(), `${width}`).toBe("안전 위반 없음");
    await expect(found).toHaveText(/^25곳 가운데 2번째$/);
    parts.push(await log.locator(".xterm-selection > div").evaluateAll((all) => all.filter((one) => one.offsetHeight).length));
  }
  expect(new Set(parts)).toEqual(new Set([1, 2])); // in one row or in two
  // The same with what a mouse has marked. There the rows have an empty column or none, as the width is.
  const letters = Array.from({ length: 200 }, (_, i) => String.fromCodePoint(0xac00 + 28 * i)).join(""); // each of them once
  await log.setViewportSize({ width: 700, height: 860 });
  await openWith(log, small(1, 1, { reason: letters }));
  await expect(log.locator(".xterm-rows")).toContainText(letters.at(-1));
  const [from, to] = await log.locator(".xterm-rows > div").evaluateAll((all) => [all[2], all[4]].map((one) => { const { left, top, height } = one.getBoundingClientRect(); return [left + 101, top + height / 2]; }));
  await log.mouse.move(...from);
  await log.mouse.down();
  await log.mouse.move(...to, { steps: 5 });
  await log.mouse.up();
  const mine = await copied();
  expect(letters).toContain(mine);
  expect(mine.length).toBeGreaterThan(40);
  for (const width of [707, 714, 721, 900, 1280, 700]) {
    await log.setViewportSize({ width, height: 860 });
    await later();
    expect(await copied(), `${width}`).toBe(mine);
  }
  // An empty column at the end of a row is no letter for somebody who marks the row to its end.
  for (const width of [700, 707]) {
    await log.setViewportSize({ width, height: 860 });
    await later();
    const [left, right, y] = await log.locator(".xterm-rows > div").nth(3).evaluate((row) => { const { left, right, top, height } = row.getBoundingClientRect(); return [left + 101, right + 20, top + height / 2]; });
    await log.mouse.move(left, y);
    await log.mouse.down();
    await log.mouse.move(right, y, { steps: 5 });
    await log.mouse.up();
    const row = await copied();
    expect(row.length, `${width}`).toBeGreaterThan(20);
    await handle(log).press("ArrowDown");
    await later();
    expect(await copied(), `${width}`).toBe(row);
    await handle(log).press("Enter");
  }
});

test("a text that somebody marks beyond the last line stays marked in a lower terminal", async ({ log, context }) => {
  await context.grantPermissions(["clipboard-read", "clipboard-write"]);
  const copied = async () => {
    await log.evaluate(() => navigator.clipboard.writeText("nothing"));
    await terminal(log).press("ControlOrMeta+c");
    return (await log.evaluate(() => navigator.clipboard.readText())).trimEnd(); // without the empty rows below the text
  };
  for (const lower of [() => handle(log).press("Home"), () => log.setViewportSize({ width: 1280, height: 660 })]) {
    await log.setViewportSize({ width: 1280, height: 900 });
    await open(log, "day12/0a5f8449");
    const shown = await rows(log), text = shown.slice(0, shown.findLastIndex(Boolean) + 1);
    expect(shown.length).toBeGreaterThan(text.length + 2);
    const [from, to] = await log.locator(".xterm-rows > div").evaluateAll((all) => [all[0], all.at(-1)].map((one) => { const { left, top, height } = one.getBoundingClientRect(); return [left + 1, top + height / 2]; }));
    await log.mouse.move(...from);
    await log.mouse.down();
    await log.mouse.move(to[0] + 300, to[1], { steps: 5 });
    await log.mouse.up();
    expect(await copied()).toBe(text.join("\n"));
    await lower();
    await expect.poll(async () => (await rows(log)).length).toBeLessThan(text.length);
    await drawn(log);
    expect((await rows(log))[0]).toBe(shown[0]);
    expect(await copied()).toBe(text.join("\n"));
    await handle(log).press("Enter");
  }
});

test("the search keeps its place when something else is marked, or nothing any more", async ({ log, context }) => {
  await context.grantPermissions(["clipboard-read", "clipboard-write"]);
  const found = log.getByRole("search").getByRole("status"), mark = log.locator(".xterm-selection > div"), later = () => log.waitForTimeout(400); // the search looks again after 0.2 seconds
  await open(log, "day12");
  await log.getByLabel("찾기").fill("안전 위반 없음");
  for (let i = 2; i <= 5; i++) {
    await press(log, "다음");
    await expect(found).toHaveText(`25곳 가운데 ${i}번째`);
  }
  // A click takes the mark away.
  const row = async (i) => { const { x, y, height } = await log.locator(".xterm-rows > div").nth(i).boundingBox(); return [x + 1, y + height / 2]; };
  await log.mouse.click(...await row(3));
  await expect(mark).toHaveCount(0);
  await pull(log, handle(log), [0, 60]);
  await log.setViewportSize({ width: 500, height: 860 }); // with more rows above it
  await later();
  await expect(found).toHaveText("25곳 가운데 5번째");
  await expect(mark).toHaveCount(0);
  await log.setViewportSize({ width: 1280, height: 860 });
  await press(log, "다음");
  await expect(found).toHaveText("25곳 가운데 6번째");
  // Two lines are marked to copy them, and the terminal is made higher before that.
  await terminal(log).press("Home");
  await drawn(log);
  const wanted = (await rows(log)).slice(3, 5).join("\n"), last = await row(4);
  await log.mouse.move(...await row(3));
  await log.mouse.down();
  await log.mouse.move(last[0] + 900, last[1], { steps: 5 });
  await log.mouse.up();
  await handle(log).press("ArrowDown");
  await later();
  await terminal(log).press("ControlOrMeta+c");
  expect(await log.evaluate(() => navigator.clipboard.readText())).toBe(wanted);
  await expect(found).toHaveText("25곳 가운데 6번째");
});

test("no line is cut in a narrow window, also not the last one", async ({ log, browser }) => {
  const own = linesIn("day12").filter((line) => line.includes("0a5f8449")), whole = (texts) => texts.join("").replace(/\s/g, "");
  const words = { false: whole(["에피소드 0a5f8449", ...own.map((line) => sentence(JSON.parse(line)))]), true: whole(["에피소드 0a5f8449", ...own]) };
  const wide = await browser.newPage(tablet); // all rows are there, also those of the long lines of the file
  for (const page of [log, wide]) {
    for (const width of [1000, 640, 570, 900]) {
      await page.setViewportSize({ width, height: 960 });
      if (width === 640) await open(page, "day12/0a5f8449"); // opened in a narrow window, and made narrower or wider
      else if (width === 1000) await open(page, "day12/0a5f8449");
      await expect.poll(async () => whole(await rows(page)), `${width}`).toBe(words.false);
    }
  }
  for (const width of [900, 640, 1000]) {
    await wide.setViewportSize({ width, height: 960 });
    await wide.getByLabel("원문 보기").check();
    await expect.poll(async () => whole(await rows(wide)), `${width}`).toBe(words.true);
  }
  await wide.close();
});

test("two quick choices leave nothing of the first one", async ({ log }) => {
  await open(log, "day12");
  const before = await rows(log);
  await log.evaluate(() => { for (let i = 0; i < 2; i++) document.querySelector("[type=checkbox]").click(); });
  await drawn(log);
  await terminal(log).focus();
  await log.keyboard.press("End");
  await expect.poll(async () => (await words(log)).at(-1)).toBe(sentence(JSON.parse(linesIn("day12").at(-1))));
  await log.keyboard.press("Home");
  await expect.poll(() => rows(log)).toEqual(before);
});

test("the keyboard and the wheel go through a long log", async ({ log }) => {
  await open(log, "day12");
  const top = async () => (await rows(log))[0];
  const first = await rows(log);
  expect(first[0]).toBe("에피소드 316a9ec0"); // it opens at its beginning
  await terminal(log).focus();
  await log.keyboard.press("ArrowDown");
  await expect.poll(top).toBe(first[1]);
  const second = await rows(log);
  await log.keyboard.press("PageDown");
  await expect.poll(top).toBe(second.at(-1)); // nothing is skipped
  await log.keyboard.press("PageUp");
  await log.keyboard.press("ArrowUp");
  await expect.poll(top).toBe(first[0]);
  await log.keyboard.press("End");
  const last = sentence(JSON.parse(linesIn("day12").at(-1)));
  await expect.poll(async () => (await words(log)).at(-1)).toBe(last);
  await log.keyboard.press("Home");
  await expect.poll(top).toBe(first[0]);
  await log.locator(".screen").hover();
  await log.mouse.wheel(0, 400);
  await expect.poll(top).not.toBe(first[0]);
  expect(await log.evaluate(() => scrollY)).toBe(0);
  await log.setViewportSize({ width: 1280, height: 500 }); // the page is higher
  // At its end the page scrolls on, so nobody is caught in the terminal.
  await expect.poll(async () => {
    await log.mouse.wheel(0, 20_000);
    return log.evaluate(() => scrollY);
  }).toBeGreaterThan(20);
});

// The row with the marked text, and whether it is in the window.
const marked = (page) => page.evaluate(() => {
  const top = document.querySelector(".xterm-selection > div")?.getBoundingClientRect().top;
  const row = [...document.querySelectorAll(".xterm-rows > div")].find((one) => Math.abs(one.getBoundingClientRect().top - top) < 2);
  return row && [row.textContent.replace(/[\s\u00a0]+/g, " ").trim(), top > 0 && top < innerHeight - 20];
});

test("a word can be found in both directions", async ({ log }) => {
  await open(log, "day12");
  const found = log.getByRole("search").getByRole("status");
  const failures = linesIn("day12").map((line) => JSON.parse(line)).filter(({ outcome }) => outcome === "failure").map(sentence);
  const at = async (i) => {
    await expect(found).toHaveText(`${failures.length}곳 가운데 ${i + 1}번째`);
    await expect.poll(() => marked(log)).toEqual([failures[i], true]);
  };
  await log.getByLabel("찾기").fill("실패");
  await at(0);
  await log.keyboard.press("Enter");
  await at(1);
  await press(log, "이전");
  await at(0);
  await press(log, "다음");
  await at(1);
  await press(log, "다음"); // from the last to the first
  await at(0);
  await record(log).selectOption("ros2"); // the same word in another record
  await expect(found).toHaveText(/^2곳 가운데/);
  await press(log, "다음");
  await expect(log.locator(".xterm-find-result-decoration").first()).toBeAttached();
  await log.getByLabel("찾기").fill("");
  await expect(log.locator(".xterm-find-result-decoration")).toHaveCount(0);
  await record(log).selectOption("day12");
  // It stops counting. The word is there before the terminal has the other text.
  await log.getByLabel("찾기").evaluate((input) => {
    document.querySelector("[type=checkbox]").click();
    Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, "value").set.call(input, "e");
    input.dispatchEvent(new Event("input", { bubbles: true }));
  });
  await expect(found).toHaveText("1000곳 이상 가운데 1번째");
  await log.getByLabel("찾기").fill("코끼리");
  await expect(found).toHaveText("없음");
  await log.getByLabel("찾기").fill("");
  await expect(found).toHaveText("");
  await expect(log.getByRole("button", { name: "다음" })).toBeDisabled();
});

test("on a phone the page goes to what was found", async ({ browser }) => {
  const page = await browser.newPage(phone);
  await open(page, "day12");
  await page.getByLabel("찾기").fill("Off centre");
  await expect.poll(async () => (await marked(page)) ?? []).toEqual([expect.stringContaining("Off centre"), true]);
  // The buttons for the next one stay in sight, however long the log is.
  const next = page.getByRole("button", { name: "다음" }), before = await page.evaluate(() => scrollY);
  await expect(next).toBeInViewport({ ratio: 1 });
  await next.tap();
  await expect.poll(() => page.evaluate(() => scrollY)).not.toBe(before);
  await expect(next).toBeInViewport({ ratio: 1 });
  await page.close();
});

test("an empty terminal on a phone is not as high as the log before", async ({ browser }) => {
  const page = await browser.newPage(phone);
  await page.route("**/recheck-*.js", (route) => route.abort());
  await open(page, "day12");
  const height = async () => (await page.locator(".screen").boundingBox()).height;
  expect(await height()).toBeGreaterThan(2000);
  await record(page).selectOption("recheck");
  await expect(page.getByRole("alert")).toContainText("기록을 불러오지 못했습니다.");
  await expect.poll(height).toBeLessThan(300);
  await page.close();
});

test("in a replay every episode has a clock of its own", async ({ page }) => {
  const of = (episode_id, seq, sim_time_s) => JSON.stringify({ episode_id, seq, sim_time_s, stage: "carry", event: "started", reason: "" });
  const events = [of("a", 1, 0), of("a", 2, 8), of("b", 1, 4), of("a", 3, 9), of("b", 2, 4), of("c", 1, 3e6)];
  await page.route(/bin8_events-[^/]*\.js$/, (route) => route.fulfill({ contentType: "text/javascript", body: `export default ${JSON.stringify(events.join("\n"))};` }));
  await open(page, "bin8");
  const times = async () => (await words(page)).filter((row) => /초/.test(row)).map((row) => Number.parseFloat(row));
  await page.clock.install({ time: 0 });
  await page.clock.pauseAt(60_000);
  await page.evaluate(() => {
    const own = window.setTimeout;
    window.waits = [];
    window.setTimeout = (act, wait, ...more) => { window.waits.push(wait); return own(act, wait, ...more); };
  });
  await press(page, "실제 속도로 보기");
  let now = 0;
  // The second one begins four seconds after the last event of the first one, which then goes on for another second.
  for (const [time, wanted] of [[7.8, [0]], [8.2, [0, 8]], [11.8, [0, 8]], [12.2, [0, 8, 4]], [12.8, [0, 8, 4]], [13.2, [0, 8, 4, 9, 4]]]) {
    for (; now < time; now += 0.05) await page.clock.runFor(50);
    await expect.poll(times, `${time}`).toEqual(wanted);
  }
  // A log may tell of a month. The browser cannot wait so long at once, and must not try again and again.
  const longest = await page.evaluate(() => Math.max(...window.waits.filter(Boolean)));
  expect(longest).toBe(2 ** 31 - 1);
});

test("an event that comes late does not hold up a replay", async ({ page }) => {
  await openWith(page, [small(1, 0), small(3, 6), small(2, 4), small(4, 7)].join("\n"));
  await expect.poll(() => words(page)).toHaveLength(6);
  const times = async () => (await words(page)).filter((row) => /초/.test(row)).map((row) => Number.parseFloat(row));
  await page.clock.install({ time: 0 });
  await page.clock.pauseAt(60_000);
  await press(page, "실제 속도로 보기");
  let now = 0;
  for (const [time, wanted] of [[5.8, [0]], [6.2, [0, 6, 4]], [6.8, [0, 6, 4]], [7.2, [0, 6, 4, 7]]]) {
    for (; now < time; now += 0.05) await page.clock.runFor(50);
    await expect.poll(times, `${time}`).toEqual(wanted);
  }
});

test("only what can be read is counted as an event", async ({ page }) => {
  const cases = [
    ["", "기록이 비어 있습니다.", []],
    ["\n", "에피소드 0개, 사건 0건, 읽을 수 없는 줄 1개.", ["읽을 수 없는 줄 ·"]],
    [`${small(1, 0)}\n`, "에피소드 1개, 사건 1건. 기록이 끊김 1.", ["에피소드 a", "0.000초 운반 시작"]],
    [`${small(1, 0)}\n{"half\n`, "에피소드 1개, 사건 1건, 읽을 수 없는 줄 1개. 기록이 끊김 1.", ["에피소드 a", "0.000초 운반 시작", '읽을 수 없는 줄 · {"half']],
    // Somebody has saved the file with empty lines at its end.
    [`${small(1, 0)}\n${small(1, 0)}\n\n\n`, "에피소드 1개, 사건 1건, 읽을 수 없는 줄 2개, 겹친 줄 1개. 기록이 끊김 1.", ["에피소드 a", "0.000초 운반 시작", "0.000초 운반 시작", "읽을 수 없는 줄 ·", "읽을 수 없는 줄 ·"]],
  ];
  for (const [text, summary, wanted] of cases) {
    await page.goto("about:blank");
    await openWith(page, text);
    await expect(said(page)).toHaveText(summary);
    await expect.poll(() => words(page), summary).toEqual(wanted);
  }
  await episode(page).selectOption("a");
  await expect(said(page)).toHaveText("사건 1건, 읽을 수 없는 줄 2개, 겹친 줄 1개, 0초. 기록이 끊김");
  const place = page.getByRole("region", { name: "기록이 끊긴 곳" });
  await expect(place.locator("p")).toHaveText(["기록이 끊긴 곳 0.000초, 운반(carry) 단계입니다. 마친 단계는 기록에 없습니다.", "까닭은 기록에 없습니다. 할 일"]);
  await expect(place.getByRole("link", { name: "할 일" })).toHaveAttribute("href", /#실행이-안-될-때$/);
});

test("a replay takes as long as the robot did", async ({ log }) => {
  await open(log, "day11");
  const events = linesIn("day11").map((line) => JSON.parse(line));
  const until = (time) => ["에피소드 b0bc36b2", ...events.filter(({ sim_time_s }) => sim_time_s <= time).map(sentence)];
  // The clock stands still, except when the test moves it.
  await log.clock.install({ time: 0 });
  await log.clock.pauseAt(60_000);
  const run = async (seconds) => { for (let i = 0; i < seconds * 20; i++) await log.clock.runFor(50); };
  await press(log, "실제 속도로 보기");
  let now = 0;
  for (const time of [0.2, 1.7, 2.4, 3.7, 5.3]) {
    await run(time - now);
    now = time;
    await expect.poll(() => words(log), `${time}`).toEqual(until(time));
  }
  await press(log, "한꺼번에 보기");
  await run(0.2);
  await expect.poll(() => words(log)).toEqual(until(100));
  await press(log, "실제 속도로 보기");
  await run(0.2);
  await expect.poll(() => words(log)).toEqual(until(0.2)); // from the beginning again
  await run(9);
  await expect.poll(() => words(log)).toEqual(until(100));
  await expect(log.getByRole("button", { name: "실제 속도로 보기" })).toBeEnabled();
  await press(log, "실제 속도로 보기");
  await episode(log).selectOption({ index: 1 }); // another choice ends the replay
  await run(0.2);
  await expect.poll(() => words(log)).toEqual(until(100));
  await press(log, "실제 속도로 보기");
  await run(1.7);
  const spoken = log.getByRole("status").filter({ hasText: sentence(events.findLast(({ sim_time_s }) => sim_time_s <= 1.7)) }); // for a screen reader
  await expect(spoken).toHaveCount(1);
  expect(await spoken.textContent()).not.toContain("\x1b");
  expect(await spoken.boundingBox()).toMatchObject({ width: 1, height: 1 });
  await log.evaluate(() => { location.hash = "bin8/120e231c"; }); // and so does a link
  await run(0.2);
  await expect.poll(async () => (await words(log)).length).toBe(13);
  await expect(log.getByRole("button", { name: "실제 속도로 보기" })).toBeEnabled();
});

test("the button to a line that a replay has not come to yet ends the replay", async ({ log }) => {
  await open(log, "bin8/120e231c");
  await log.clock.install({ time: 0 });
  await log.clock.pauseAt(60_000);
  // As they are in the file, the lines go on in a second row, and nobody can count these before they are there.
  for (const [raw, line, first] of [[false, "5.350초 운반 멈춤 Lost grip at carry", 4], [true, expect.stringMatching(/"reason":"Lost grip at carry"/), 8]]) {
    await log.getByRole("checkbox", { name: "원문 보기" }).setChecked(raw);
    await log.clock.runFor(200);
    await expect.poll(async () => (await words(log))[1]).toMatch(raw ? /^\{/ : /^0\.000초/);
    const all = (await words(log)).length;
    await press(log, "실제 속도로 보기");
    for (let i = 0; i < 20; i++) await log.clock.runFor(50);
    await expect.poll(() => words(log)).toHaveLength(first); // the title and the three events of the first second
    await press(log, "그 줄 보기");
    await log.clock.runFor(20);
    await expect.poll(() => marked(log)).toEqual([line, true]);
    await log.clock.runFor(400);
    expect(await marked(log)).toEqual([line, true]);
    await expect.poll(() => words(log)).toHaveLength(all);
    await expect(log.getByRole("button", { name: "실제 속도로 보기" })).toBeEnabled();
  }
});

test("a replay sleeps until the next event", async ({ log }) => {
  await open(log, "day11");
  await press(log, "실제 속도로 보기");
  await log.waitForTimeout(200); // the first events come at once, and the next one after 1.5 seconds
  const waits = await log.evaluate(() => new Promise((done) => {
    const own = window.setTimeout;
    let count = 0;
    window.setTimeout = (...args) => { count++; return own(...args); };
    own(() => { window.setTimeout = own; done(count); }, 400);
  }));
  expect(waits).toBeLessThan(5);
});

test("a phone shows all lines and opens no keyboard", async ({ browser }) => {
  const page = await browser.newPage(phone);
  await open(page, "bin8/120e231c");
  const own = linesIn("bin8").map((line) => JSON.parse(line)).filter(({ episode_id }) => episode_id.startsWith("120e231c"));
  const joined = (texts) => texts.join(" ").replace(/ · /g, " ");
  await expect.poll(async () => joined(await words(page))).toBe(joined(["에피소드 120e231c", ...own.map(sentence)]));
  // The details have rows of their own, and no word is broken.
  expect((await rows(page)).filter((row) => /^ {2}\S/.test(row)).map((row) => row.trim())).toEqual(["8번 · 빈 곳 7, 8번", "Lost grip at carry", "실패", "Lost grip at carry", "안전 위반 없음"]);
  await page.locator(".screen").tap();
  expect(await page.evaluate(() => { const { readOnly, isContentEditable } = document.activeElement; return readOnly !== false && !isContentEditable; })).toBe(true);
  // A finger on the terminal moves the page.
  await record(page).selectOption("day12");
  await expect(said(page)).toContainText("382");
  await expect.poll(async () => (await rows(page)).length).toBeGreaterThan(400);
  const { x, y } = await page.locator(".screen").boundingBox();
  const touch = await page.context().newCDPSession(page);
  const send = (type, to) => touch.send("Input.dispatchTouchEvent", { type, touchPoints: to === undefined ? [] : [{ x: x + 100, y: to }] });
  await send("touchStart", y + 200);
  for (let step = 1; step <= 10; step++) await send("touchMove", y + 200 - 20 * step);
  await send("touchEnd");
  await expect.poll(() => page.evaluate(() => scrollY)).toBeGreaterThan(100);
  // When somebody turns the phone, the same episode stays in sight.
  await open(page, "day12"); // again, because the page may still move from the finger
  const seen = () => page.locator(".xterm-rows > div", { hasText: "에피소드" }).evaluateAll((all) => all.filter((one) => { const { top, bottom } = one.getBoundingClientRect(); return top > 0 && bottom < innerHeight; }).map((one) => one.textContent.trim()));
  await page.locator(".xterm-rows > div", { hasText: "에피소드" }).nth(12).evaluate((one) => scrollBy(0, one.getBoundingClientRect().top - 150));
  const [first] = await seen();
  await page.setViewportSize({ width: 844, height: 390 });
  await drawn(page);
  expect(await seen()).toContain(first);
  // As the lines are in the file, nearly each of them needs other rows then. The first one in the window stays all the same.
  await page.getByLabel("원문 보기").check();
  await expect.poll(async () => (await numbered(page)).length).toBe(441);
  await drawn(page);
  const upper = () => page.locator(".xterm-rows > div").evaluateAll((all) => all.find((row) => Math.abs(row.getBoundingClientRect().top) < 3)?.dataset.line);
  await page.locator('.xterm-rows > [data-line="150"]').evaluate((one) => scrollBy(0, one.getBoundingClientRect().top));
  expect(await upper()).toBe("150");
  for (const [width, height] of [[390, 664], [844, 390]]) {
    await page.setViewportSize({ width, height });
    await expect.poll(upper, `${width}`).toBe("150");
  }
  await page.close();
});

test("a phone goes on with the newest line of a replay, except when somebody reads an older one", async ({ browser }) => {
  const page = await browser.newPage(phone);
  await open(page, "day12");
  await page.clock.install({ time: 0 });
  await page.clock.pauseAt(60_000);
  const run = async (seconds) => { for (let i = 0; i < seconds * 10; i++) await page.clock.runFor(100); };
  // Whether the last row is in the window, and how far the page has gone.
  const end = () => page.evaluate(() => [document.querySelector(".xterm-rows").lastElementChild.getBoundingClientRect().bottom <= innerHeight + 4, scrollY > 300]);
  await press(page, "실제 속도로 보기");
  await run(30);
  await expect.poll(end).toEqual([true, true]);
  const before = (await rows(page)).length;
  await run(9);
  await expect.poll(async () => (await rows(page)).length).toBeGreaterThan(before);
  await expect.poll(end).toEqual([true, true]);
  await page.evaluate(() => scrollBy(0, -400));
  const at = await page.evaluate(() => scrollY), then = (await rows(page)).length;
  await run(9);
  await expect.poll(async () => (await rows(page)).length).toBeGreaterThan(then);
  expect(await page.evaluate(() => scrollY)).toBe(at);
  await page.close();
});

test("without a mouse the keys move the page, and a finger can read a small terminal", async ({ browser }) => {
  const page = await browser.newPage(tablet); // with a keyboard
  await open(page, "day12");
  await terminal(page).focus();
  await page.keyboard.press("PageDown");
  await expect.poll(() => page.evaluate(() => scrollY)).toBeGreaterThan(100);
  // A screen reader gets the rows themselves. A second tree of them would stop a phone for seconds.
  await expect(page.locator(".xterm-accessibility")).toHaveCount(0);
  await expect(page.locator(".xterm-rows")).not.toHaveAttribute("aria-hidden", "true");
  await page.close();

  const laptop = await browser.newPage({ viewport: { width: 1280, height: 860 }, hasTouch: true });
  await laptop.route(/\.(?:js|css)$/, async (route) => { // and a mouse, which the browser leaves out when it plays a touch screen
    const answer = await route.fetch();
    await route.fulfill({ response: answer, body: (await answer.text()).replace(/\(any-pointer: ?fine\)/g, "(min-width: 0px)") });
  });
  await open(laptop, "day12");
  const before = await rows(laptop), { x, y } = await laptop.locator(".screen").boundingBox();
  const touch = await laptop.context().newCDPSession(laptop);
  const swipe = async (...stops) => {
    const send = (type, at) => touch.send("Input.dispatchTouchEvent", { type, touchPoints: at === undefined ? [] : [{ x: x + 200, y: y + at }] });
    await send("touchStart", stops[0]);
    for (const [i, to] of stops.slice(1).entries()) {
      // A slow finger. The browser keeps the first 15 pixels for itself, so the page hears of 16, which is less than a line.
      const way = to - stops[i], steps = Math.ceil(Math.abs(way) / 8);
      for (let step = 1; step <= steps; step++) {
        await send("touchMove", stops[i] + way * step / steps);
        await drawn(laptop); // or the browser would make one long move of them
      }
    }
    await send("touchEnd");
    await drawn(laptop);
  };
  const scrolled = () => laptop.evaluate(() => scrollY);
  await swipe(400, 100);
  expect(before.indexOf((await rows(laptop))[0])).toBeGreaterThan(12);
  expect(await scrolled()).toBe(0);
  await swipe(100, 450);
  expect(await rows(laptop)).toEqual(before);
  // Behind the last line and before the first one the page moves.
  await laptop.setViewportSize({ width: 1280, height: 600 });
  await drawn(laptop); // the terminal gets its new size, and a reader keeps the first line then
  await terminal(laptop).press("End");
  await drawn(laptop);
  const last = await rows(laptop);
  await laptop.evaluate(() => scrollTo(0, 0)); // the key has moved it as well
  await swipe(180, 20);
  await expect.poll(scrolled).toBeGreaterThan(20);
  expect(await rows(laptop)).toEqual(last);
  await terminal(laptop).press("Home");
  await laptop.evaluate(() => scrollTo(0, 1000));
  await swipe(20, 180);
  await expect.poll(scrolled).toBe(0);
  // But not in the middle of a swipe. A finger that turns round far behind the end moves the lines at once.
  await terminal(laptop).press("End");
  await laptop.evaluate(() => scrollTo(0, 0));
  await swipe(20, 90, -150, -100);
  const { height } = await laptop.locator(".xterm-rows > div").first().boundingBox();
  expect(last.indexOf((await rows(laptop)).at(-1))).toBe(last.length - 1 - Math.trunc(50 / height));
  expect(await scrolled()).toBe(0);
  // Two fingers enlarge the page, so the browser gets them.
  await terminal(laptop).press("Home");
  const stopped = await laptop.locator(".screen").evaluate((screen) => {
    const finger = (identifier, clientY) => new Touch({ identifier, target: screen, clientX: 300, clientY });
    const send = (type, ...touches) => !screen.dispatchEvent(new TouchEvent(type, { bubbles: true, cancelable: true, touches }));
    send("touchstart", finger(1, 500));
    const one = send("touchmove", finger(1, 400));
    send("touchstart", finger(1, 500), finger(2, 520));
    return [one, send("touchmove", finger(1, 400), finger(2, 620))];
  });
  expect(stopped).toEqual([true, false]);
  await laptop.close();
});

test("the browser draws no scroll bar behind the terminal, which has its own", async ({ playwright, browserName }) => {
  const browser = await playwright[browserName].launch({ ignoreDefaultArgs: ["--hide-scrollbars"] }); // as for a visitor. The other tests have none
  const page = await browser.newPage({ viewport: { width: 1280, height: 860 } });
  await page.goto(new URL("/log.html#day12", test.info().project.use.baseURL).href);
  await expect.poll(() => words(page)).not.toEqual([]);
  const viewport = page.locator(".xterm-viewport"), wide = (one) => one.offsetWidth - one.clientWidth;
  await expect(viewport).toHaveCSS("scrollbar-width", "none");
  expect(await viewport.evaluate(wide)).toBe(0);
  const reserved = await page.evaluate(() => {
    const probe = document.body.appendChild(document.createElement("div"));
    probe.style.cssText = "position: fixed; width: 100px; height: 100px; overflow: scroll; scrollbar-width: auto";
    const width = probe.offsetWidth - probe.clientWidth;
    probe.remove();
    return width;
  });
  if (reserved) { // overlay scroll bars take no room even when shown
    await viewport.evaluate((one) => { one.style.scrollbarWidth = "auto"; });
    expect(await viewport.evaluate(wide)).toBe(reserved);
  }
  await browser.close();
});

test("every colour can be read", async ({ log }) => {
  const seen = new Set();
  for (const address of ["ros2/7437350b", "ros2/5728bb99", "bin8/120e231c", "ros2/b"]) {
    await open(log, address);
    const back = await log.locator(".screen").evaluate((one) => getComputedStyle(one).backgroundColor);
    for (const [text, front] of await log.locator(".xterm-rows span").evaluateAll((all) => all.filter((one) => one.textContent.trim()).map((one) => [one.textContent, getComputedStyle(one).color]))) {
      seen.add(front);
      expect(contrast(front, back), text).toBeGreaterThan(4.5);
    }
  }
  expect(seen.size).toBeGreaterThanOrEqual(6); // time, stage, plain, success, failure and warning
  // The numbers of the lines are quieter than the text.
  const [number, plain, back] = await log.locator(".xterm-rows > div").first().evaluate((row) => [getComputedStyle(row, "::before").color, getComputedStyle(row).color, getComputedStyle(row.closest(".screen")).backgroundColor]);
  expect(contrast(number, back)).toBeGreaterThan(4.5);
  expect(contrast(number, back)).toBeLessThan(contrast(plain, back) / 1.5);
  // The terminal and the space around its text have one colour.
  const colours = await log.locator(".screen, .screen *").evaluateAll((all) => all.filter((one) => one.clientWidth > 300).map((one) => getComputedStyle(one).backgroundColor));
  expect(new Set(colours.filter((colour) => !/^rgba\(.*, 0\)$/.test(colour))).size).toBe(1);
  // What went well, what went wrong and what somebody has to look at differ. A row has many parts, so take its last word.
  const colourOf = async (address, words) => {
    await open(log, address);
    const [colour] = await log.locator(".xterm-rows > div").evaluateAll((all, words) => all.filter((row) => row.textContent.replaceAll("\u00a0", " ").includes(words))
      .map((row) => getComputedStyle([...row.children].findLast((one) => one.textContent.trim())).color), words);
    expect(colour).toMatch(/^rgb/);
    return colour;
  };
  const kinds = [await colourOf("recheck", "빈 곳 7번"), await colourOf("recheck", "Missing marker"), await colourOf("ros2/e39e23b0", "안전 위반 없음"), await colourOf("ros2/3fb32223", "안전 위반 없음")];
  expect(new Set(kinds).size).toBe(4);
  // Words that were found lie on another colour. The first of them is marked, and its colour is behind the row.
  await open(log, "bin8/120e231c");
  await log.getByLabel("찾기").fill("Lost grip");
  await expect(log.locator(".xterm-selection > div").first()).toBeVisible();
  await drawn(log);
  const found = await log.evaluate(() => {
    const mark = document.querySelector(".xterm-selection > div"), place = mark.getBoundingClientRect();
    return [...document.querySelectorAll(".xterm-rows span")].filter((one) => one.textContent.trim()).map((one) => {
      const { left, right, top } = one.getBoundingClientRect();
      const inside = Math.abs(top - place.top) < 4 && left > place.left - 2 && right < place.right + 2;
      return [one.textContent, getComputedStyle(one).color, getComputedStyle(inside ? mark : one).backgroundColor];
    }).filter(([, , back]) => !/^rgba\(.*, 0\)$/.test(back));
  });
  expect(found.map(([text]) => text).join("")).toBe("LostgripLostgrip"); // in two rows, without the blanks
  expect(new Set(found.map(([, , back]) => back)).size).toBe(2);
  for (const [text, front, back] of found) expect(contrast(front, back), text).toBeGreaterThan(4.5);
});

test("a contrast theme of Windows shows every line once", async ({ log }) => {
  await log.emulateMedia({ forcedColors: "active" });
  await open(log, "bin8");
  const colours = (what) => log.locator(what).evaluateAll((all) => [...new Set(all.filter((one) => one.textContent.trim()).map((one) => getComputedStyle(one).color))]);
  await expect.poll(() => colours(".xterm-accessibility-tree > div")).toEqual(["rgba(0, 0, 0, 0)"]); // the text for a screen reader lies on the other one
  const back = await log.locator(".screen").evaluate((one) => getComputedStyle(one).backgroundColor);
  for (const front of await colours(".xterm-rows span")) expect(contrast(front, back)).toBeGreaterThan(4.5);
});

for (const address of ["bin8", "bin8/20b1a087", "bin8/120e231c"]) test(`everything fits, and the search stays in the window: ${address}`, async ({ log }) => {
  await open(log, address);
  for (const [width, height] of [[320, 600], [390, 800], [768, 1024], [1000, 700], [1280, 720], [1920, 1080]]) {
    await log.setViewportSize({ width, height });
    await expect.poll(() => log.evaluate(() => {
      const [screen, xterm, search] = [".screen", ".xterm-screen", "[role=search]"].map((one) => document.querySelector(one).getBoundingClientRect());
      const text = Math.max(...[...document.querySelectorAll(".xterm-rows > div")].map((row) => row.lastElementChild?.getBoundingClientRect().right ?? 0));
      return [document.documentElement.scrollWidth - innerWidth, xterm.bottom <= screen.bottom, text <= screen.right, innerWidth < 1000 || search.bottom <= innerHeight];
    }), `${width}`).toEqual([0, true, true, true]);
  }
});

test("what somebody asks before the terminal has loaded is done when it has", async ({ page }) => {
  let load;
  await page.route("**/screen-*.js", async (route) => {
    await new Promise((done) => { load = done; });
    await route.continue();
  });
  await page.goto("/log.html#day12/0a5f8449");
  await page.getByRole("button", { name: "그 줄 보기" }).click();
  await expect(page.getByText("터미널을 불러오는 중입니다.")).toBeVisible();
  await expect.poll(() => typeof load).toBe("function");
  load();
  await expect.poll(async () => (await marked(page)) ?? []).toEqual([expect.stringMatching(/안착 확인 멈춤 Off centre/), true]);
  await expect(page.getByRole("search").getByRole("status")).toHaveText("2곳 가운데 1번째");
});

for (const [name, device] of [["a window", { viewport: { width: 1280, height: 860 } }], ["a phone", phone]]) test(`in ${name} nobody is led to a line of another record`, async ({ browser }) => {
  const context = await browser.newContext(device), page = await context.newPage(), problems = [];
  page.on("pageerror", (error) => problems.push(error.message));
  // In a busy browser what is due at once comes late.
  await page.addInitScript(() => {
    const own = window.setTimeout, late = [];
    window.setTimeout = (act, wait, ...more) => {
      if (wait || !window.busy) return own(act, wait, ...more);
      late.push(() => act(...more));
      return 0;
    };
    window.goOn = () => { window.busy = false; for (const act of late.splice(0)) act(); };
  });
  const busy = (now) => page.evaluate((now) => { window.busy = now; }, now);
  // The record is chosen after the button was pressed. Until then the terminal has not come, or the page has not
  // passed the question on, or the terminal has not begun with it.
  for (const late of ["terminal", "question", "answer"]) for (const [ask, found] of [
    [() => page.getByRole("button", { name: "그 줄 보기" }).click(), ""],
    [() => page.getByRole("searchbox").fill("촬영"), /^\d곳 가운데 1번째$/], // a word can be found in any record
  ]) {
    let load;
    await page.route("**/screen-*.js", async (route) => {
      await new Promise((done) => { load = done; });
      await route.continue();
    });
    await page.goto("about:blank");
    await page.goto("/log.html#bin8/120e231c");
    await expect.poll(() => typeof load).toBe("function");
    await busy(late === "question");
    await ask();
    await busy(late === "answer");
    if (late === "answer") {
      load();
      await expect(page.locator(".xterm-rows")).toBeAttached();
    }
    await record(page).selectOption("recheck");
    await expect(said(page)).toContainText("사건 6건");
    if (late === "answer") await page.evaluate(() => window.goOn());
    else load();
    await expect.poll(async () => (await words(page)).length).toBeGreaterThan(5);
    await page.evaluate(() => { window.goOn(); return new Promise((done) => setTimeout(done, 100)); });
    await drawn(page);
    await expect(page.getByRole("search").getByRole("status"), late).toHaveText(found);
    if (!found) expect(await marked(page), late).toBeFalsy();
    await page.unroute("**/screen-*.js");
  }
  expect(problems).toEqual([]);
  await context.close();
});

test("an episode that was asked for stays in the address when its record cannot be loaded", async ({ page }) => {
  await page.route("**/events-*.js", (route) => route.abort());
  await page.goto("/log.html#day12/0a5f8449");
  await expect(page.getByRole("alert")).toContainText("새로 고침을 눌러 다시 시도해 주세요.");
  expect(new URL(page.url()).hash).toBe("#day12/0a5f8449");
  await page.unroute("**/events-*.js");
  await page.reload();
  await expect(said(page)).toHaveText("사건 16건, 7.805초. 실패");
  await expect.poll(async () => (await words(page))[0]).toBe("에피소드 0a5f8449");
  await open(page, "bin8/nothing"); // this record has no such episode
  expect(new URL(page.url()).hash).toBe("#bin8");
  await page.evaluate(() => { location.hash = "bin8/zzz"; }); // typed over it
  await expect.poll(() => new URL(page.url()).hash).toBe("#bin8");
});

test("a part that cannot be loaded leaves a message", async ({ page, context }) => {
  await page.route("**/screen-*.js", (route) => route.abort());
  await page.goto("/log.html");
  await expect(page.getByRole("alert")).toContainText("터미널을 불러오지 못했습니다.");
  const other = await context.newPage();
  await other.route("**/bin8_events-*.js", (route) => route.abort());
  await other.goto("/log.html");
  await expect(other.getByRole("alert")).toContainText("기록을 불러오지 못했습니다.");
  await record(other).selectOption("day11");
  await expect(said(other)).toContainText("사건 15건");
});
