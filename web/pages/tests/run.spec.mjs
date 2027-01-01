// What a run left behind, beside its log: its photographs and its poses. The runs are made up here, with a
// small model in the place of the robot. tests/integration/test_live_log.py has real ones.
import { createHash } from "node:crypto";
import fs, { appendFileSync, mkdirSync, readFileSync, renameSync, rmSync, symlinkSync, utimesSync, writeFileSync } from "node:fs";
import { request } from "node:http";
import { syncBuiltinESMExports } from "node:module";
import { dirname, join } from "node:path";
import { deflateSync, crc32 } from "node:zlib";
import { devices, expect } from "@playwright/test";
import { ARM, EYES, mujoco, redIn as redOf, seenFrom } from "./drawn.mjs";
import { said } from "../src/log/words.js";
import { heard, line, many, test } from "./following.mjs";
import { pull } from "./pull.mjs";

const idOf = (sign) => `${sign.repeat(8)}-0000-4000-8000-000000000000`;
const at = "2026-12-30T04:05:06.789+00:00"; // 13:05:06 in Seoul
test.use({ timezoneId: "Asia/Seoul" });

// A picture of one colour, and one with these colours in its lines, from the upper one on.
const png = (...colour) => picture(Array(3).fill(Array(4).fill(colour)));
function picture(lines) {
  const part = (name, data) => {
    const body = Buffer.concat([Buffer.from(name), data]), long = Buffer.alloc(4), sum = Buffer.alloc(4);
    long.writeUInt32BE(data.length);
    sum.writeUInt32BE(crc32(body));
    return Buffer.concat([long, body, sum]);
  };
  const head = Buffer.from([0, 0, 0, lines[0].length, 0, 0, 0, lines.length, 8, 2, 0, 0, 0]), rows = lines.map((line) => Buffer.from([0, ...line.flat()]));
  return Buffer.concat([Buffer.from("\x89PNG\r\n\x1a\n", "latin1"), part("IHDR", head), part("IDAT", deflateSync(Buffer.concat(rows))), part("IEND", Buffer.alloc(0))]);
}

// What the runner tells of an episode, and what save_frames() in scripts/compare_episodes.py writes beside it.
const summaryOf = (sign) => `${JSON.stringify({ episode_id: idOf(sign), outcome: "success" })}\n`;
const proofOf = (sign, files) => JSON.stringify({ episode_id: idOf(sign), sha256: Object.fromEntries(["model.mjb", "frames.jsonl", "summary.json"].map((name) => [name, createHash("sha256").update(files[name]).digest("hex")])) });
// Leaves what scripts/multi_bin.py leaves at the end of a run. photos: a colour and a time for each of them.
function leave(folder, sign, status, { reason = null, photos = {}, files = {}, ...more } = {}) {
  const id = idOf(sign), runs = join(dirname(folder), "results/runs"), own = join(runs, id), told = { top: null, settled: null };
  mkdirSync(own, { recursive: true });
  for (const [name, [colour, sim_time_s]] of Object.entries(photos)) {
    writeFileSync(join(own, `${name}.png`), png(...colour));
    told[name] = { path: `${id}/${name}.png`, captured_at: at, sim_time_s };
  }
  if (files["model.mjb"] && files["frames.jsonl"]) {
    files = { "summary.json": summaryOf(sign), ...files };
    files = { "recording.json": proofOf(sign, files), ...files };
  }
  for (const [name, data] of Object.entries(files)) writeFileSync(join(own, name), data);
  const record = JSON.stringify({ episode_id: id, started_at: at, finished_at: at, status, stop_reason: reason, result: null, photos: told, ...more });
  for (const file of [join(own, "episode.json"), join(runs, "latest.json")]) writeFileSync(file, record);
  return id;
}
const of = (sign, ...rest) => { const [time, stage, name, more] = rest; return line(sign, time, stage, name, { episode_id: idOf(sign), ...more }); };
// The log of an episode that goes well, and of one that finds no empty bin.
const good = (sign) => of(sign, 0, "SELECT", "selected", { seq: 1, empty: [8] }) + of(sign, 0.5, "carry", "started", { seq: 2 }) + of(sign, 1, "FINISH", "judged", { seq: 3, outcome: "success", safety: "clear" });
const stop = (sign) => of(sign, 0, "SELECT", "stopped", { seq: 1, bin_id: null, reason: "No empty bin" });

const panel = (page) => page.getByRole("region", { name: "사진과 자세" });
const choose = (page, sign) => page.getByRole("combobox", { name: "에피소드" }).selectOption(idOf(sign));
// The colour of every photograph as the browser has decoded it.
const colours = (page) => panel(page).locator("img").evaluateAll((all) => Promise.all(all.map(async (image) => {
  await image.decode();
  const canvas = new OffscreenCanvas(1, 1), pen = canvas.getContext("2d");
  pen.drawImage(image, 0, 0);
  return [...pen.getImageData(0, 0, 1, 1).data].slice(0, 3);
})));
const RED = [200, 20, 20], GREEN = [20, 160, 40], BLUE = [20, 40, 200];

test("an episode shows its own photographs and nothing of the one before", async ({ page, serve, folder }) => {
  writeFileSync(join(folder, "events.jsonl"), good("a") + stop("b") + good("c"));
  leave(folder, "a", "PASS", { photos: { top: [RED, 0], settled: [GREEN, 8.3], rescan_1: [BLUE, 4.725], front: [RED, 1] } }); // the page knows no front
  // A picture lies there, but its record does not name it.
  leave(folder, "b", "STOP", { reason: "No empty bin", photos: { top: [BLUE, 0] }, files: { "settled.png": png(...GREEN) } });
  const port = await serve(0);
  await page.goto(`http://127.0.0.1:${port}/log.html#now/aaaaaaaa`);
  const left = panel(page), figures = left.getByRole("figure");
  await expect(figures).toHaveText([
    "집기 전, 위에서시뮬레이션 0.000초 · 12월 30일 13:05:06에 찍음",
    "다시 찍은 1번째, 위에서시뮬레이션 4.725초 · 12월 30일 13:05:06에 찍음",
    "놓은 뒤, 비스듬히시뮬레이션 8.300초 · 12월 30일 13:05:06에 찍음",
  ]);
  expect(await colours(page)).toEqual([RED, BLUE, GREEN]);
  await expect(left.getByRole("img", { name: "놓은 뒤, 비스듬히 찍은 사진" })).toHaveCount(1);
  await expect(left.getByRole("link").first()).toHaveAttribute("href", RegExp(`^\\./runs/${idOf("a")}/top\\.png\\?`));
  await expect(left).toContainText("자세를 저장하지 않은 에피소드입니다. uv run --locked robo-cleaner --record로 실행하면");

  await choose(page, "b");
  await expect(figures).toHaveText(["집기 전, 위에서시뮬레이션 0.000초 · 12월 30일 13:05:06에 찍음"]);
  expect(await colours(page)).toEqual([BLUE]);
  await expect(left).toContainText("팔이 움직이기 전에 멈춰서 자세가 없습니다.");

  // An episode of the log that left nothing in this folder.
  await choose(page, "c");
  await expect(left).toHaveText("이 에피소드가 results/runs에 남긴 것이 없습니다. 방금 끝났다면 곧 나옵니다.");
  await page.getByRole("combobox", { name: "에피소드" }).selectOption("");
  await expect(left).toHaveCount(0);

  // The runs of the stored logs are not in this folder, so nobody looks for them.
  await page.getByRole("combobox", { name: "기록" }).selectOption("recheck");
  await page.getByRole("combobox", { name: "에피소드" }).selectOption({ index: 1 });
  await expect(page.getByRole("region", { name: "문제가 난 곳" }).or(page.locator(".screen")).first()).toBeVisible();
  await expect(left).toHaveCount(0);
});

test("in a wide window somebody shares the width between a run and its log", async ({ page, serve, folder }) => {
  writeFileSync(join(folder, "events.jsonl"), good("a") + good("b"));
  for (const sign of "ab") leave(folder, sign, "PASS", { photos: { top: [RED, 0], settled: [GREEN, 1] } });
  await page.setViewportSize({ width: 1280, height: 800 });
  const address = `http://127.0.0.1:${await serve(0)}/log.html#now/aaaaaaaa`, handle = page.getByRole("separator", { name: "사진과 자세의 너비" });
  const open = async () => { await page.goto("about:blank"); await page.goto(address); await expect(panel(page).getByRole("figure")).toHaveCount(2); await expect(page.locator(".xterm-rows")).toContainText("판정"); };
  // How wide both are, what the handle tells, and whether the text of the terminal is as wide as its room.
  const look = () => page.evaluate(() => {
    const [left, right, text] = [".run", ".screen", ".xterm-screen"].map((one) => document.querySelector(one).getBoundingClientRect());
    return {
      left: left.width, right: right.width, share: Number(document.querySelector(".beside > .handle").ariaValueNow), gap: Math.round(right.left - left.right),
      fits: text.right <= right.right - 14 && text.right > right.right - 28, wide: document.documentElement.scrollWidth - innerWidth,
    };
  });
  await open();
  const { left: first, right } = await look(), whole = first + 16 + right, share = (left) => 100 * (left + 8) / whole; // where the middle of the gap is
  expect(right / first).toBeCloseTo(6 / 5, 2);
  const is = (left) => async () => {
    await expect.poll(async () => { const { left: own, share: told, gap, fits, wide } = await look(); return [Math.abs(own - left) < 2, Math.abs(told - share(left)) < 1, gap, fits, wide]; }, `${left}`).toEqual([true, true, 16, true, 0]);
  };
  await is(first)();
  await expect(handle).toHaveAttribute("aria-orientation", "vertical");
  await expect(panel(page)).toHaveId(await handle.getAttribute("aria-controls"));
  await pull(page, handle, [-90, 40, is(first - 90)], [5000, 0, is(0.7 * whole - 8)], [-5000, 0, is(0.3 * whole - 8)], [110, -20, is(first + 110)]);
  await open(); // for the next visit
  await is(first + 110)();
  await choose(page, "b"); // and for every run
  await is(first + 110)();
  await page.setViewportSize({ width: 1000, height: 700 }); // the same share of a window that is less wide
  await expect.poll(async () => { const { left, right } = await look(); return (left + 8) / (left + 16 + right); }).toBeCloseTo(share(first + 110) / 100, 2);
  await page.setViewportSize({ width: 999, height: 700 }); // nothing stands beside the terminal any more
  await expect(handle).toHaveCount(0);
  await expect(page.getByRole("separator")).toHaveCount(1);
  await page.setViewportSize({ width: 1280, height: 800 });
  await handle.dblclick();
  await is(first)();
  for (const [key, left] of [["ArrowLeft", first - 0.02 * whole], ["ArrowRight", first], ["End", 0.7 * whole - 8], ["Home", 0.3 * whole - 8], ["Enter", first]]) {
    await handle.press(key);
    await is(left)();
  }
  await expect(handle).toHaveCSS("outline-style", "solid");
  await page.keyboard.press("Tab"); // it stands between the photographs and the terminal, for the keyboard as well
  await expect(page.getByRole("textbox", { name: "실행 로그" })).toBeFocused();
  await handle.press("Home");
  await page.evaluate(() => { localStorage[Object.keys(localStorage)[0]] = "1000"; }); // nobody can choose that
  await open();
  await is(first)();
  await page.getByRole("combobox", { name: "에피소드" }).selectOption(""); // all of them have no photographs
  await expect(handle).toHaveCount(0);
});

test("the handle between a run and its log is there for every eye and every hand, and gets in no way", async ({ page, serve, folder }) => {
  const problems = [], names = ["top", "rescan_1", "rescan_2", "rescan_3", "rescan_4", "rescan_5", "settled"]; // so the page is longer than the window
  page.on("pageerror", ({ message }) => problems.push(message));
  writeFileSync(join(folder, "events.jsonl"), Array.from({ length: 80 }, (_, i) => of("a", i / 10, "carry", "started", { seq: i + 1 })).join(""));
  leave(folder, "a", "ERROR", { photos: Object.fromEntries(names.map((name, i) => [name, [RED, i]])) });
  await page.setViewportSize({ width: 1100, height: 620 });
  await page.goto(`http://127.0.0.1:${await serve(0)}/log.html#now/aaaaaaaa`);
  await expect(panel(page).getByRole("figure")).toHaveCount(names.length);
  await expect(page.locator(".xterm-rows")).toContainText("운반");
  const handle = page.getByRole("separator", { name: "사진과 자세의 너비" }), scrolled = () => page.evaluate(() => scrollY);
  const gap = () => page.evaluate(() => [document.querySelector(".run").getBoundingClientRect().right, document.querySelector(".screen").getBoundingClientRect().left]);
  await expect(handle).toHaveCSS("cursor", "ew-resize");
  // A hand gets all of the gap and some of what is on its left, but nothing of the terminal.
  const [left, right] = await gap(), taken = await handle.evaluate((one, left) => Array.from({ length: 80 }, (_, i) => Math.round(left) - 30 + i).filter((x) => document.elementFromPoint(x, 500) === one), left);
  expect([taken.length >= 24, taken[0] <= left, Math.abs(taken.at(-1) - right) < 2]).toEqual([true, true, true]);
  // The grip stands in the middle of the gap, wherever the page is.
  const grip = async () => {
    const x = Math.ceil(left), y = Math.max(0, Math.ceil((await handle.boundingBox()).y)), data = (await page.screenshot({ clip: { x, y, width: Math.floor(right) - x, height: 620 - y } })).toString("base64");
    return page.evaluate(async (data) => {
      const image = await createImageBitmap(await (await fetch(`data:image/png;base64,${data}`)).blob()), pen = new OffscreenCanvas(image.width, image.height).getContext("2d");
      pen.drawImage(image, 0, 0);
      const { data: rgb } = pen.getImageData(0, 0, image.width, image.height), dark = [];
      for (let i = 0; i < rgb.length; i += 4) if (rgb[i] < 140) dark.push([(i / 4) % image.width, Math.floor(i / 4 / image.width)]);
      const [x, y] = [0, 1].map((side) => dark.map((one) => one[side])), long = (all) => Math.max(...all) - Math.min(...all) + 1;
      return { wide: long(x), high: long(y), off: Math.abs((Math.max(...x) + Math.min(...x) + 1) / 2 - image.width / 2) };
    }, data);
  };
  for (const down of [0, 1e6]) {
    await page.evaluate((down) => scrollTo(0, down), down);
    const { wide, high, off } = await grip();
    expect([wide >= 3 && wide <= 5, high >= 40 && high <= 50, off <= 1], `${down}`).toEqual([true, true, true]);
  }
  await page.evaluate(() => scrollTo(0, 0));
  // At the very edge of the terminal the wheel still moves the lines, and not the page.
  const first = () => page.locator(".xterm-rows > div").first().getAttribute("data-line");
  await page.getByRole("textbox", { name: "실행 로그" }).press("Home");
  await page.evaluate(() => scrollTo(0, 0));
  await expect.poll(first).toBe("1");
  await page.mouse.move(right + 1, 500);
  await page.mouse.wheel(0, 100);
  await expect.poll(first).not.toBe("1");
  expect(await scrolled()).toBe(0);
  // Its keys move nothing but the handle.
  await handle.evaluate((one) => one.focus({ preventScroll: true }));
  const told = Number(await handle.getAttribute("aria-valuenow"));
  await page.keyboard.press("ArrowRight");
  await expect(handle).toHaveAttribute("aria-valuetext", `${told + 2}퍼센트`);
  expect(await scrolled()).toBe(0);
  // When it has gone, the window can still get another size.
  await page.getByRole("combobox", { name: "에피소드" }).selectOption("");
  await expect(handle).toHaveCount(0);
  await page.setViewportSize({ width: 1200, height: 700 });
  await expect(page.getByRole("separator", { name: "터미널 높이" })).toHaveAttribute("aria-valuemax", `${700 - 96}`);
  expect(problems).toEqual([]);
});

test("opening an episode again respects the width chosen in another tab", async ({ page, serve, folder }) => {
  writeFileSync(join(folder, "events.jsonl"), good("a"));
  leave(folder, "a", "PASS", { photos: { top: [RED, 0] } });
  const address = `http://127.0.0.1:${await serve(0)}/log.html#now/aaaaaaaa`, other = await page.context().newPage();
  const handle = (tab) => tab.getByRole("separator", { name: "사진과 자세의 너비" });
  const kept = () => page.evaluate(() => localStorage.getItem("robo-cleaner.log.share"));
  await page.goto(address);
  await expect(handle(page)).toBeVisible();
  await other.goto(address);
  await handle(other).press("Home");
  await expect.poll(kept).toBe("30");
  await handle(page).press("Enter"); // an explicit reset counts even if this tab still has its first width
  expect(await kept()).toBeNull();
  for (const [key, width] of [["End", "70"], ["Home", "30"]]) {
    await page.getByRole("combobox", { name: "에피소드" }).selectOption("");
    await expect(handle(page)).toHaveCount(0);
    await handle(other).press(key);
    await expect(handle(other)).toHaveAttribute("aria-valuenow", width);
    await expect.poll(kept).toBe(width);
    await choose(page, "a");
    await expect(handle(page)).toBeVisible();
    expect(await kept()).toBe(width);
    await expect(handle(page)).toHaveAttribute("aria-valuenow", width);
  }
});

test("a width stays for the other episodes, also when the browser stores nothing", async ({ page, serve, folder }) => {
  writeFileSync(join(folder, "events.jsonl"), good("a") + good("b"));
  for (const sign of "ab") leave(folder, sign, "PASS", { photos: { top: [RED, 0] } });
  await page.addInitScript(() => { // as when somebody has forbidden all data of the page
    Object.defineProperty(window, "localStorage", { get() { throw new DOMException("Access is denied", "SecurityError"); } });
  });
  await page.goto(`http://127.0.0.1:${await serve(0)}/log.html#now/aaaaaaaa`);
  const handle = page.getByRole("separator", { name: "사진과 자세의 너비" });
  await handle.press("Home");
  await expect(handle).toHaveAttribute("aria-valuenow", "30");
  await page.getByRole("combobox", { name: "에피소드" }).selectOption("");
  await expect(handle).toHaveCount(0);
  await choose(page, "b");
  await expect(handle).toHaveAttribute("aria-valuenow", "30");
});

test("without a mouse the first line in the window stays while a finger shares the width", async ({ browser, serve, folder }) => {
  // Beside the photographs every third line needs more than one row, and in other places when it gets less room.
  writeFileSync(join(folder, "events.jsonl"), Array.from({ length: 200 }, (_, i) => of("a", i / 10, "carry", "started", { seq: i + 1, reason: i % 3 ? "" : "one two three ".repeat(6) })).join(""));
  leave(folder, "a", "ERROR", { photos: { top: [RED, 0], settled: [GREEN, 1] } });
  const page = await browser.newPage({ ...devices["iPad Pro 11 landscape"], defaultBrowserType: undefined });
  await page.goto(`http://127.0.0.1:${await serve(0)}/log.html#now/aaaaaaaa`);
  await expect(panel(page).getByRole("figure")).toHaveCount(2);
  const line = page.locator('.xterm-rows > [data-line="87"]'), rows = () => page.locator(".xterm-rows > div").count(), upper = async () => Math.abs((await line.boundingBox()).y) < 3;
  await expect(async () => { // as soon as the photographs have their place
    await line.evaluate((one) => scrollBy(0, one.getBoundingClientRect().top));
    await page.waitForTimeout(200);
    expect(await upper()).toBe(true);
  }).toPass();
  const { x } = await page.getByRole("separator", { name: "사진과 자세의 너비" }).boundingBox(), touch = await page.context().newCDPSession(page), before = await rows();
  const send = (type, ...right) => touch.send("Input.dispatchTouchEvent", { type, touchPoints: right.map((right) => ({ x: x + 8 + right, y: 400 })) });
  await send("touchStart", 0);
  for (const [from, to] of [[0, 160], [160, 0]]) {
    for (let step = 1; step <= 8; step++) await send("touchMove", from + (to - from) * step / 8);
    await expect.poll(async () => (await rows()) > before).toBe(to > 0); // there are more of them above that line as well
    await expect.poll(upper, `${to}`).toBe(true);
  }
  await send("touchEnd");
  await page.close();
});

test("photographs come when the run has ended, without a new page", async ({ page, serve, folder }) => {
  const file = join(folder, "events.jsonl"), [first, second, last] = good("a").split(/(?<=\n)/);
  mkdirSync(join(dirname(folder), "results/runs", idOf("0")), { recursive: true }); // one that broke off before its end
  const port = await serve(0);
  await page.goto(`http://127.0.0.1:${port}/log.html#now/${idOf("a")}`);
  await expect(page.getByText("아직 기록이 없습니다.")).toBeVisible();
  writeFileSync(file, first + second);
  await expect(panel(page)).toHaveText("에피소드가 끝나면 사진과 자세가 나옵니다.");
  appendFileSync(file, last); // the robot writes its log first, and then its record
  await expect(panel(page)).toHaveText("이 에피소드가 results/runs에 남긴 것이 없습니다. 방금 끝났다면 곧 나옵니다.");
  leave(folder, "a", "PASS", { photos: { top: [GREEN, 0] } });
  await expect(panel(page).getByRole("figure")).toHaveCount(1);
  expect(await colours(page)).toEqual([GREEN]);
  // One more run ends while this one is open.
  appendFileSync(file, good("b"));
  leave(folder, "b", "PASS", { photos: { top: [BLUE, 0], settled: [RED, 8] } });
  await choose(page, "b");
  await expect(panel(page).getByRole("figure")).toHaveCount(2);
  expect(await colours(page)).toEqual([BLUE, RED]);
});

test("a run that could not store its record is an error, whatever its log says", async ({ page, serve, folder }) => {
  const full = "[Errno 28] No space left on device";
  const lost = "Lost grip at carry", failed = of("d", 0.5, "carry", "started", { seq: 1 }) + of("d", 0.75, "carry", "stopped", { seq: 2, reason: lost }) + of("d", 1, "FINISH", "judged", { seq: 3, outcome: "failure", reason: lost, safety: "clear" });
  const unsafe = of("f", 0.4, "carry", "started", { seq: 1, safety: "violation" }) + of("f", 1, "FINISH", "judged", { seq: 2, outcome: "success", safety: "clear" });
  writeFileSync(join(folder, "events.jsonl"), unsafe + good("a") + good("b") + of("c", 0, "standby", "started", { seq: 1 }) + of("c", 5.205, "carry", "started", { seq: 2 }) + failed + good("9") + good("8") + of("e", 0, "standby", "started", { seq: 1 }));
  leave(folder, "a", "PASS", { photos: { top: [RED, 0] } });
  leave(folder, "b", "ERROR", { reason: full, photos: { top: [BLUE, 0] } });
  leave(folder, "c", "ERROR", { reason: "MuJoCo ran out of memory", photos: { top: [GREEN, 0] } });
  leave(folder, "d", "ERROR", { reason: full });
  leave(folder, "e", "STOP", { reason: "Singular matrix" }); // the newest one goes on no more
  leave(folder, "f", "ERROR", { reason: full });
  leave(folder, "9", "ERROR"); // nobody knows why, but it was lost all the same
  leave(folder, "8", "STOP", { reason: "No picture of the end" });
  const port = await serve(0), trouble = page.getByRole("region", { name: "문제가 난 곳" });
  await page.goto(`http://127.0.0.1:${port}/log.html#now`);
  await expect(page.getByText("에피소드 8개, 사건 20건. 성공 1, 오류 7. 안전 위반 1.")).toBeVisible();
  await expect(page.getByRole("combobox", { name: "에피소드" }).locator("option")).toHaveText(["모두", `1. ffffffff · 오류 · ${full}`, "2. aaaaaaaa · 성공", `3. bbbbbbbb · 오류 · ${full}`, "4. cccccccc · 오류 · MuJoCo ran out of memory", `5. dddddddd · 오류 · ${full}`, "6. 99999999 · 오류", "7. 88888888 · 오류 · No picture of the end", "8. eeeeeeee · 오류 · Singular matrix"]);
  await expect(page.locator(".troubled button")).toHaveText(["1번 · 운반", "3번 · 종료", "4번 · 운반", "5번 · 운반", "6번 · 종료", "7번 · 종료", "8번 · 대기"]);

  await choose(page, "b");
  await expect(trouble.locator("p")).toHaveText(["문제가 난 곳 로봇이 끝낸 뒤 결과를 저장할 때입니다. 로그에 남은 결과는 ‘성공’입니다.", `${full} 할 일`]);
  await expect(page.getByText("사건 3건, 1초. 오류")).toBeVisible();
  await expect(panel(page)).toContainText("저장한 자세가 없습니다.");
  expect(await colours(page)).toEqual([BLUE]);
  await expect(trouble.getByRole("link", { name: "할 일" })).toHaveAttribute("href", /runbook\.md#실행이-안-될-때$/);
  await choose(page, "c");
  await expect(page.getByRole("region", { name: "기록이 끊긴 곳" }).locator("p")).toHaveText([
    "기록이 끊긴 곳 5.205초, 운반(carry) 단계입니다. 대기 단계까지는 마쳤습니다.", "프로그램이 도중에 끝났습니다. MuJoCo ran out of memory", "할 일",
  ]);
  await choose(page, "d"); // two things went wrong, and the log has the place of the first one
  await expect(trouble.locator("p")).toHaveText([
    "문제가 난 곳 0.750초, 운반(carry) 단계를 시작하고 0.250초 뒤입니다. 마친 단계는 기록에 없습니다.", `이어서 결과를 저장하지 못했습니다. ${full}`, /^Lost grip at carry 그 줄 보기 할 일/,
  ]);
  await choose(page, "f"); // its log does not end well either, although the judge says so
  await expect(trouble.locator("p")).toHaveText([/^문제가 난 곳 0\.400초, 운반\(carry\) 단계입니다\. .* 안전 위반이 있었습니다\.$/, `이어서 결과를 저장하지 못했습니다. ${full}`, "할 일"]);
  await choose(page, "9");
  await expect(trouble.locator("p")).toHaveText(["문제가 난 곳 로봇이 끝낸 뒤 결과를 저장할 때입니다. 로그에 남은 결과는 ‘성공’입니다.", "까닭은 기록에 없습니다. 할 일"]);
  await choose(page, "a");
  await expect(trouble).toHaveCount(0);
});

test("a run that left no record at all is an error as soon as nothing more can come", async ({ page, serve, folder }) => {
  const file = join(folder, "events.jsonl"), runs = join(dirname(folder), "results/runs"), folderOf = (sign) => join(runs, idOf(sign));
  // What a run leaves when the disk is full, or when somebody ends it.
  const breakOff = (sign, photos) => {
    mkdirSync(folderOf(sign), { recursive: true });
    for (const [name, colour, seconds] of photos) {
      writeFileSync(join(folderOf(sign), `${name}.png`), png(...colour));
      utimesSync(join(folderOf(sign), `${name}.png`), Date.parse(at) / 1000 + seconds, Date.parse(at) / 1000 + seconds);
    }
    writeFileSync(join(folderOf(sign), "pending.json"), "");
  };
  const cut = of("b", 0, "standby", "started", { seq: 1 }) + of("b", 5.205, "carry", "started", { seq: 2 });
  const written = (seconds) => utimesSync(file, Date.now() / 1000 + seconds, Date.now() / 1000 + seconds); // when somebody has written to the log
  writeFileSync(file, good("a"));
  written(600); // a slow computer needs more than the ten seconds until nobody writes any more
  breakOff("a", [["settled", GREEN, 8], ["top", RED, 0]]);
  const port = await serve(0), options = page.getByRole("combobox", { name: "에피소드" }).locator("option"), trouble = page.getByRole("region", { name: "문제가 난 곳" });
  await page.goto(`http://127.0.0.1:${port}/log.html#now/aaaaaaaa`);
  await expect(panel(page)).toHaveText("이 에피소드가 results/runs에 남긴 것이 없습니다. 방금 끝났다면 곧 나옵니다.");
  await expect(options.last()).toHaveText("1. aaaaaaaa · 성공"); // its record may still come
  const lost = async () => {
    await expect(options.nth(1)).toHaveText("1. aaaaaaaa · 오류 · episode.json 없음");
    await expect(trouble.locator("p")).toHaveText(["문제가 난 곳 로봇이 끝낸 뒤 결과를 저장할 때입니다. 로그에 남은 결과는 ‘성공’입니다.", "episode.json 없음 할 일"]);
    await expect(panel(page)).toContainText("기록(episode.json)이 없습니다. 도중에 끝났거나 결과를 저장하지 못한 실행입니다. 남은 사진만 보입니다.");
    await expect(panel(page).getByRole("figure")).toHaveText(["집기 전, 위에서12월 30일 13:05:06에 저장함", "놓은 뒤, 비스듬히12월 30일 13:05:14에 저장함"]);
    expect(await colours(page)).toEqual([RED, GREEN]);
  };
  written(-20); // nobody writes any more
  await lost();
  await page.evaluate(() => {
    const list = document.querySelector("#episode"), look = () => window.seen.add(list.options[1].textContent);
    window.seen = new Set();
    new MutationObserver(look).observe(list, { childList: true, subtree: true, characterData: true });
    look();
  });
  // Another run begins and goes on for a while. That brings no record for the one before it.
  breakOff("b", [["top", BLUE, -Date.parse(at) / 1000]]); // a clock that was never set
  for (const [i, more] of cut.split(/(?<=\n)/).slice(0, 2).entries()) {
    appendFileSync(file, more);
    written(600);
    await expect(options.nth(2)).toHaveText("2. bbbbbbbb · 진행 중");
    await expect(page.locator(".pick + .tools")).toContainText("사건 3건"); // still those of the first one
    await page.waitForTimeout(300 * (i + 1));
  }
  mkdirSync(folderOf("d"));
  appendFileSync(file, of("d", 0, "standby", "started", { seq: 1 }));
  written(600);
  await expect(options.nth(2)).toHaveText("2. bbbbbbbb · 기록이 끊김");
  await lost();
  expect(await page.evaluate(() => [...window.seen])).toEqual(["1. aaaaaaaa · 오류 · episode.json 없음"]);
  await choose(page, "b"); // it broke off, and the log says so already
  await expect(panel(page)).toContainText("기록(episode.json)이 없습니다.");
  await expect(panel(page).getByRole("figure")).toHaveText(["집기 전, 위에서1월 1일 09:00:00에 저장함"]);
  await expect(options.nth(2)).toHaveText("2. bbbbbbbb · 기록이 끊김");
  // The newest one may be held by a person for a long time.
  written(-20);
  await choose(page, "d");
  await page.waitForTimeout(600);
  await expect(options.nth(3)).toHaveText("3. dddddddd · 진행 중");
  await expect(panel(page)).toHaveText("에피소드가 끝나면 사진과 자세가 나옵니다.");
  leave(folder, "a", "PASS", { photos: { top: [BLUE, 0] } }); // a slow disk, or somebody has put it back
  await expect(options.nth(1)).toHaveText("1. aaaaaaaa · 성공");
  await choose(page, "a");
  await expect(panel(page).getByRole("figure")).toHaveText(["집기 전, 위에서시뮬레이션 0.000초 · 12월 30일 13:05:06에 찍음"]);
});

test("a run may still store its record while another one that began before its end goes on", async ({ page, serve, folder }) => {
  const file = join(folder, "events.jsonl"), [first, second, last] = good("a").split(/(?<=\n)/), begun = (sign, seq) => of(sign, seq, "carry", "started", { seq });
  for (const sign of "abc") mkdirSync(join(dirname(folder), "results/runs", idOf(sign)), { recursive: true });
  writeFileSync(file, first + begun("b", 1) + second + last + begun("b", 2));
  const options = page.getByRole("combobox", { name: "에피소드" }).locator("option");
  await page.goto(`http://127.0.0.1:${await serve(0)}/log.html#now/aaaaaaaa`);
  await expect(options).toHaveText(["모두", "1. aaaaaaaa · 성공", "2. bbbbbbbb · 진행 중"]);
  await expect(panel(page)).toHaveText("이 에피소드가 results/runs에 남긴 것이 없습니다. 방금 끝났다면 곧 나옵니다.");
  appendFileSync(file, begun("b", 3));
  await page.waitForTimeout(600);
  await expect(options.nth(1)).toHaveText("1. aaaaaaaa · 성공");
  appendFileSync(file, begun("c", 1)); // one that begins later, long after the record should have been there
  await expect(options).toHaveText(["모두", "1. aaaaaaaa · 오류 · episode.json 없음", "2. bbbbbbbb · 기록이 끊김", "3. cccccccc · 진행 중"]);
  mkdirSync(join(dirname(folder), "results/runs", idOf("d")));
  appendFileSync(file, stop("d")); // one event is all that such a run writes
  await page.waitForTimeout(600);
  await expect(options.last()).toHaveText("4. dddddddd · 집기 전에 멈춤 · No empty bin");

  // Two more go on at the same time, and one of them is held up for long before it writes again.
  const quiet = () => utimesSync(file, Date.now() / 1000 - 20, Date.now() / 1000 - 20);
  for (const sign of "ef") mkdirSync(join(dirname(folder), "results/runs", idOf(sign)));
  appendFileSync(file, begun("f", 1) + good("e") + begun("f", 2));
  await expect(options.nth(6)).toHaveText("6. eeeeeeee · 성공");
  quiet();
  await expect(options.nth(6)).toHaveText("6. eeeeeeee · 오류 · episode.json 없음");
  appendFileSync(file, begun("f", 3));
  await page.waitForTimeout(600);
  expect(await options.nth(6).textContent()).toBe("6. eeeeeeee · 오류 · episode.json 없음"); // now, and not when it is quiet once more

  // Somebody begins another log. What was quiet there tells nothing about this one.
  quiet();
  await page.waitForTimeout(600);
  writeFileSync(file, good("a"));
  await expect(options).toHaveText(["모두", "1. aaaaaaaa · 성공"]);
});

test("a log is quiet only when all of it was told", async ({ serve, folder }) => {
  const file = join(folder, "events.jsonl"), count = 45_000;
  writeFileSync(file, many("a", count)); // too long for one part
  utimesSync(file, Date.now() / 1000 - 20, Date.now() / 1000 - 20);
  const told = await heard(await serve(0), (told) => told.at(-1).quiet);
  expect(told.map(({ quiet }) => quiet)).toEqual([...Array(told.length - 1).fill(undefined), true]);
  expect(told.flatMap(({ lines }) => lines).length).toBe(count);
});

test("a record that somebody changes or takes away is read again", async ({ page, serve, folder }) => {
  const log = join(folder, "events.jsonl"), full = "[Errno 28] No space left on device", last = page.getByRole("combobox", { name: "에피소드" }).locator("option").last();
  writeFileSync(log, good("a"));
  utimesSync(log, Date.now() / 1000 - 20, Date.now() / 1000 - 20); // nobody writes any more
  const id = leave(folder, "a", "PASS", { photos: { top: [RED, 0] } }), file = join(dirname(folder), "results/runs", id, "episode.json"), whole = readFileSync(file);
  await page.goto(`http://127.0.0.1:${await serve(0)}/log.html#now/aaaaaaaa`);
  const taken = [/^집기 전, 위에서.*찍음$/, /^놓은 뒤, 비스듬히.*찍음$/], broken = (why) => RegExp(`^1\\. aaaaaaaa · 오류 · episode\\.json을 읽지 못함\\(${why}\\)$`);
  const saved = (name, seconds) => utimesSync(join(dirname(file), `${name}.png`), Date.parse(at) / 1000 + seconds, Date.parse(at) / 1000 + seconds);
  const changes = [ // what is done, what the list says, and the photographs with their words
    [() => leave(folder, "a", "ERROR", { reason: full, photos: { top: [BLUE, 0], settled: [GREEN, 8] } }), `오류 · ${full}`, [BLUE, GREEN], taken],
    [() => { rmSync(file); saved("top", 0); saved("settled", 8); }, "오류 · episode.json 없음", [BLUE, GREEN], [/저장함$/, /저장함$/]], // they are still there
    [() => leave(folder, "a", "PASS", { photos: { top: [GREEN, 0] } }), "성공", [GREEN], taken.slice(0, 1)],
    [() => writeFileSync(file, whole.subarray(0, 90)), broken(".*JSON.*"), [], []],
    [() => leave(folder, "a", "PASS", { photos: { top: [RED, 0] } }), "성공", [RED], taken.slice(0, 1)],
    [() => writeFileSync(file, ""), broken(".*JSON.*"), [], []],
    [() => leave(folder, "a", undefined, { photos: { top: [RED, 0] } }), broken("결과가 적혀 있지 않은 기록"), [RED], taken.slice(0, 1)],
    [() => leave(folder, "a", "PASS", { reason: { toString: null }, photos: { top: [BLUE, 0] } }), broken("까닭이 글이 아닌 기록"), [BLUE], taken.slice(0, 1)],
    [() => writeFileSync(file, "null"), broken("다른 에피소드의 기록"), [], []],
  ];
  await expect(last).toHaveText("1. aaaaaaaa · 성공");
  for (const [change, words, own, figures] of changes) {
    change();
    await expect(last).toHaveText(typeof words === "string" ? `1. aaaaaaaa · ${words}` : words);
    await expect(panel(page).getByRole("figure")).toHaveText(figures);
    await expect.poll(() => colours(page)).toEqual(own);
    await expect(panel(page).getByRole("alert")).toHaveCount(own.length ? 0 : 1);
    if (!own.length) expect(await panel(page).getByRole("alert").textContent(), words).not.toMatch(/undefined|null/);
  }
  // Somebody moves the whole folder away and puts it back.
  leave(folder, "a", "STOP", { reason: "Lost grip at carry", photos: { top: [RED, 0] } });
  await expect(panel(page).getByRole("figure")).toHaveText(taken.slice(0, 1));
  renameSync(dirname(file), join(folder, "moved"));
  await expect(panel(page)).toHaveText("이 에피소드가 results/runs에 남긴 것이 없습니다. 방금 끝났다면 곧 나옵니다.");
  await expect(last).toHaveText("1. aaaaaaaa · 성공"); // all that is left is the log
  leave(folder, "b", "PASS");
  renameSync(join(folder, "moved"), dirname(file));
  await expect(panel(page).getByRole("figure")).toHaveText(taken.slice(0, 1));
});

test("a record that another program holds is broken only while that goes on for long", async ({ serve, folder }) => {
  writeFileSync(join(folder, "events.jsonl"), good("a"));
  const id = leave(folder, "a", "PASS"), read = fs.readFileSync, told = [];
  let held = 0;
  fs.readFileSync = (path, ...rest) => {
    if (held && String(path).endsWith("episode.json")) { held--; throw Object.assign(new Error("in use"), { code: "EBUSY" }); }
    return read(path, ...rest);
  };
  syncBuiltinESMExports();
  try {
    const all = heard(await serve(0), 10_000);
    for (let i = 0; i < 7; i++) {
      await new Promise((done) => setTimeout(done, 700));
      held = 1;
      leave(folder, "a", "ERROR", { reason: `disk ${i}` });
    }
    await new Promise((done) => setTimeout(done, 700));
    held = 8; // times that the server looks, and it looks five times a second
    leave(folder, "a", "STOP", { reason: "the last one" });
    for (const { ended } of await all) if (ended?.[id]) told.push(`${ended[id].status} ${ended[id].reason}`.trim());
    expect(told).toEqual(["PASS", ..."0123456".split("").map((i) => `ERROR disk ${i}`), "BROKEN EBUSY", "STOP the last one"]);
  } finally {
    fs.readFileSync = read;
    syncBuiltinESMExports();
  }
});

test("a connection that comes back tells anew how the runs have ended", async ({ page, serve, folder }) => {
  writeFileSync(join(folder, "events.jsonl"), good("a") + good("b"));
  const id = leave(folder, "a", "ERROR", { reason: "disk full", photos: { top: [RED, 0] } }), port = await serve(0), options = page.getByRole("combobox", { name: "에피소드" }).locator("option");
  leave(folder, "b", "ERROR", { reason: "disk full" });
  await page.goto(`http://127.0.0.1:${port}/log.html#now/aaaaaaaa`);
  await expect(options).toHaveText(["모두", "1. aaaaaaaa · 오류 · disk full", "2. bbbbbbbb · 오류 · disk full"]);
  await expect(page.locator(".xterm-rows")).toContainText("판정"); // the terminal has been loaded, and nobody asks for its script any more
  await expect(panel(page).getByRole("figure")).toHaveCount(1);
  const own = join(dirname(folder), "results/runs", id), away = join(folder, "moved"), lost = page.getByText("개발 서버와 끊겼습니다.");
  // Only the connection breaks off, and somebody moves a run away before it is there again.
  serve.cut();
  await expect(lost).toBeVisible();
  renameSync(own, away);
  await expect(options).toHaveText(["모두", "1. aaaaaaaa · 성공", "2. bbbbbbbb · 오류 · disk full"]);
  await expect(panel(page)).toHaveText("이 에피소드가 results/runs에 남긴 것이 없습니다. 방금 끝났다면 곧 나옵니다.");
  // The server starts again, and the run is back.
  await serve.stop();
  await expect(lost).toBeVisible();
  renameSync(away, own);
  await serve(port);
  await expect(options).toHaveText(["모두", "1. aaaaaaaa · 오류 · disk full", "2. bbbbbbbb · 오류 · disk full"]);
  await expect(panel(page).getByRole("figure")).toHaveCount(1);
});

// Nobody may ask about the runs any more, until the function is called that comes back.
function forbid() {
  const names = ["readdirSync", "readFileSync", "realpathSync", "statSync"], own = Object.fromEntries(names.map((name) => [name, fs[name]]));
  for (const name of names) {
    fs[name] = (path, ...rest) => {
      if (String(path).includes("results")) throw Object.assign(new Error("nobody may ask"), { code: "EACCES" });
      return own[name](path, ...rest);
    };
  }
  syncBuiltinESMExports();
  return () => { Object.assign(fs, own); syncBuiltinESMExports(); };
}

test("a log comes whatever happens to the runs beside it", async ({ serve, folder }) => {
  writeFileSync(join(folder, "events.jsonl"), good("a"));
  leave(folder, "a", "PASS");
  const allow = forbid();
  try {
    expect(await heard(await serve(0), 1000)).toEqual([{ start: true, lines: good("a").trimEnd().split("\n") }]);
  } finally { allow(); }
});

test("what is known of the runs stays while nobody may ask about them", async ({ serve, folder }) => {
  writeFileSync(join(folder, "events.jsonl"), good("a"));
  const id = leave(folder, "a", "PASS"), all = heard(await serve(0), 2500), wait = () => new Promise((done) => setTimeout(done, 700));
  await wait();
  const allow = forbid();
  try { await wait(); } finally { allow(); }
  expect((await all).flatMap(({ ended }) => (ended ? [Object.entries(ended).map(([name, own]) => [name, own?.status])] : []))).toEqual([[[id, "PASS"]]]);
});

test("a run without a verdict has lost nothing", async ({ page, serve, folder }) => {
  const why = "missing_samples", open = (sign) => of(sign, 0, "SELECT", "selected", { seq: 1 }) + of(sign, 0.5, "carry", "started", { seq: 2 }) + of(sign, 1, "FINISH", "judged", { seq: 3, outcome: "indeterminate", reason: why, safety: "unknown" });
  writeFileSync(join(folder, "events.jsonl"), open("a") + open("c"));
  leave(folder, "a", "ERROR", { reason: why, photos: { top: [RED, 0] } }); // the robot repeats the reason of the judge
  // The log has the short reason of an error, and the record has all of it.
  appendFileSync(join(folder, "events.jsonl"), of("b", 0.5, "carry", "started", { seq: 1 }) + of("b", 1, "FINISH", "error", { seq: 2, reason: "result_write_failed" }));
  leave(folder, "b", "ERROR", { reason: "Could not record result: [Errno 28] No space left on device" });
  leave(folder, "c", "ERROR", { reason: "Interrupted" }); // but here the record tells of something else
  await page.goto(`http://127.0.0.1:${await serve(0)}/log.html#now/aaaaaaaa`);
  await expect(panel(page).getByRole("figure")).toHaveCount(1);
  await expect(page.getByRole("combobox", { name: "에피소드" }).locator("option")).toHaveText(["모두", `1. aaaaaaaa · 판정 불가 · ${why}`, "2. cccccccc · 오류 · Interrupted", "3. bbbbbbbb · 오류 · result_write_failed"]);
  const trouble = page.getByRole("region", { name: "문제가 난 곳" });
  await expect(trouble).not.toContainText("저장하지 못했습니다");
  await expect(trouble.getByRole("link", { name: "할 일" })).toHaveAttribute("href", /runbook\.md#실행이-안-될-때$/);
  await choose(page, "b");
  await expect(trouble).toContainText("result_write_failed");
  await expect(trouble).not.toContainText("저장하지 못했습니다");
});

test("the log stays whatever happens to the photographs and poses", async ({ page, serve, folder }) => {
  // The judge names a stage, and the line that tells of its start was lost.
  const own = of("a", 0, "SELECT", "selected", { seq: 1 }) + of("a", 1, "FINISH", "judged", { seq: 3, outcome: "failure", reason: "Box fell off the desk", fault_stage: "carry", safety: "clear" });
  writeFileSync(join(folder, "events.jsonl"), own + good("b"));
  leave(folder, "a", "STOP", { reason: "Box fell off the desk", files: await recorded() });
  await page.goto(`http://127.0.0.1:${await serve(0)}/log.html#now`);
  await expect(page.locator(".troubled button")).toHaveText(["1번 · 운반"]);
  await expect(page.locator(".xterm-rows")).toContainText("Box fell off the desk"); // the terminal has been loaded
  await serve.stop();
  await expect(page.getByText("개발 서버와 끊겼습니다. 다시 켜지면 이어집니다.")).toBeVisible();
  await choose(page, "a"); // now the page asks for the script that shows them, and nobody answers
  await expect(page.getByText("사진과 자세를 불러오지 못했습니다. 새로 고침을 눌러 다시 시도해 주세요.")).toBeVisible();
  await expect(page.getByRole("region", { name: "문제가 난 곳" })).toContainText("운반(carry) 단계입니다. 마친 단계는 기록에 없습니다.");
  await expect(page.locator(".xterm-rows")).toContainText("Box fell off the desk");
  await page.goto(`http://127.0.0.1:${await serve(0)}/log.html#now/aaaaaaaa`);
  await expect(panel(page).getByRole("button", { name: "처음" })).toBeVisible();
  await expect(panel(page).getByText(told(0, "수납장 선택", 0))).toBeVisible();
});

test("a record that cannot be used leaves the page without photographs", async ({ page, serve, folder }) => {
  writeFileSync(join(folder, "events.jsonl"), "abcdef0".split("").map(good).join(""));
  const other = { path: `${idOf("a")}/top.png`, captured_at: at, sim_time_s: 0 }, file = (sign) => join(dirname(folder), "results/runs", idOf(sign), "episode.json");
  leave(folder, "a", "PASS", { photos: { top: [RED, 0] } });
  for (const sign of ["b", "c"]) leave(folder, sign, "PASS", { photos: { top: [RED, 0] } });
  leave(folder, "d", "PASS", { photos: { top: [BLUE, 0], settled: [GREEN, 8] } });
  for (const sign of ["e", "f"]) leave(folder, sign, "PASS", { photos: { top: [RED, 0] } });
  rmSync(join(dirname(folder), "results/runs", idOf("f"), "top.png"));
  const port = await serve(0);
  await page.goto(`http://127.0.0.1:${port}/log.html#now/aaaaaaaa`);
  await expect(panel(page).getByRole("figure")).toHaveCount(1);
  // They change after the server has read how the runs ended.
  writeFileSync(file("b"), '{"episode_id": "b');
  writeFileSync(file("c"), readFileSync(file("a")));
  // Whatever else stands beside the path of its own photograph, it stays this one.
  leave(folder, "0", "PASS", { photos: { top: [RED, undefined] } });
  writeFileSync(file("d"), JSON.stringify({ episode_id: idOf("d"), status: "PASS", photos: { top: other, settled: { ...other, path: `${idOf("d")}/settled.png`, id: idOf("a"), name: "top", saved: 1 }, "../secret": other } }));
  rmSync(file("e"));
  for (const [sign, why] of [["b", /JSON/], ["0", "찍은 때가 적혀 있지 않은 사진"], ["c", "다른 에피소드의 기록"]]) {
    await choose(page, sign);
    await expect(panel(page).getByRole("alert")).toHaveText(/^사진과 자세를 읽지 못했습니다\(.+\)\.$/);
    await expect(panel(page)).toContainText(why);
    await expect(panel(page).locator("img, canvas")).toHaveCount(0);
  }
  await expect(page.getByRole("combobox", { name: "에피소드" }).locator("option").nth(3)).toHaveText("3. cccccccc · 오류 · episode.json을 읽지 못함(다른 에피소드의 기록)");
  await expect(page.getByRole("region", { name: "문제가 난 곳" }).locator("p")).toHaveText(["문제가 난 곳 로봇이 끝낸 뒤 결과를 저장할 때입니다. 로그에 남은 결과는 ‘성공’입니다.", "episode.json을 읽지 못함(다른 에피소드의 기록) 할 일"]);
  await choose(page, "e"); // it lost its record, but not its photograph
  await expect(panel(page)).toContainText("기록(episode.json)이 없습니다.");
  await expect(panel(page).getByRole("figure")).toHaveText(/^집기 전, 위에서.*에 저장함$/);
  await choose(page, "d"); // the photograph of another run is left out
  await expect(panel(page).getByRole("figure")).toHaveText(["놓은 뒤, 비스듬히시뮬레이션 0.000초 · 12월 30일 13:05:06에 찍음"]);
  expect(await colours(page)).toEqual([GREEN]);
  await choose(page, "f");
  await expect(panel(page).getByRole("figure")).toHaveText("사진을 읽지 못했습니다.집기 전, 위에서시뮬레이션 0.000초 · 12월 30일 13:05:06에 찍음");
});

// The box goes up with the arm. Every part is where MuJoCo puts it. The run ends after one second.
const boxAt = (t) => [0.05 + 0.2 * t, 0.15 - 0.3 * t, 0.42 + 0.1 * t], topOf = (t) => boxAt(t).with(2, 0.44 + 0.1 * t);
const TURN = Math.PI / 6; // the box, to the left as seen from above
// wrong: the number of a pose that is changed, as in the record of another model. wait: seconds before it carries.
// thing: another red one in the place of the box, which is grey then, and what it needs.
async function recorded({ wrong, change, last = 20, wait = 0, thing, assets = "" } = {}) {
  const mj = await mujoco, files = new mj.MjVFS();
  files.addBuffer("paper.png", new Uint8Array(PAPER));
  const own = thing ? ARM.replace("1 0 0 1", ".5 .5 .5 1").replace("<worldbody>", `<asset>${assets}</asset><worldbody>${thing}`) : ARM;
  const model = mj.MjModel.from_xml_string(own, files), data = new mj.MjData(model);
  const box = mj.mj_name2id(model, mj.mjtObj.mjOBJ_GEOM.value, "box");
  mj.mj_saveModel(model, "arm.mjb", null);
  const frames = Array.from({ length: last + 1 }, (_, i) => {
    const at = i / 20, t = at < 0.5 ? at : at + wait, qpos = [at / 10, ...boxAt(at), Math.cos(TURN / 2), 0, 0, Math.sin(TURN / 2)];
    data.qpos.set(qpos);
    mj.mj_forward(model, data);
    const pose = { t, stage: t < 0.5 ? "SELECT" : "carry", jaws: t < 0.5 ? 0 : 2, qpos, box: [...data.geom_xpos.subarray(3 * box, 3 * box + 3)], tip: [...data.site_xpos] };
    if (i === wrong) change(pose);
    return JSON.stringify(pose);
  });
  for (const one of [data, model, files]) one.delete();
  return { "model.mjb": mj.FS.readFile("arm.mjb"), "frames.jsonl": `${frames.join("\n")}\n` };
}
// A paper that is red in its first corner, where a line of text would begin.
const PAPER = picture(Array.from({ length: 8 }, (_, line) => Array.from({ length: 8 }, (_, i) => (line < 4 && i < 4 ? [255, 0, 0] : [230, 230, 230]))));
const told = (t, stage, jaws) => `${t.toFixed(3)}초, ${stage} 단계. 상자에 닿은 턱 ${jaws}개`;
const drawing = (page) => panel(page).getByRole("img", { name: /^3D로 그린 로봇과 책상\. / });
const redIn = (page) => redOf(page, drawing(page));

test("the poses of a run are drawn where MuJoCo has them, at every time and from every side", async ({ page, serve, folder }) => {
  writeFileSync(join(folder, "events.jsonl"), good("a"));
  leave(folder, "a", "PASS", { photos: { top: [BLUE, 0] }, files: await recorded() });
  const port = await serve(0), left = panel(page), time = left.getByRole("slider", { name: "시각" });
  await page.goto(`http://127.0.0.1:${port}/log.html#now/aaaaaaaa`);
  await expect(left.getByText(told(0, "수납장 선택", 0))).toBeVisible();
  await expect(left.getByRole("figure")).toHaveCount(1); // the photograph is still there
  await left.getByRole("combobox", { name: "보는 곳" }).selectOption("위에서");
  for (const [index, words] of [[0, told(0, "수납장 선택", 0)], [10, told(0.5, "운반", 2)], [20, told(1, "운반", 2)]]) {
    await time.fill(String(index));
    await expect(time).toHaveAttribute("aria-valuetext", words);
    await expect(drawing(page)).toHaveAccessibleName(`3D로 그린 로봇과 책상. ${words}`);
    const red = await redIn(page), [x, y] = seenFrom(EYES.위에서, topOf(index / 20), red);
    expect(red.count).toBeGreaterThan(300);
    expect(Math.hypot(red.x - x, red.y - y), words).toBeLessThan(8); // some of its sides are in sight as well
    expect(Math.abs(red.turned - TURN), words).toBeLessThan(0.15);
  }
  for (const [name, eye] of Object.entries(EYES).toReversed()) {
    await left.getByRole("combobox", { name: "보는 곳" }).selectOption(name);
    await expect.poll(async () => { const red = await redIn(page), [x, y] = seenFrom(eye, topOf(1), red); return Math.hypot(red.x - x, red.y - y); }, name).toBeLessThan(20); // more of its sides
  }
  await time.press("ArrowLeft"); // one pose back
  await expect(left.getByText(told(0.95, "운반", 2))).toBeVisible();
  // The handle beside it takes nothing of its end, where somebody finds the last pose.
  expect(await time.evaluate((one) => { const { right, top, height } = one.getBoundingClientRect(); return document.elementFromPoint(right - 2, top + height / 2) === one; })).toBe(true);
  // A mouse turns it, and the poses stay.
  const { x, y, width, height } = await drawing(page).boundingBox(), before = await redIn(page);
  await page.mouse.move(x + width / 2, y + height / 2);
  await page.mouse.down();
  await page.mouse.move(x + width / 2 + 120, y + height / 2, { steps: 5 });
  await page.mouse.up();
  expect(Math.abs((await redIn(page)).x - before.x)).toBeGreaterThan(20);
  await expect(left.getByText(told(0.95, "운반", 2))).toBeVisible();
});

test("every kind of shape is drawn as MuJoCo draws it", async ({ page, serve, folder }) => {
  // MuJoCo's own renderer has shown the same model with every one of them. The first number is what is red, in m² as
  // seen from above, then its middle, and at last how its longer side is turned.
  const other = '<mesh name="other" vertex="0 0 0 .3 0 0 0 .3 0 0 0 .3"/>', red = 'rgba="1 0 0 1"', green = '<material name="own" rgba="0 .8 0 1"/>', box = (more) => `<geom type="box" size=".05 .03 .01" pos=".25 -.15 .41" ${more}/>`;
  const kinds = {
    a: [`<geom type="mesh" mesh="wedge" pos=".1 -.2 .4" ${red}/>`, `${other}<mesh name="wedge" vertex="0 0 0 .15 0 0 0 .05 0 0 0 .01"/>`, 0.00375, [0.15, -0.183, 0.403], -0.15],
    b: ['<geom type="box" size=".06 .06 .001" pos=".25 .15 .401" euler="0 0 90" material="paper"/>', '<texture name="paper" type="2d" file="paper.png"/><material name="paper" texture="paper"/>', 0.0036, [0.22, 0.12, 0.402]], // the corner in which its print begins
    c: [`<geom type="cylinder" size=".02 .06" pos=".25 -.15 .42" euler="90 0 0" ${red}/>`, "", 0.0048, [0.25, -0.15, 0.43], Math.PI / 2],
    d: [box('material="own"'), green.replace("0 .8 0 1", "1 0 0 1"), 0.006, [0.25, -0.15, 0.42], 0],
    e: [box(`material="own" ${red}`), green, 0.006, [0.25, -0.15, 0.42], 0], // its own colour comes first
    f: [box('material="own" rgba="0 .8 0 1"'), green.replace("0 .8 0 1", "1 0 0 1"), 0],
    1: [box('rgba="1 0 0 0"'), "", 0], // nobody can see it
    2: [box(`group="3" ${red}`), "", 0], // it is there for the contacts only
  };
  writeFileSync(join(folder, "events.jsonl"), Object.keys(kinds).map(good).join(""));
  for (const [sign, [thing, assets]] of Object.entries(kinds)) leave(folder, sign, "PASS", { files: await recorded({ thing, assets }) });
  await page.goto(`http://127.0.0.1:${await serve(0)}/log.html#now`);
  for (const [sign, [, , size, place, turned]] of Object.entries(kinds)) {
    await choose(page, sign);
    await panel(page).getByRole("combobox", { name: "보는 곳" }).selectOption("위에서");
    const seen = await redIn(page);
    if (!size) { expect(seen.count, sign).toBe(0); continue; }
    const [x, y] = seenFrom(EYES.위에서, place, seen), metre = seen.height / 2 / Math.tan(Math.PI / 9) / (EYES.위에서[2] - place[2]);
    expect(Math.hypot(seen.x - x, seen.y - y), sign).toBeLessThan(8);
    expect(seen.count / metre ** 2 / size, sign).toBeGreaterThan(0.8);
    expect(seen.count / metre ** 2 / size, sign).toBeLessThan(1.25);
    if (turned !== undefined) expect(Math.abs(Math.sin(seen.turned - turned)), sign).toBeLessThan(0.1);
  }
});

test("the first picture has every part in its place, and one comes back after the graphics driver", async ({ page, serve, folder }) => {
  await page.addInitScript(() => { // what the page has drawn when it draws a shape for the first time
    const own = WebGL2RenderingContext.prototype, { drawElements } = own;
    own.drawElements = function (...rest) {
      own.drawElements = drawElements;
      queueMicrotask(() => {
        const { drawingBufferWidth: width, drawingBufferHeight: height } = this, rgb = new Uint8Array(4 * width * height), all = [];
        this.readPixels(0, 0, width, height, this.RGBA, this.UNSIGNED_BYTE, rgb);
        for (let i = 0; i < rgb.length; i += 4) if (rgb[i] > 110 && rgb[i + 1] < 70 && rgb[i + 2] < 70) all.push([(i / 4) % width, height - 1 - Math.floor(i / 4 / width)]);
        window.first = { width, height, all };
      });
      return drawElements.apply(this, rest);
    };
  });
  writeFileSync(join(folder, "events.jsonl"), good("a"));
  leave(folder, "a", "PASS", { files: await recorded() });
  await page.goto(`http://127.0.0.1:${await serve(0)}/log.html#now/aaaaaaaa`);
  await expect(panel(page).getByText(told(0, "수납장 선택", 0))).toBeVisible();
  const { all, ...size } = await page.evaluate(() => window.first), mean = (i) => all.reduce((sum, one) => sum + one[i], 0) / all.length, [x, y] = seenFrom(EYES.비스듬히, topOf(0), size);
  expect(all.length).toBeGreaterThan(300);
  expect(Math.hypot(mean(0) - x, mean(1) - y)).toBeLessThan(20);
  // A computer that wakes up, or a new driver: the browser takes the drawing away and gives an empty one back.
  await drawing(page).evaluate(async (canvas) => {
    const lose = canvas.getContext("webgl2").getExtension("WEBGL_lose_context"), happens = (what) => new Promise((done) => canvas.addEventListener(what, () => setTimeout(done), { once: true }));
    const [lost, back] = [happens("webglcontextlost"), happens("webglcontextrestored")];
    lose.loseContext();
    await lost;
    lose.restoreContext();
    await back;
  });
  await expect.poll(async () => (await redIn(page)).count).toBeGreaterThan(300);
});

test("the poses of a changed record are read again", async ({ page, serve, folder }) => {
  const time = panel(page).getByRole("slider", { name: "시각" });
  writeFileSync(join(folder, "events.jsonl"), good("a"));
  leave(folder, "a", "PASS", { files: await recorded() });
  await page.goto(`http://127.0.0.1:${await serve(0)}/log.html#now/aaaaaaaa`);
  await expect(time).toHaveAttribute("max", "20");
  leave(folder, "a", "PASS", { files: await recorded({ last: 12 }) });
  await expect(time).toHaveAttribute("max", "12");
});

test("a run plays as fast as the robot was, and begins where something went wrong", async ({ page, serve, folder }) => {
  const lost = of("a", 0, "SELECT", "selected", { seq: 1 }) + of("a", 0.5, "carry", "started", { seq: 2 }) + of("a", 0.62, "carry", "stopped", { seq: 3, reason: "Lost grip at carry" }) + of("a", 0.62, "FINISH", "judged", { seq: 4, outcome: "failure", reason: "Lost grip at carry", safety: "clear" });
  const judged = of("c", 0, "SELECT", "selected", { seq: 1 }) + of("c", 0.5, "carry", "started", { seq: 2 }) + of("c", 1, "settle", "started", { seq: 3 }) + of("c", 1, "FINISH", "judged", { seq: 4, outcome: "failure", reason: "Box fell off the desk", fault_stage: "carry", safety: "clear", fallen: ["box"] });
  writeFileSync(join(folder, "events.jsonl"), lost + judged + good("b") + good("d"));
  const files = await recorded();
  leave(folder, "d", "PASS", { files: await recorded({ wait: 60 }) });
  leave(folder, "a", "STOP", { reason: "Lost grip at carry", files });
  leave(folder, "b", "PASS", { files });
  leave(folder, "c", "STOP", { reason: "Box fell off the desk", files });
  const port = await serve(0), left = panel(page), button = (name) => left.getByRole("button", { name, exact: true });
  await page.goto(`http://127.0.0.1:${port}/log.html#now/aaaaaaaa`);
  await expect(left.getByText(told(0.6, "운반", 2))).toBeVisible(); // the last pose until 0.62 s
  await button("재생").click();
  await expect(button("멈춤")).toBeVisible();
  await expect(left.getByText(told(1, "운반", 2))).toBeVisible();
  await expect(button("재생")).toBeVisible(); // it has come to the end
  await button("문제가 난 때").click();
  await expect(left.getByText(told(0.6, "운반", 2))).toBeVisible();

  await choose(page, "c"); // only the judge saw this one, so the log knows no more than the stage
  await expect(page.getByRole("region", { name: "문제가 난 곳" })).toContainText("0.500–1.000초 사이, 운반(carry) 단계입니다.");
  await expect(left.getByText(told(0.5, "운반", 2))).toBeVisible();
  await expect(button("그 단계의 처음")).toBeVisible();

  await choose(page, "b");
  await expect(left.getByText(told(0, "수납장 선택", 0))).toBeVisible();
  await expect(button("처음")).toBeVisible();
  // Every time that the page shows, and when it did so. The clock begins with the press of the button.
  await left.locator(".poses").evaluate((view) => {
    const line = view.querySelector("p"), seen = [];
    let begun;
    view.addEventListener("click", () => { begun ??= performance.now(); }, true);
    new MutationObserver(() => seen.push([parseFloat(line.textContent), (performance.now() - begun) / 1000])).observe(line, { characterData: true, childList: true, subtree: true });
    window.seen = seen;
  });
  await button("재생").click();
  await expect(left.getByText(told(1, "운반", 2))).toBeVisible();
  const seen = await page.evaluate(() => window.seen);
  expect(seen.at(-1)[0]).toBe(1);
  for (const [t, passed] of seen) { // a slow computer shows a pose late, but never too early
    expect(passed).toBeGreaterThan(t - 0.05);
    expect(passed).toBeLessThan(t + 0.6);
  }
  await button("재생").click(); // from the beginning again, and it can be held
  await expect(left.getByText(/^0\.[1-9]\d\d초/)).toBeVisible();
  await button("멈춤").click();
  const held = await left.locator(".poses > p").textContent();
  await page.waitForTimeout(300);
  await expect(left.locator(".poses > p")).toHaveText(held);
  await choose(page, "d"); // this one has stood still for a minute before
  await left.getByRole("slider", { name: "시각" }).fill("16");
  const shown = await left.locator(".poses > p").evaluate((line) => {
    const words = [line.textContent];
    new MutationObserver(() => words.push(line.textContent)).observe(line, { characterData: true, childList: true, subtree: true });
    window.words = words;
    return words[0];
  });
  expect(shown).toBe(told(60.8, "운반", 2));
  await button("재생").click(); // and it goes on from there, at once
  await expect(left.getByText(told(61, "운반", 2))).toBeVisible();
  const times = await page.evaluate(() => window.words.map(parseFloat));
  expect(Math.min(...times)).toBe(60.8);
});

test("poses that do not belong to the model are not shown", async ({ page, serve, folder }) => {
  // Whichever of the two is wrong, and by 2 micrometres already. Half of one is no reason. Nobody has to look at
  // that pose: a run that plays leaves some of them out.
  const moved = (what, i, by) => (pose) => { pose[what][i] += by; };
  const kinds = {
    a: moved("box", 0, 0.001), b: moved("tip", 0, 2e-6), c: moved("box", 2, 2e-6), d: moved("tip", 1, 5e-7),
    e: (pose) => { pose.box = []; }, f: (pose) => { pose.tip.pop(); }, 1: (pose) => { delete pose.box; }, // nothing to compare
    2: (pose) => { pose.qpos.length = 4; }, // the box would keep the way in which it was turned before
    3: (pose) => { delete pose.t; }, 4: (pose) => { pose.t = 0.1; }, // before the one before it
  };
  await page.addInitScript(() => { // to see whether a drawing that nobody needs is given back
    const own = HTMLCanvasElement.prototype.getContext;
    window.drawings = new Set();
    HTMLCanvasElement.prototype.getContext = function (kind, ...rest) { const got = own.call(this, kind, ...rest); if (kind.startsWith("webgl") && got && this.isConnected) window.drawings.add(got); return got; };
  });
  writeFileSync(join(folder, "events.jsonl"), Object.keys(kinds).map(good).join(""));
  for (const [sign, change] of Object.entries(kinds)) leave(folder, sign, "PASS", { files: await recorded({ wrong: 4, change }) });
  await page.goto(`http://127.0.0.1:${await serve(0)}/log.html#now`);
  for (const sign of Object.keys(kinds)) {
    await choose(page, sign);
    if (sign === "d") await expect(panel(page).getByText(told(0, "수납장 선택", 0))).toBeVisible();
    else await expect(panel(page).getByRole("alert"), sign).toHaveText(`자세를 그리지 못했습니다(${"34".includes(sign) ? "5번째 자세의 시각이 틀림" : "0.2초의 자세가 모델과 맞지 않음"}).`);
    await expect(panel(page).locator("canvas")).toHaveCount(sign === "d" ? 1 : 0);
    const open = await page.evaluate(() => [...window.drawings].filter((one) => !one.isContextLost()).length);
    expect(open, sign).toBe(sign === "d" ? 1 : 0);
  }
});

test("the poses begin where the log says by the time they are there", async ({ page, serve, folder }) => {
  const file = join(folder, "events.jsonl"), left = panel(page);
  writeFileSync(file, of("a", 0, "SELECT", "selected", { seq: 1 }) + of("a", 1, "FINISH", "judged", { seq: 3, outcome: "failure", reason: "Box fell off the desk", fault_stage: "carry", safety: "clear" }));
  leave(folder, "a", "STOP", { reason: "Box fell off the desk", files: await recorded() });
  let go;
  const held = new Promise((done) => { go = done; });
  await page.route("**/frames.jsonl", async (route) => { await held; await route.continue(); });
  await page.goto(`http://127.0.0.1:${await serve(0)}/log.html#now/aaaaaaaa`);
  await expect(left.getByRole("button", { name: "처음" })).toBeVisible(); // nobody knows when the stage began
  appendFileSync(file, of("a", 0.5, "carry", "started", { seq: 2 })); // the line comes late
  await expect(left.getByRole("button", { name: "그 단계의 처음" })).toBeVisible();
  go();
  await expect(left.getByText(told(0.5, "운반", 2))).toBeVisible();
});

test("a recording is drawn only as the robot stored it", async ({ page, serve, folder }) => {
  // The reason of a failure would stand beside the pose of another moment.
  const files = await recorded(), lines = files["frames.jsonl"].split("\n"), poses = (lines) => ({ "frames.jsonl": lines.join("\n") });
  const other = { ...await recorded({ last: 19 }), "summary.json": summaryOf("f") }, is = (name) => `${name} 파일이 저장한 그대로가 아님`, no = (name) => `${name} 파일이 없어서 자세를 그리지 않습니다. 에피소드를 다시 기록해 주세요.`;
  const damaged = {
    a: [poses(lines.toSpliced(7, 1)), is("frames.jsonl")], // one is lost
    b: [poses(lines.toSpliced(-2, 1)), is("frames.jsonl")], // the last one is
    c: [{ "frames.jsonl": files["frames.jsonl"].slice(0, -9) }, is("frames.jsonl")], // it broke off
    d: [{ "model.mjb": files["model.mjb"].slice(0, 900) }, is("model.mjb")],
    e: [{ ...other, "recording.json": proofOf("f", other) }, "recording.json은 다른 에피소드의 것"],
    f: [{ "recording.json": "{" }, /JSON/],
    1: [{ "recording.json": undefined }, no("recording.json")], // from before the robot wrote one
    2: [{ "model.mjb": undefined }, no("model.mjb")],
    3: [{ "frames.jsonl": undefined }, no("frames.jsonl")],
    4: [{ "summary.json": undefined }, no("summary.json")],
    5: [{ "summary.json": summaryOf("5").replace("success", "failure") }, is("summary.json")],
    6: [{ ...other, "recording.json": proofOf("6", other) }, "summary.json은 다른 에피소드의 것"], // somebody changed the ID
    7: [{ "model.mjb": undefined, "frames.jsonl": undefined, "recording.json": undefined }, "자세를 저장하지 않은 에피소드입니다."],
  };
  const absent = "12347"; // the page asks for no part that is not there
  writeFileSync(join(folder, "events.jsonl"), [...Object.keys(damaged), "0"].map(good).join(""));
  for (const [sign, [change]] of Object.entries(damaged)) {
    const id = leave(folder, sign, "PASS", { photos: { top: [RED, 0] }, files });
    for (const [name, data] of Object.entries(change)) {
      const file = join(dirname(folder), "results/runs", id, name);
      if (data === undefined) rmSync(file); else writeFileSync(file, data);
    }
  }
  leave(folder, "0", "PASS", { files });
  const left = panel(page), alert = left.getByRole("alert");
  await page.goto(`http://127.0.0.1:${await serve(0)}/log.html#now`);
  for (const [sign, [, why]] of Object.entries(damaged)) {
    await choose(page, sign);
    await expect(left, sign).toContainText(why);
    await expect(alert).toHaveCount(absent.includes(sign) ? 0 : 1);
    if (!absent.includes(sign)) await expect(alert).toHaveText(/^자세를 그리지 못했습니다\(.+\)\.$/);
    await expect(left.locator("canvas")).toHaveCount(0);
    await expect(left.getByRole("figure")).toHaveCount(1); // its photograph is still there
  }
  await choose(page, "0"); // and the page goes on
  await expect(left.getByText(told(0, "수납장 선택", 0))).toBeVisible();
});

test("a person reads in Korean what the code tells in English", () => {
  const told = ["plugins.js", "src/log/run.jsx", "src/log/poses.jsx"].flatMap((file) => {
    const code = readFileSync(new URL(`../${file}`, import.meta.url), "utf8").split("\nfunction tail(").at(-1); // what comes before is for the build
    return [...code.matchAll(/(?:Error\(|setFault\(|NONE = )(["`])((?:(?!\1).)+)\1/g)].map(([, , words]) => words.replace(/\$\{.+?\}/g, "7"));
  }).filter((words) => words !== "7 7"); // a file and the number that a server answers
  expect(told.length).toBeGreaterThan(6);
  for (const words of told) {
    expect(words).toMatch(/^[ -~]+$/);
    expect(said(words), words).toMatch(/^[^A-Za-z]*(episode\.json)?[^A-Za-z]+$/);
  }
  expect(said("Lost grip at carry")).toBe("Lost grip at carry"); // the robot says so
});

test("many runs can be opened one after another", async ({ page, serve, folder }) => {
  // A browser keeps only 16 drawings at once. Then it takes the oldest one away.
  const messages = [];
  page.on("console", (message) => messages.push(message.text()));
  writeFileSync(join(folder, "events.jsonl"), good("a") + good("b"));
  const files = await recorded();
  for (const sign of ["a", "b"]) leave(folder, sign, "PASS", { files });
  const port = await serve(0), left = panel(page);
  await page.goto(`http://127.0.0.1:${port}/log.html#now/aaaaaaaa`);
  for (let i = 0; i < 20; i++) {
    await choose(page, "ba"[i % 2]);
    await expect(left.getByRole("slider", { name: "시각" })).toBeEnabled();
  }
  expect((await redIn(page)).count).toBeGreaterThan(300);
  expect(messages.filter((text) => /too many|context lost/i.test(text))).toEqual([]);
  // What listens to the keys of the page holds its drawing, with the model in it.
  const tools = await page.context().newCDPSession(page), { result: { objectId } } = await tools.send("Runtime.evaluate", { expression: "document" });
  const { listeners } = await tools.send("DOMDebugger.getEventListeners", { objectId });
  expect(listeners.filter(({ type }) => type === "keydown")).toHaveLength(1);
});

test("photographs and poses fit on a phone, and a finger can still scroll", async ({ browser, serve, folder }) => {
  // A log that is longer than a window. What went wrong and an episode to choose stand above it.
  const long = Array.from({ length: 60 }, (_, i) => of("a", i / 60, "carry", "started", { seq: i + 1 })).join("");
  writeFileSync(join(folder, "events.jsonl"), long + of("a", 1, "carry", "stopped", { seq: 61, reason: "Lost grip at carry" }));
  leave(folder, "a", "PASS", { photos: { top: [RED, 0], settled: [GREEN, 1] }, files: await recorded() });
  const port = await serve(0), context = await browser.newContext({ ...devices["Pixel 7"], locale: "ko-KR" }), page = await context.newPage();
  await page.goto(`http://127.0.0.1:${port}/log.html#now/aaaaaaaa`);
  await expect(panel(page).getByText("상자에 닿은 턱")).toBeVisible();
  const { wide, touch } = await page.evaluate(() => ({ wide: document.documentElement.scrollWidth, touch: getComputedStyle(document.querySelector("canvas")).touchAction }));
  const phone = devices["Pixel 7"].viewport.width; // innerWidth would grow with a page that is too wide
  expect(wide).toBe(phone);
  expect(touch).toBe("pan-y");
  const { width } = await drawing(page).boundingBox();
  expect(width).toBeGreaterThan(300);
  expect(width).toBeLessThan(phone);
  // Only the page scrolls, so the terminal shows its last line, also beside the poses on a tablet.
  for (const viewport of [devices["Pixel 7"].viewport, { width: 1180, height: 820 }]) {
    await page.setViewportSize(viewport);
    await expect.poll(() => page.evaluate(() => {
      const last = [...document.querySelectorAll(".xterm-rows > div")].findLast((one) => one.textContent.trim());
      return last.textContent.includes("Lost grip") && last.getBoundingClientRect().bottom <= document.querySelector(".screen").getBoundingClientRect().bottom;
    })).toBe(true);
  }
  await context.close();
});

test("the server gives nothing but what a run left for a page", async ({ serve, folder }) => {
  const id = leave(folder, "a", "PASS", { photos: { top: [RED, 0] }, files: { "run_200.csv": "secret", "secret.png": "secret", "frames.jsonl": "{}\n", "model.mjb": "model" } });
  mkdirSync(join(dirname(folder), "results/runs", id, "settled.png")); // no file
  writeFileSync(join(folder, "events.jsonl"), good("a"));
  const port = await serve(0);
  const ask = (path, method = "GET", headers = { origin: "https://example.com" }) => new Promise((done, fail) => {
    request({ host: "127.0.0.1", port, path, method, headers }, (answer) => {
      let text = "";
      answer.on("data", (more) => { text += more; }).on("end", () => done({ code: answer.statusCode, text, headers: answer.headers }));
    }).on("error", fail).end();
  });
  const { code, text, headers } = await ask(`/runs/${id}/top.png`);
  expect([code, headers["content-type"], headers["cache-control"], headers["x-content-type-options"], headers["cross-origin-resource-policy"]]).toEqual([200, "image/png", "no-store", "nosniff", "same-origin"]);
  expect(headers["access-control-allow-origin"]).toBeUndefined();
  expect(Number(headers["content-length"])).toBe(png(...RED).length);
  expect(text.length).toBeGreaterThan(20);
  expect((await ask(`/runs/${id}/model.mjb`)).text).toBe("model");
  expect((await ask(`/runs/${id}/top.png?1`)).text).toBe(text); // another address for a picture that has changed
  expect(JSON.parse((await ask(`/runs/${id}`)).text)).toEqual({ record: readFileSync(join(dirname(folder), "results/runs", id, "episode.json"), "utf8"), recorded: true }); // no part is lost
  for (const path of [
    `/runs/${id}/run_200.csv`, `/runs/${id}/episode.json`, `/runs/${id}/secret.png`, `/runs/${id}/settled.png`, `/runs/${id}/../latest.json`, `/runs/${id}/%2e%2e/latest.json`, `/runs/${id}/run_200.csv?top.png`,
    "/runs/latest.json", "/runs/", "/runs", `/runs/${id}/`, `/runs/${id.toUpperCase()}/top.png`, `/runs/../logs/events.jsonl`,
  ]) expect([path, await ask(path)].map((one) => one.code ?? one)).toEqual([path, 404]);
  for (const method of ["POST", "PUT", "DELETE"]) expect((await ask(`/runs/${id}/top.png`, method)).code).toBe(404);
  expect((await ask(`/runs/${id}/top.png`, "GET", { host: "evil.example" })).code).toBe(403); // a name that leads to this computer
  expect(await ask(`/runs/${idOf("b")}`)).toMatchObject({ code: 404, text: "No episode.json" });
  const lost = async () => JSON.parse((await ask(`/runs/${idOf("b")}`)).text).lost;
  leave(folder, "b", "PASS", { files: { "summary.json": "{}" } }); // it made no recording
  expect(JSON.parse((await ask(`/runs/${idOf("b")}`)).text)).toMatchObject({ recorded: false });
  expect(await lost()).toBeUndefined();
  rmSync(join(dirname(folder), "results/runs", idOf("b"), "summary.json"));
  leave(folder, "b", "PASS", { files: { "frames.jsonl": "{}\n" } }); // nobody can draw them without the model
  expect(await lost()).toBe("model.mjb");
  leave(folder, "b", "PASS", { files: { "model.mjb": "model" } });
  expect(await lost()).toBe("summary.json");
  leave(folder, "b", "PASS", { files: { "summary.json": "{}" } });
  expect(await lost()).toBe("recording.json");
});

test("a file that another one replaces while it is sent comes whole", async ({ serve, folder }) => {
  test.skip(process.platform === "win32", "a file that is open cannot be replaced there");
  const id = leave(folder, "a", "PASS", { photos: { top: [RED, 0], settled: [GREEN, 8] } }), own = join(dirname(folder), "results/runs", id), top = join(own, "top.png");
  writeFileSync(join(folder, "events.jsonl"), good("a"));
  const files = [png(...RED), Buffer.concat([png(...BLUE), Buffer.alloc(100_000)])], port = await serve(0), ask = async (path = "") => (await fetch(`http://127.0.0.1:${port}/runs/${id}${path}`)).arrayBuffer();
  const names = ["statSync", "openSync", "fstatSync", "realpathSync"], before = Object.fromEntries(names.map((name) => [name, fs[name]]));
  let count = 0, gone;
  for (const name of names) {
    fs[name] = (path, ...rest) => {
      const told = before[name](path, ...rest);
      if (path === top || typeof path === "number") { // whatever the server asks about it, a moment later it is another one
        writeFileSync(join(folder, "next"), files[++count % 2]);
        renameSync(join(folder, "next"), top);
      }
      if (name === "realpathSync" && path === gone) rmSync(gone);
      return told;
    };
  }
  syncBuiltinESMExports();
  try {
    for (let i = 0; i < 4; i++) {
      const got = Buffer.from(await ask("/top.png")); // it fails if there are more or fewer bytes than were told
      expect(files.some((one) => one.equals(got))).toBe(true);
      count = i; // and the other way round
    }
    expect(count).toBeGreaterThan(0);
    rmSync(join(own, "episode.json"));
    gone = join(own, "settled.png"); // somebody takes it away while the server looks for what is left
    expect(JSON.parse(Buffer.from(await ask()).toString()).files.map(([name]) => name)).toEqual(["top"]);
  } finally {
    Object.assign(fs, before);
    syncBuiltinESMExports();
  }
});

test("a link among the runs leads to no other file", async ({ serve, folder }) => {
  test.skip(process.platform === "win32", "needs a link, and a developer's rights for one");
  const runs = join(dirname(folder), "results/runs"), away = join(folder, "away"), files = { "frames.jsonl": "{}\n", "model.mjb": "model" };
  mkdirSync(away);
  writeFileSync(join(away, "secret"), "secret");
  writeFileSync(join(away, "episode.json"), '{"status": "ERROR", "stop_reason": "secret"}');
  const own = leave(folder, "a", "PASS", { photos: { settled: [RED, 1] }, files }), whole = idOf("b"), told = leave(folder, "c", "PASS", { files });
  symlinkSync(join(away, "secret"), join(runs, own, "top.png")); // one file
  symlinkSync(join(away, "gone"), join(runs, own, "rescan_1.png")); // it leads to nothing
  symlinkSync(away, join(runs, whole)); // a whole run
  writeFileSync(join(away, "top.png"), "secret");
  rmSync(join(runs, told, "episode.json"));
  symlinkSync(join(away, "episode.json"), join(runs, told, "episode.json")); // and what a run tells of its end
  mkdirSync(join(runs, "legacy-1")); // no run
  const port = await serve(0), code = async (path) => (await fetch(`http://127.0.0.1:${port}/runs/${path}`)).status;
  expect(await code(`${own}/settled.png`)).toBe(200);
  for (const path of [`${own}/top.png`, `${own}/rescan_1.png`, `${whole}/top.png`, whole]) expect([path, await code(path)]).toEqual([path, 404]);
  expect(await (await fetch(`http://127.0.0.1:${port}/runs/${told}`)).json()).toEqual({ files: [], recorded: true }); // for a page, that run has no record
  const news = await heard(port, 1000); // it looks every 0.2 s, and tells it once
  expect(news.map(({ ended }) => ended)).toEqual([{ [own]: { status: "PASS", reason: "", stamp: expect.any(String) }, [told]: { status: "NONE", reason: "No episode.json", stamp: "" } }]);
  // The folder with all runs may be on another disk.
  renameSync(runs, join(folder, "moved"));
  symlinkSync(join(folder, "moved"), runs);
  expect(await code(`${own}/settled.png`)).toBe(200);
  expect(await code(`${own}/top.png`)).toBe(404);
});
