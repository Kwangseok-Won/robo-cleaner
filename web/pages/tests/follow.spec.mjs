// The log page while a robot runs. Only the server for development can do that.
import { execFileSync } from "node:child_process";
import fs, { appendFileSync, mkdirSync, readdirSync, readFileSync, rmSync, symlinkSync, writeFileSync } from "node:fs";
import { request } from "node:http";
import { syncBuiltinESMExports } from "node:module";
import { join } from "node:path";
import { fileURLToPath } from "node:url";
import { expect } from "@playwright/test";
import { readReasons } from "../plugins.js";
import { heard, line, many, test, words } from "./following.mjs";
import { root } from "./git.mjs";
import { pull } from "./pull.mjs";

const pages = fileURLToPath(new URL("..", import.meta.url));
test("a run that has just failed leads to the stage and to the line of code", async ({ page, serve, folder }) => {
  const port = await serve(0);
  // Only the judge tells the reason here, with the stage that failed.
  const failed = (episode, reason) => line(episode, 0, "standby") + line(episode, 3, "approach") + line(episode, 4, "descend")
    + line(episode, 4.25, "FINISH", "judged", { outcome: "failure", fault_stage: "descend", reason, safety: "clear" });
  writeFileSync(join(folder, "events.jsonl"), failed("a", "Disturbed lower box") + failed("b", "something new"));
  await page.goto(`http://127.0.0.1:${port}/log.html#now/aaaaaaaa`);
  const place = page.getByRole("region", { name: "문제가 난 곳" });
  await expect(place.locator("p").first()).toHaveText("문제가 난 곳 4.000–4.250초 사이, 하강(descend) 단계입니다. 접근 단계까지는 마쳤습니다.");
  // "Disturbed {name}" would fit as well, but says less.
  const code = readFileSync(new URL("../../../scripts/bin_motion.py", import.meta.url), "utf8").split("\n").findIndex((row) => row.includes('"Disturbed lower box"')) + 1;
  await expect(place.locator("span code")).toHaveText([`scripts/bin_motion.py:${code}`]);
  await page.evaluate(() => { location.hash = "now/bbbbbbbb"; });
  await expect(place).toContainText("something new");
  await expect(place).not.toContainText("코드"); // nobody knows where that comes from
});

test("only code that others have gets a link", async ({ page, serve, folder }) => {
  writeFileSync(join(folder, "events.jsonl"), line("a", 5, "carry", "stopped", { reason: "Lost grip at carry" }));
  const port = await serve(0), { commit } = readReasons(root), code = page.locator(".trouble span").first();
  for (const shared of [true, false]) {
    await page.unroute("**/*virtual:reasons*");
    await page.route("**/*virtual:reasons*", async (route) => {
      const response = await route.fetch();
      await route.fulfill({ response, body: (await response.text()).replace(/"shared":(true|false)/g, `"shared":${shared}`) });
    });
    await page.goto("about:blank");
    await page.goto(`http://127.0.0.1:${port}/log.html#now/aaaaaaaa`);
    await expect(code).toHaveText(shared ? /^이 까닭을 적는 코드scripts\/bin_motion\.py:\d+$/ : /^이 까닭을 적는 코드scripts\/bin_motion\.py:\d+ \(이 PC의 파일\)$/);
    const links = code.getByRole("link");
    await expect(links).toHaveCount(shared ? 1 : 0);
    if (!shared) continue;
    const [file, line] = (await links.innerText()).split(":"); // the words and the link name the same line
    await expect(links).toHaveAttribute("href", new RegExp(`/blob/${commit}/${file}#L${line}$`));
  }
});

test("the page follows a run while the robot writes", async ({ page, serve, folder }) => {
  const file = join(folder, "events.jsonl");
  const port = await serve(0);
  await page.setViewportSize({ width: 1280, height: 700 });
  await page.goto(`http://127.0.0.1:${port}/log.html`);
  await expect.poll(async () => (await words(page)).length).toBeGreaterThan(1); // a stored record is in the terminal first
  await page.getByRole("combobox", { name: "기록" }).selectOption({ label: "지금 실행하는 기록 · logs/events.jsonl" });
  await expect(page.getByText("아직 기록이 없습니다.")).toBeVisible();

  writeFileSync(file, line("a", 0, "standby"));
  await expect.poll(() => words(page)).toEqual(["에피소드 aaaaaaaa", "0.000초 대기 시작"]);
  await expect(page.getByText("에피소드 1개, 사건 1건. 진행 중 1.")).toBeVisible();
  const spoken = (words) => page.getByRole("status").filter({ hasText: words }); // what a screen reader tells
  await expect(spoken("0.000초 대기 시작")).toHaveCount(1);
  await expect(page.locator(".screen [aria-live]:not([aria-live=off])")).toHaveCount(0); // xterm.js would stop after 21 lines
  appendFileSync(file, line("a", 5.2, "carry") + line("a", 5.4, "carry", "stopped", { reason: "Lost grip at carry" }));
  await expect(spoken("5.400초 운반 멈춤 Lost grip at carry")).toHaveCount(1);
  await expect.poll(async () => (await words(page)).slice(2)).toEqual(["5.200초 운반 시작", "5.400초 운반 멈춤 Lost grip at carry"]);
  await expect(page.getByRole("combobox", { name: "에피소드" }).locator("option")).toHaveText(["모두", "1. aaaaaaaa · 움직이다 멈춤 · Lost grip at carry"]);

  // One episode of the run. Its address is written once: Safari stops a page that does it a hundred times in 30 seconds.
  await page.getByRole("combobox", { name: "에피소드" }).selectOption({ index: 1 });
  await page.evaluate(() => {
    const own = history.replaceState.bind(history);
    window.moves = 0;
    history.replaceState = (...args) => { window.moves++; own(...args); };
  });
  appendFileSync(file, line("a", 5.4, "FINISH", "judged", { outcome: "failure", fault_stage: "carry", reason: "Lost grip at carry", safety: "clear" }));
  await expect.poll(async () => (await words(page)).at(-1)).toBe("5.400초 종료 판정 실패 · Lost grip at carry · 안전 위반 없음 · 실패한 단계 운반");
  await expect(page.getByText("사건 4건, 5.4초. 실패")).toBeVisible();
  expect(await page.evaluate(() => [location.hash, window.moves])).toEqual(["#now/aaaaaaaa", 0]);
  await page.getByRole("combobox", { name: "에피소드" }).selectOption({ index: 0 });
  await expect.poll(async () => (await words(page)).length).toBe(5);

  // The robot has written half of a line, and half of a Korean letter.
  const bytes = Buffer.from(line("b", 1, "lift", "stopped", { reason: "상자를 놓침" })), half = bytes.indexOf(Buffer.from("놓")) + 1;
  appendFileSync(file, bytes.subarray(0, half));
  await page.waitForTimeout(700);
  expect((await words(page)).length).toBe(5);
  appendFileSync(file, bytes.subarray(half));
  await expect.poll(async () => (await words(page)).slice(5)).toEqual(["에피소드 bbbbbbbb", "1.000초 들기 멈춤 상자를 놓침"]);

  // The newest line stays in sight, except when somebody reads an older one.
  appendFileSync(file, many("c", 60));
  await expect.poll(async () => (await words(page)).at(-1)).toBe("59.000초 운반 시작");
  await page.getByRole("textbox", { name: "실행 로그" }).focus();
  await page.keyboard.press("Home");
  await expect.poll(async () => (await words(page))[0]).toBe("에피소드 aaaaaaaa");
  appendFileSync(file, line("c", 60, "carry"));
  await expect(page.getByText("사건 66건")).toBeVisible();
  await page.waitForTimeout(300); // the terminal draws the line a moment later
  expect((await words(page))[0]).toBe("에피소드 aaaaaaaa");
  await page.keyboard.press("End");
  await expect.poll(async () => (await words(page)).at(-1)).toBe("60.000초 운반 시작");
  for (const height of [560, 800]) { // the newest line stays in another window too
    const before = await page.locator(".xterm-rows > div").count();
    await page.setViewportSize({ width: 1280, height });
    await expect(page.locator(".xterm-rows > div")).not.toHaveCount(before);
    await page.evaluate(() => new Promise((done) => requestAnimationFrame(() => requestAnimationFrame(done)))); // it is drawn in the next frame
    expect((await words(page)).at(-1)).toBe("60.000초 운반 시작");
  }

  // Somebody has taken the old log away.
  rmSync(file);
  await expect(page.getByText("아직 기록이 없습니다.")).toBeVisible();
  await expect.poll(() => words(page)).toEqual([]);
  writeFileSync(file, many("d", 70)); // longer than the one before
  await expect.poll(async () => (await words(page)).at(-1)).toBe("69.000초 운반 시작");
  await expect(page.getByText("에피소드 1개, 사건 70건.")).toBeVisible();
  writeFileSync(file, many("f", 90)); // another one in the same place, longer again
  await expect.poll(async () => (await words(page)).at(-1)).toBe("89.000초 운반 시작");
  await expect(page.getByText("에피소드 1개, 사건 90건.")).toBeVisible();
  writeFileSync(file, line("e", 2, "lift"));
  await expect.poll(() => words(page)).toEqual(["에피소드 eeeeeeee", "2.000초 들기 시작"]);

  await serve.stop();
  await expect(spoken("개발 서버와 끊겼습니다.")).toBeVisible();
  appendFileSync(file, line("e", 3, "carry"));
  await serve(port);
  await expect(page.getByText("에피소드 1개, 사건 2건.")).toBeVisible();
  await expect.poll(() => words(page)).toEqual(["에피소드 eeeeeeee", "2.000초 들기 시작", "3.000초 운반 시작"]);
});

test("a run stays at its end while somebody moves the edge of the terminal, and its numbers go on", async ({ page, serve, folder }) => {
  const file = join(folder, "events.jsonl"), all = page.locator(".xterm-rows > div"), handle = page.getByRole("separator", { name: "터미널 높이" });
  const numbers = () => all.evaluateAll((all) => all.map((row) => row.dataset.line).filter(Boolean)), until = (last) => Array.from({ length: last }, (_, i) => `${i + 1}`);
  // The number of the last line, and the time that stands in it.
  const end = () => all.evaluateAll((all) => { const row = all.findLast((one) => one.textContent.trim()); return [row?.dataset.line, parseInt(row?.textContent)]; });
  const begin = () => page.locator(".xterm-screen").evaluate((text) => text.getBoundingClientRect().left);
  await page.setViewportSize({ width: 1280, height: 800 });
  writeFileSync(file, ""); // it is there, but the robot has not written yet
  await page.goto(`http://127.0.0.1:${await serve(0)}/log.html#now`);
  await expect(all.first()).toHaveAttribute("data-line", ""); // no line, no number
  expect(await numbers()).toEqual([]);
  appendFileSync(file, many("a", 3));
  await expect.poll(end).toEqual(["4", 2]); // below the title of the episode
  expect(await numbers()).toEqual(until(4));
  const place = await begin();
  let count = 3;
  const more = async (number) => {
    appendFileSync(file, Array.from({ length: number }, () => line("a", count++, "carry")).join(""));
    await expect.poll(end).toEqual([`${count + 1}`, count - 1]);
  };
  await more(5); // there is still room below the text
  expect(await numbers()).toEqual(until(9));
  await more(195);
  const rows = await all.count(), same = async () => {
    await expect(all).not.toHaveCount(rows);
    await expect.poll(end).toEqual([`${count + 1}`, count - 1]);
    await more(1); // and the robot goes on in the meantime
  };
  await pull(page, handle, [0, 60, same], [0, -150, same]);
  // The text stays where it is until there are a thousand lines.
  await more(600);
  expect(await begin()).toBe(place);
  await more(300);
  const digit = await all.last().evaluate((row) => parseFloat(getComputedStyle(row, "::before").width) / 4);
  expect(await begin() - place).toBeCloseTo(digit, 1);
  // An older line stays as well when somebody reads it.
  await page.getByRole("textbox", { name: "실행 로그" }).press("Home");
  const first = () => all.first().evaluate((row) => [row.dataset.line, row.textContent.trim()]), title = ["1", expect.stringContaining("aaaaaaaa")];
  await expect.poll(first).toEqual(title);
  await pull(page, handle, [0, 100]);
  await page.waitForTimeout(100);
  expect(await first()).toEqual(title);
  writeFileSync(file, line("b", 1, "lift")); // another log begins with the first number again
  await expect.poll(end).toEqual(["2", 1]);
  expect(await begin()).toBe(place);
});

// A drag across three rows, stopping halfway while another line arrives.
const threeRows = (rows) => rows.evaluateAll((all) => {
  const chosen = all.slice(3, 6), wanted = chosen.map((row) => row.textContent.replaceAll("\u00a0", " ").trimEnd()).join("\n");
  const [top, middle, bottom] = chosen.map((row, i) => {
    const { left, top, height } = row.getBoundingClientRect();
    return [left + [1, 200, 900][i], top + height / 2];
  });
  return { wanted, top, middle, bottom };
});

test("somebody marks lines while the robot writes, also with a word in the search field", async ({ page, context, serve, folder }) => {
  await context.grantPermissions(["clipboard-read", "clipboard-write"]);
  const file = join(folder, "events.jsonl"), all = page.locator(".xterm-rows > div"), found = page.getByRole("search").getByRole("status");
  await page.setViewportSize({ width: 1280, height: 800 }); // with room for all of the lines
  writeFileSync(file, many("a", 9));
  await page.goto(`http://127.0.0.1:${await serve(0)}/log.html#now`);
  await expect.poll(async () => (await words(page)).length).toBe(10);
  await page.getByLabel("찾기").fill("운반");
  await expect(found).toHaveText("9곳 가운데 1번째");
  let count = 9;
  const writes = async () => { // the search looks again 0.2 seconds behind a new line
    appendFileSync(file, line("a", count++, "carry"));
    await expect.poll(async () => (await words(page)).length).toBe(count + 1);
    await page.waitForTimeout(300);
  };
  const { wanted, top, middle, bottom } = await threeRows(all);
  for (const [from, to] of [[top, bottom], [bottom, top]]) {
    await page.evaluate(() => navigator.clipboard.writeText("nothing"));
    await page.mouse.move(...from);
    await page.mouse.down();
    await writes();
    await page.mouse.move(...middle, { steps: 3 });
    await writes();
    await page.mouse.move(...to, { steps: 3 });
    await page.mouse.up();
    await expect(found).toHaveText(`${count}곳 가운데 1번째`); // it has looked again by now
    await page.getByRole("textbox", { name: "실행 로그" }).press("ControlOrMeta+c");
    expect(await page.evaluate(() => navigator.clipboard.readText())).toBe(wanted);
  }
  await page.mouse.down({ button: "right" }); // its menu may take the release away
  await writes();
  await expect(found).toHaveText(`${count}곳 가운데 1번째`);
});

test("the fourth digit of a line number waits for a mouse selection to finish", async ({ page, context, serve, folder }) => {
  await context.grantPermissions(["clipboard-read", "clipboard-write"]);
  const file = join(folder, "events.jsonl"), rows = page.locator(".xterm-rows > div");
  await page.setViewportSize({ width: 1280, height: 900 });
  writeFileSync(file, many("a", 998)); // the episode heading makes 999 lines
  await page.goto(`http://127.0.0.1:${await serve(0)}/log.html#now`);
  await expect(rows.last()).toHaveAttribute("data-line", "999");
  const terminal = page.getByRole("textbox", { name: "실행 로그" });
  await terminal.press("Home"); // a new line won't scroll the selection
  await expect(rows.first()).toHaveAttribute("data-line", "1");
  const { wanted, top, middle, bottom } = await threeRows(rows);
  const left = async () => (await rows.first().boundingBox()).x, x = await left();
  await page.evaluate(() => navigator.clipboard.writeText("nothing"));
  await page.mouse.move(...top);
  await page.mouse.down();
  await page.mouse.move(...middle, { steps: 3 });
  appendFileSync(file, line("a", 998, "carry"));
  // The terminal itself has received the new line, even though it is out of sight.
  await expect(page.locator(".xterm [aria-setsize='1000']").first()).toBeAttached();
  expect.soft(await left()).toBe(x);
  await page.mouse.move(...bottom, { steps: 3 });
  await page.mouse.up();
  await expect.poll(left).toBeGreaterThan(x);
  await terminal.press("ControlOrMeta+c");
  expect(await page.evaluate(() => navigator.clipboard.readText())).toBe(wanted);
});

test("an episode in which two grasps were empty leads to its end, and not to the first try", async ({ page, serve, folder }) => {
  // What a robot wrote that twice closed its jaws beside the box.
  const go = (attempt, start, stages) => stages.map(([stage, time]) => line("a", start + time, stage, "started", { attempt, reason: stage === "retry" ? "empty_grasp" : "" })).join("");
  const arm = [["unfold", 0], ["prepare", 1.5], ["approach", 2.5], ["descend", 3.5]], hand = [["close", 4.1], ["hold", 4.5], ["retry", 4.6]];
  writeFileSync(join(folder, "events.jsonl"), line("a", 0, "SELECT", "selected", { empty: [7, 8] }) + go(0, 0.005, arm) + go(1, 0.005, hand)
    + line("a", 8.7, "SELECT", "selected", { empty: [7, 8] }) + go(1, 8.705, arm) + go(2, 8.705, hand) + line("a", 17.4, "CHECK", "checked", { empty: [7, 8] })
    + line("a", 17.4, "CHECK", "stopped", { reason: "empty_grasp" }) + line("a", 17.4, "FINISH", "judged", { outcome: "failure", fault_stage: "CHECK", reason: "empty_grasp", safety: "clear" }));
  await page.goto(`http://127.0.0.1:${await serve(0)}/log.html#now/aaaaaaaa`);
  await expect(page.getByRole("region").locator("p").first()).toHaveText("문제가 난 곳 17.400초, 다시 확인(CHECK) 단계입니다. 빈손 후퇴 단계까지는 마쳤습니다.");
  const marked = () => page.evaluate(() => {
    const top = document.querySelector(".xterm-selection > div")?.getBoundingClientRect().top;
    return [...document.querySelectorAll(".xterm-rows > div")].find((one) => Math.abs(one.getBoundingClientRect().top - top) < 2)?.textContent.replace(/[\s\u00a0]+/g, " ").trim();
  });
  const press = () => page.getByRole("button", { name: "그 줄 보기" }).click();
  await press();
  await expect.poll(marked).toBe("17.400초 다시 확인 멈춤 empty_grasp");
  await press(); // and not to the next line with this reason
  await expect.poll(marked).toBe("17.400초 다시 확인 멈춤 empty_grasp");
  await page.setViewportSize({ width: 700, height: 700 }); // too narrow for a line of the file
  await page.getByLabel("원문 보기").check();
  await expect.poll(async () => (await words(page)).join("")).toContain('"fault_stage":"CHECK"');
  await press();
  // The marked row belongs to the line that begins above it.
  await expect.poll(() => page.evaluate(() => {
    const top = document.querySelector(".xterm-selection > div")?.getBoundingClientRect().top, rows = [...document.querySelectorAll(".xterm-rows > div")];
    const at = rows.findIndex((one) => Math.abs(one.getBoundingClientRect().top - top) < 2), first = rows.findLastIndex((one, i) => i <= at && one.textContent.startsWith("{"));
    return rows.slice(first, at + 1).map((one) => one.textContent).join("").match(/"event":"\w+"/)?.[0];
  })).toBe('"event":"stopped"');
});

test("an event that comes late does not hide a failure, and neither does a missing reason", async ({ page, serve, folder }) => {
  const file = join(folder, "events.jsonl"), judged = (episode, seq, more) => line(episode, 6, "FINISH", "judged", { seq, outcome: "failure", ...more });
  writeFileSync(file, line("a", 4, "lift") + judged("a", 3, { reason: "out_of_bounds", safety: "violation", fault_stage: "carry" }) + line("b", 4, "lift") + judged("b", 2, { safety: "clear" }));
  await page.goto(`http://127.0.0.1:${await serve(0)}/log.html#now`);
  const failed = page.locator(".troubled button"), place = page.getByRole("region", { name: /곳$/ }).locator("p");
  await expect(failed).toHaveText(["1번 · 운반", "2번 · 종료"]);
  appendFileSync(file, line("a", 5, "carry", "started", { seq: 2 })); // of the first one
  await expect(page.getByText("에피소드 2개, 사건 5건. 실패 2.")).toBeVisible();
  await expect(failed).toHaveText(["1번 · 운반", "2번 · 종료"]);
  // In the terminal it stays where the file has it.
  await expect.poll(() => words(page)).toEqual(["에피소드 aaaaaaaa", "4.000초 들기 시작", "건너뛴 순번 2", "6.000초 종료 판정 실패 · out_of_bounds · 안전 위반 · 실패한 단계 운반",
    "에피소드 bbbbbbbb", "4.000초 들기 시작", "6.000초 종료 판정 실패 · 안전 위반 없음", "에피소드 aaaaaaaa", "5.000초 운반 시작"]);
  await failed.first().click();
  await expect(place.first()).toHaveText("문제가 난 곳 5.000–6.000초 사이, 운반(carry) 단계입니다. 들기 단계까지는 마쳤습니다. 안전 위반이 있었습니다.");
  await expect(page.getByText("사건 3건, 6초. 실패")).toBeVisible();
  await page.getByRole("combobox", { name: "에피소드" }).selectOption({ index: 2 });
  await expect(place).toHaveText(["문제가 난 곳 6.000초, 종료(FINISH) 단계입니다. 들기 단계까지는 마쳤습니다.", "까닭은 기록에 없습니다. 할 일"]);
  await expect(page.getByRole("button", { name: "그 줄 보기" })).toHaveCount(0);
  // The robot told one when it stopped, and only the judge did not repeat it.
  appendFileSync(file, line("c", 5, "carry") + line("c", 6, "carry", "stopped", { seq: 2, reason: "Lost grip at carry" }) + judged("c", 3));
  await page.getByRole("combobox", { name: "에피소드" }).selectOption({ index: 3 });
  await expect(place.first()).toHaveText("문제가 난 곳 6.000초, 운반(carry) 단계를 시작하고 1.000초 뒤입니다. 마친 단계는 기록에 없습니다.");
  await expect(place.last()).toContainText("Lost grip at carry");
});

test("a violation and a robot that has stopped are told, whatever the judge says", async ({ page, serve, folder }) => {
  const file = join(folder, "events.jsonl"), judged = (episode, more) => line(episode, 6, "FINISH", "judged", more), of = (episode) => page.getByRole("combobox", { name: "에피소드" }).selectOption(episode.repeat(8));
  writeFileSync(file, judged("a", { safety: "violation" }) + judged("b", { safety: "violation", outcome: "success" }) + judged("c", { safety: "clear", outcome: "success" }));
  await page.goto(`http://127.0.0.1:${await serve(0)}/log.html#now`);
  const failed = page.locator(".troubled button"), place = page.getByRole("region", { name: /곳$/ }).locator("p"), stop = { seq: 3, reason: "Lost grip at carry" };
  await expect(page.getByText("에피소드 3개, 사건 3건. 성공 2, 판정 불가 1. 안전 위반 2.")).toBeVisible();
  await expect(failed).toHaveText(["1번 · 종료", "2번 · 종료"]);
  await expect.poll(async () => (await words(page)).filter((row) => /초/.test(row))).toEqual(["6.000초 종료 판정 안전 위반", "6.000초 종료 판정 성공 · 안전 위반", "6.000초 종료 판정 성공 · 안전 위반 없음"]);
  await of("a");
  await expect(page.getByText("사건 1건, 6초. 판정 불가 · 안전 위반")).toBeVisible();
  await expect(place.first()).toHaveText("문제가 난 곳 6.000초, 종료(FINISH) 단계입니다. 마친 단계는 기록에 없습니다. 안전 위반이 있었습니다.");
  // The runbook begins with safety, whatever else is told.
  const help = page.getByRole("link", { name: "할 일" }), first = /runbook\.md#멈추거나-실패하면$/;
  await expect(help).toHaveAttribute("href", first);
  await of("b");
  await expect(page.getByText("사건 1건, 6초. 성공 · 안전 위반")).toBeVisible();
  await expect(help).toHaveAttribute("href", first);

  // The robot has stopped, and the judge is asked twice in vain.
  appendFileSync(file, line("d", 4, "lift") + line("d", 5, "carry", "started", { seq: 2 }) + line("d", 6, "carry", "stopped", stop) + line("d", 6, "FINISH", "requested", { seq: 4 }));
  await of("d");
  await expect(page.getByText("사건 4건, 6초. 움직이다 멈춤")).toBeVisible();
  await expect(place).toHaveText(["문제가 난 곳 6.000초, 운반(carry) 단계를 시작하고 1.000초 뒤입니다. 들기 단계까지는 마쳤습니다.", /^Lost grip at carry 그 줄 보기 할 일/]);
  appendFileSync(file, line("d", 6, "FINISH", "unconfirmed", { seq: 5, reason: "response_timeout" }) + line("d", 6, "FINISH", "error", { seq: 6, reason: "judge_unavailable" }));
  await expect(page.getByText("사건 6건, 6초. 오류")).toBeVisible();
  await expect(place).toHaveText(["문제가 난 곳 6.000초, 종료(FINISH) 단계입니다. 들기 단계까지는 마쳤습니다.", "로봇은 6.000초, 운반 단계에서 멈췄습니다(Lost grip at carry).", /^judge_unavailable 그 줄 보기 할 일/]);

  // A violation stays one, whatever is written after it, and also while the robot goes on.
  const violation = { safety: "violation" };
  appendFileSync(file, line("e", 5, "carry") + line("e", 6, "carry", "stopped", { ...stop, seq: 2, ...violation }) + line("e", 6, "FINISH", "requested", { seq: 3 })
    + line("f", 4, "lift") + line("f", 5, "carry", "checked", { seq: 2, ...violation }) + line("f", 6, "lower", "started", { seq: 3 }));
  await of("e");
  await expect(page.getByText("사건 3건, 6초. 움직이다 멈춤 · 안전 위반")).toBeVisible();
  await expect(place.first()).toHaveText("문제가 난 곳 6.000초, 운반(carry) 단계를 시작하고 1.000초 뒤입니다. 마친 단계는 기록에 없습니다. 안전 위반이 있었습니다.");
  await expect(help).toHaveAttribute("href", first);
  await of("f");
  await expect(page.getByText("사건 3건, 6초. 진행 중 · 안전 위반")).toBeVisible();
  await expect(place.first()).toContainText("문제가 난 곳 5.000초, 운반(carry) 단계");
  await expect(help).toHaveAttribute("href", first);
  await page.getByRole("combobox", { name: "에피소드" }).selectOption("");
  await expect(page.getByText(/ 안전 위반 4\.$/)).toBeVisible();
  // The judge calls it clear when the arm has stayed in its place. A box on the floor is a violation all the same.
  appendFileSync(file, line("g", 6, "lower") + line("g", 7, "FINISH", "judged", { seq: 2, outcome: "failure", reason: "Box fell off the desk", safety: "clear", fault_stage: "lower", fallen: ["stored_6"] }));
  await of("g");
  await expect(page.getByText("사건 2건, 7초. 실패 · 안전 위반")).toBeVisible();
  await expect(place.first()).toHaveText("문제가 난 곳 6.000–7.000초 사이, 내리기(lower) 단계입니다. 마친 단계는 기록에 없습니다. 안전 위반이 있었습니다.");
  await expect(help).toHaveAttribute("href", first);
});

test("an episode that was cut off is told as soon as another one begins", async ({ page, serve, folder }) => {
  const file = join(folder, "events.jsonl");
  writeFileSync(file, line("a", 4.6, "lift") + line("a", 5.205, "carry", "started", { seq: 2 }));
  await page.goto(`http://127.0.0.1:${await serve(0)}/log.html#now`);
  await expect(page.getByText("에피소드 1개, 사건 2건. 진행 중 1.")).toBeVisible();
  await expect(page.locator(".troubled")).toHaveCount(0);
  appendFileSync(file, line("b", 0, "SELECT", "selected"));
  await expect(page.getByText("에피소드 2개, 사건 3건. 기록이 끊김 1, 진행 중 1.")).toBeVisible();
  await page.getByRole("button", { name: "1번 · 운반" }).click();
  const place = page.getByRole("region", { name: "기록이 끊긴 곳" });
  await expect(place.locator("p")).toHaveText(["기록이 끊긴 곳 5.205초, 운반(carry) 단계입니다. 들기 단계까지는 마쳤습니다.", "까닭은 기록에 없습니다. 할 일"]);
  // Another robot wrote in between, and this one goes on.
  appendFileSync(file, line("a", 6.4, "lower", "started", { seq: 3 }));
  await expect(page.getByText("사건 3건, 6.4초. 진행 중")).toBeVisible();
  await expect(place).toHaveCount(0);
  // A stage without another name is told once.
  appendFileSync(file, line("b", 1, "dance", "started", { seq: 2 }) + line("a", 7, "release", "started", { seq: 4 }));
  await page.getByRole("combobox", { name: "에피소드" }).selectOption("b".repeat(8));
  await expect(place.locator("p").first()).toHaveText("기록이 끊긴 곳 1.000초, dance 단계입니다. 마친 단계는 기록에 없습니다.");
});

test("a stage ends where the robot stopped, and not where the judge spoke", async ({ page, serve, folder }) => {
  const judged = { outcome: "failure", safety: "clear", fault_stage: "carry", reason: "Upper box turned" };
  writeFileSync(join(folder, "events.jsonl"), line("a", 4, "lift") + line("a", 5, "carry", "started", { seq: 2 }) + line("a", 6, "carry", "stopped", { seq: 3, reason: "Lost grip at carry" }) + line("a", 8, "FINISH", "judged", { seq: 4, ...judged })
    + line("b", 4, "lift") + line("b", 5, "carry", "started", { seq: 2 }) + line("b", 7, "carry", "transition", { seq: 3, next_stage: "FINISH" }) + line("b", 8, "FINISH", "judged", { seq: 4, ...judged }));
  await page.goto(`http://127.0.0.1:${await serve(0)}/log.html#now/aaaaaaaa`);
  const place = page.getByRole("region", { name: "문제가 난 곳" }).locator("p");
  await expect(place).toHaveText(["문제가 난 곳 5.000–6.000초 사이, 운반(carry) 단계입니다. 들기 단계까지는 마쳤습니다.", "로봇은 6.000초, 운반 단계에서 멈췄습니다(Lost grip at carry).", /^Upper box turned/]);
  await page.getByRole("combobox", { name: "에피소드" }).selectOption("b".repeat(8));
  await expect(place.first()).toHaveText("문제가 난 곳 5.000–7.000초 사이, 운반(carry) 단계입니다. 들기 단계까지는 마쳤습니다.");
});

// What scripts/web_control.py writes when a person has a hand in it. That is no failure of the robot.
test("an episode that a person stopped or held is none that failed", async ({ page, serve, folder }) => {
  const judged = (episode, seq, reason) => line(episode, 6, "FINISH", "judged", { seq, outcome: "failure", safety: "clear", reason, fault_stage: reason === "operator_pause" ? "" : "carry" });
  const begin = (episode) => line(episode, 4, "lift") + line(episode, 5, "carry", "started", { seq: 2 }), held = (episode) => line(episode, 5.5, "carry", "paused", { seq: 3, reason: "operator_pause", real_s: 0.21 });
  writeFileSync(join(folder, "events.jsonl"), begin("a") + line("a", 5.5, "carry", "interrupted", { seq: 3, reason: "operator_stop", real_s: 0.19 }) + line("a", 5.5, "carry", "stopped", { seq: 4, reason: "operator_stop" }) + judged("a", 5, "operator_stop")
    + begin("b") + line("b", 5.5, "carry", "interrupted", { seq: 3, reason: "operator_lost" }) + line("b", 5.5, "carry", "stopped", { seq: 4, reason: "operator_lost" }) + judged("b", 5, "operator_lost")
    + begin("c") + held("c") + line("c", 5.5, "carry", "resumed", { seq: 4 }) + judged("c", 5, "operator_pause"));
  await page.goto(`http://127.0.0.1:${await serve(0)}/log.html#now`);
  await expect(page.getByText("에피소드 3개, 사건 15건. 멈춤 3.")).toBeVisible(); // and no failure
  expect(await page.getByRole("combobox", { name: "에피소드" }).locator("option").allTextContents()).toEqual(["모두", "1. aaaaaaaa · 사람이 멈춤 · operator_stop", "2. bbbbbbbb · 연결이 끊겨 멈춤 · operator_lost", "3. cccccccc · 사람이 끼어듦 · operator_pause"]);
  await expect(page.locator(".troubled button")).toHaveText(["1번 · 운반", "2번 · 운반", "3번 · 운반"]);
  const place = page.getByRole("region", { name: "멈춘 곳" });
  for (const [i, reason, ...rows] of [[1, "operator_stop", "중단 operator_stop", "멈춤 operator_stop"], [2, "operator_lost", "중단 operator_lost", "멈춤 operator_lost"], [3, "operator_pause", "잠깐 멈춤 operator_pause", "이어서 움직임"]]) {
    await page.getByRole("combobox", { name: "에피소드" }).selectOption({ index: i });
    await expect(place.locator("p")).toHaveText(["멈춘 곳 5.500초, 운반(carry) 단계를 시작하고 0.500초 뒤입니다. 들기 단계까지는 마쳤습니다.", new RegExp(`^${reason} 그 줄 보기 할 일`)]);
    await expect.poll(async () => (await words(page)).filter((row) => row.startsWith("5.500초"))).toEqual(rows.map((row) => `5.500초 운반 ${row}`));
  }
});

test("the part of a person before the grasp is told as well", async ({ page, serve, folder }) => {
  writeFileSync(join(folder, "events.jsonl"), line("a", 0, "SELECT", "selected", { bin_id: 7, asked_bin: 7, empty: [7, 8] }) + line("a", 0.005, "unfold", "started", { seq: 2, bin_id: 7 })
    + line("b", 0, "SELECT", "stopped", { bin_id: null, asked_bin: 6, reason: "Selected bin is occupied or obscured" })
    + line("c", 0, "SELECT", "stopped", { bin_id: null, reason: "operator_stop" }));
  await page.goto(`http://127.0.0.1:${await serve(0)}/log.html#now`);
  await expect.poll(() => words(page)).toEqual([
    "에피소드 aaaaaaaa", "0.000초 수납장 선택 고름 7번 · 사람이 7번을 고름 · 빈 곳 7, 8번", "0.005초 팔 펴기 시작",
    "에피소드 bbbbbbbb", "0.000초 수납장 선택 멈춤 사람이 6번을 고름 · Selected bin is occupied or obscured",
    "에피소드 cccccccc", "0.000초 수납장 선택 멈춤 operator_stop",
  ]);
  const episodes = page.getByRole("combobox", { name: "에피소드" });
  expect((await episodes.locator("option").allTextContents()).slice(2)).toEqual(["2. bbbbbbbb · 집기 전에 멈춤 · Selected bin is occupied or obscured", "3. cccccccc · 사람이 멈춤 · operator_stop"]);
  await episodes.selectOption({ index: 3 });
  await expect(page.getByRole("region", { name: "멈춘 곳" }).locator("p").first()).toHaveText("멈춘 곳 0.000초, 수납장 선택(SELECT) 단계입니다. 팔은 움직이기 전입니다.");
});

test("a stop is before the grasp only if the log can tell that", async ({ page, serve, folder }) => {
  const go = (episode, seq, stage, next_stage, reason = "") => line(episode, 0, stage, "transition", { seq, next_stage, reason }), lost = "Missing marker IDs: [8]";
  writeFileSync(join(folder, "events.jsonl"), line("a", 9, "SELECT", "stopped", { seq: 7, reason: lost }) // six events are missing
    + go("b", 1, "SCAN", "STOP", lost) // the log ends before the robot has said that it ends
    + go("c", 1, "SCAN", "SELECT") + go("c", 2, "SELECT", "FINISH")); // nobody wanted a box to be moved
  await page.goto(`http://127.0.0.1:${await serve(0)}/log.html#now`);
  await expect(page.getByText("에피소드 3개, 사건 4건. 집기 전에 멈춤 1, 멈춤 1, 끝남 1.")).toBeVisible();
  await expect(page.locator(".troubled button")).toHaveText(["1번 · 수납장 선택", "2번 · 촬영"]);
  const place = page.getByRole("region", { name: "멈춘 곳" }), help = place.getByRole("link", { name: "할 일" });
  for (const [i, words, heading] of [[1, "멈춘 곳 9.000초, 수납장 선택(SELECT) 단계입니다. 마친 단계는 기록에 없습니다.", "멈추거나-실패하면"], [2, "멈춘 곳 0.000초, 촬영(SCAN) 단계입니다. 팔은 움직이기 전입니다.", "집기-전에-멈췄을-때"]]) {
    await page.getByRole("combobox", { name: "에피소드" }).selectOption({ index: i });
    await expect(place.locator("p")).toHaveText([words, new RegExp(`^Missing marker IDs: \\[8\\] 그 줄 보기 할 일`)]); // and nothing about another stop
    await expect(help).toHaveAttribute("href", new RegExp(`#${heading}$`));
  }
});

test("the button goes to a reason that the file writes in another way", async ({ page, serve, folder }) => {
  const reason = 'box "A" 떨어짐', stop = (episode, time) => line(episode, time, "carry", "stopped", { reason });
  const ascii = (text) => text.replace(/[^\0-\x7f]/g, (one) => `\\u${one.charCodeAt(0).toString(16)}`); // as most programs write JSON
  writeFileSync(join(folder, "events.jsonl"), ["a", "b"].map((episode, i) => { const own = many(episode, 60) + stop(episode, 60 + i); return i ? ascii(own) : own; }).join(""));
  const port = await serve(0);
  // The row that begins at the top of what is marked.
  const marked = () => page.evaluate(() => {
    const top = document.querySelector(".xterm-selection > div")?.getBoundingClientRect().top;
    return [...document.querySelectorAll(".xterm-rows > div")].find((one) => Math.abs(one.getBoundingClientRect().top - top) < 2)?.textContent.replace(/[\s\u00a0]+/g, " ").trim();
  });
  for (const [episode, time, escaped] of [["a", 60, 'box \\"A\\" 떨어짐'], ["b", 61, 'box \\"A\\" \\ub5a8']]) {
    await page.goto("about:blank");
    await page.goto(`http://127.0.0.1:${port}/log.html#now/${episode.repeat(8)}`);
    const press = () => page.getByRole("button", { name: "그 줄 보기" }).click();
    await press();
    await expect.poll(marked).toBe(`${time}.000초 운반 멈춤 ${reason}`);
    await page.getByLabel("원문 보기").check();
    await page.getByRole("textbox", { name: "실행 로그" }).focus();
    await page.keyboard.press("Home");
    await press();
    await expect.poll(marked).toContain('"event":"stopped"');
    expect(await marked()).toContain(escaped);
  }
});

test("an ID that fits in no address is told as a line, and the page stays", async ({ page, serve, folder }) => {
  const stop = (episode_id) => line("", 1, "carry", "stopped", { episode_id, reason: "Lost grip at carry" });
  writeFileSync(join(folder, "events.jsonl"), stop("\ud800") + stop("가/#? 1"));
  await page.goto(`http://127.0.0.1:${await serve(0)}/log.html#now`);
  await expect.poll(async () => (await words(page)).slice(-2)).toEqual(["에피소드 가/#? 1", "1.000초 운반 멈춤 Lost grip at carry"]);
  expect((await words(page))[0]).toMatch(/^읽을 수 없는 줄 · \{"episode_id":"\\ud800"/);
  await page.locator(".troubled button").click(); // the only one
  await expect(page.getByRole("region", { name: "문제가 난 곳" })).toBeVisible();
  await page.reload();
  await expect(page.getByRole("combobox", { name: "에피소드" })).toHaveValue("가/#? 1");
});

test("another log in the same place is noticed, also when most of it is the same", async ({ page, serve, folder }) => {
  const file = join(folder, "events.jsonl"), log = (outcome) => line("a", 1, "FINISH", "judged", { outcome, safety: "clear" }) + many("b", 9);
  writeFileSync(file, log("success"));
  await page.goto(`http://127.0.0.1:${await serve(0)}/log.html#now`);
  await expect(page.getByText("에피소드 2개, 사건 10건. 성공 1, 진행 중 1.")).toBeVisible();
  writeFileSync(file, log("failure")); // as long as before, with the same end
  await expect(page.getByText("에피소드 2개, 사건 10건. 실패 1, 진행 중 1.")).toBeVisible();
  await expect.poll(async () => (await words(page))[1]).toContain("판정 실패");
  writeFileSync(file, log("success") + line("b", 9, "carry")); // and longer
  await expect(page.getByText("에피소드 2개, 사건 11건. 성공 1, 진행 중 1.")).toBeVisible();
  await expect.poll(async () => (await words(page))[1]).toContain("판정 성공");
});

test("a page that nobody sees keeps no connection, and its reader finds the same line again", async ({ page, serve, folder }) => {
  const file = join(folder, "events.jsonl"), count = (number) => expect(page.getByText(`에피소드 1개, 사건 ${number}건.`)).toBeVisible();
  const look = (hidden) => page.evaluate((value) => {
    Object.defineProperty(document, "hidden", { value, configurable: true });
    document.dispatchEvent(new Event("visibilitychange"));
  }, hidden);
  writeFileSync(file, many("a", 80));
  await page.goto(`http://127.0.0.1:${await serve(0)}/log.html#now`);
  await count(80);
  await page.getByRole("textbox", { name: "실행 로그" }).focus();
  await page.keyboard.press("Home");
  await expect.poll(async () => (await words(page))[0]).toBe("에피소드 aaaaaaaa");
  await look(true);
  appendFileSync(file, line("a", 80, "carry"));
  await page.waitForTimeout(1000); // the server looks every 0.2 s
  await count(80);
  await look(false);
  await count(81);
  await page.waitForTimeout(300); // the terminal draws a moment later
  expect((await words(page))[0]).toBe("에피소드 aaaaaaaa");
  await page.keyboard.press("End");
  await expect.poll(async () => (await words(page)).slice(-2)).toEqual(["79.000초 운반 시작", "80.000초 운반 시작"]);
  await look(true); // and another log comes meanwhile
  writeFileSync(file, line("b", 1, "lift"));
  await look(false);
  await expect.poll(() => words(page)).toEqual(["에피소드 bbbbbbbb", "1.000초 들기 시작"]);
});

test("a log that cannot be read is told, and what comes later is shown", async ({ page, serve, folder }) => {
  const file = join(folder, "events.jsonl"), told = page.getByRole("status").filter({ hasText: /^logs\/events\.jsonl을 읽지 못했습니다\(파일이 아님\)\. 읽을 수 있게 되면 이어집니다\.$/ });
  writeFileSync(file, many("a", 3));
  await page.goto(`http://127.0.0.1:${await serve(0)}/log.html#now`);
  await expect(page.getByText("에피소드 1개, 사건 3건.")).toBeVisible();
  rmSync(file);
  mkdirSync(file); // nobody can read a folder like a file
  await expect(told).toBeVisible();
  rmSync(file, { recursive: true });
  writeFileSync(file, many("b", 3)); // as long as the first one
  await expect(told).toHaveCount(0);
  appendFileSync(file, line("b", 3, "carry"));
  await expect(page.getByText("에피소드 1개, 사건 4건.")).toBeVisible();
  await expect.poll(() => words(page)).toEqual(["에피소드 bbbbbbbb", ...[0, 1, 2, 3].map((time) => `${time}.000초 운반 시작`)]);
  // It is told and taken back also when nothing in the log has changed.
  await page.reload();
  await expect(page.getByText("에피소드 1개, 사건 4건.")).toBeVisible();
  const text = readFileSync(file);
  rmSync(file);
  mkdirSync(file);
  await expect(told).toBeVisible();
  rmSync(file, { recursive: true });
  writeFileSync(file, text);
  await expect(page.getByText("에피소드 1개, 사건 4건.")).toBeVisible();
});

test("a link in the place of the log leads to no other folder", async ({ page, serve, folder }) => {
  const file = join(folder, "events.jsonl"), other = join(folder, "other"), moved = join(folder, "moved");
  mkdirSync(other);
  writeFileSync(join(other, "private.txt"), "nobody else may read this\n");
  symlinkSync(join(other, "private.txt"), file);
  await page.goto(`http://127.0.0.1:${await serve(0)}/log.html#now`);
  await expect(page.getByText("logs/events.jsonl을 읽지 못했습니다(다른 폴더의 파일로 가는 링크). 읽을 수 있게 되면 이어집니다.")).toBeVisible();
  await expect(page.locator("body")).not.toContainText("nobody else");
  // A file beside it is a log as well, and the whole folder may be somewhere else.
  const text = line("a", 1, "carry");
  writeFileSync(join(folder, "monday.jsonl"), text);
  rmSync(file);
  symlinkSync("monday.jsonl", file);
  await expect(page.getByText("에피소드 1개, 사건 1건.")).toBeVisible();
  symlinkSync(folder, moved);
  expect(await heard(await serve(0, join(moved, "events.jsonl")), (told) => told.length)).toEqual([{ start: true, lines: [text.trimEnd()] }]);
});

test("a log is read again when its time cannot tell whether it has changed", async ({ serve, folder }) => {
  // Some file systems count in seconds, or in two. Another log of the same length then looks like the first one.
  const file = join(folder, "events.jsonl"), own = fs.statSync, time = Date.now() + 1000;
  const judged = (outcome) => line("a", 1, "FINISH", "judged", { outcome });
  expect(judged("success").length).toBe(judged("failure").length);
  fs.statSync = (path, ...more) => Object.assign(own(path, ...more), path === file && { mtimeMs: time, ctimeMs: time });
  syncBuiltinESMExports();
  try {
    writeFileSync(file, judged("success"));
    const told = await heard(await serve(0), (told) => {
      if (told.length === 1) writeFileSync(file, judged("failure"));
      return told.length === 2;
    });
    expect(told).toEqual(["success", "failure"].map((outcome) => ({ start: true, lines: [judged(outcome).trimEnd()] })));
  } finally {
    fs.statSync = own;
    syncBuiltinESMExports();
  }
});

test("a long log comes in parts, and nothing of it is lost", async ({ serve, folder }) => {
  // No text can have more than half a gigabyte, so the whole of a very long log would not fit in one.
  const long = line("b", 1, "carry", "stopped", { reason: "x".repeat(5e6) }), all = [...many("a", 45_000).split(/(?<=\n)/), long, line("c", 1, "carry")];
  writeFileSync(join(folder, "events.jsonl"), `${all.join("")}half of the next`);
  const count = (told) => told.reduce((sum, { lines }) => sum + lines.length, 0);
  const told = await heard(await serve(0), (told) => count(told) >= all.length);
  expect(told.length).toBeGreaterThan(2);
  expect(told.map(({ start }) => start)).toEqual([true, ...Array(told.length - 1).fill(false)]);
  expect(told.flatMap(({ lines }) => lines).join("\n") === all.join("").trimEnd()).toBe(true); // too much to print
  expect(Math.max(...told.map(({ lines }) => lines.join("").length))).toBeLessThan(6e6);
});

test("a pipe in the place of the log does not stop the server", async ({ page, serve, folder }) => {
  test.skip(process.platform === "win32", "Windows has no such file");
  const file = join(folder, "events.jsonl");
  execFileSync("mkfifo", [file]); // nobody writes into it, so to read it would never end
  await page.goto(`http://127.0.0.1:${await serve(0)}/log.html#now`);
  await expect(page.getByText("을 읽지 못했습니다(파일이 아님).")).toBeVisible();
  await page.getByRole("combobox", { name: "기록" }).selectOption("bin8"); // the server still gives the others
  await expect(page.getByText("에피소드 2개, 사건 27건.")).toBeVisible();
});

test("a record whose file is missing leaves the others", async ({ page, serve }) => {
  await page.route("**/src/log/main.jsx*", async (route) => {
    const response = await route.fetch(), text = await response.text();
    expect(text).toContain("demo/recheck.jsonl\":");
    await route.fulfill({ response, body: text.replace("demo/recheck.jsonl\":", "demo/another.jsonl\":") });
  });
  const problems = [], record = page.getByRole("combobox", { name: "기록" });
  page.on("pageerror", ({ message }) => problems.push(message));
  await page.goto(`http://127.0.0.1:${await serve(0)}/log.html#recheck`);
  await expect(page.getByRole("alert")).toHaveText("기록을 불러오지 못했습니다. 새로 고침을 눌러 다시 시도해 주세요.");
  await record.selectOption("bin8");
  await expect(page.getByText("에피소드 2개, 사건 27건.")).toBeVisible();
  expect(problems).toEqual([]);
});

test("a file that another program holds for a moment is no trouble, and a lasting one is told once", async ({ serve, folder }) => {
  const file = join(folder, "events.jsonl"), port = await serve(0), said = [];
  writeFileSync(file, many("a", 3));
  const stream = request({ host: "127.0.0.1", port, path: "/events" }, (answer) => answer.on("data", (text) => said.push(String(text)))).on("error", () => {});
  stream.end();
  await expect.poll(() => said.join("")).toContain("aaaaaaaa");
  const wait = (time) => new Promise((done) => setTimeout(done, time)), errors = () => said.join("").split('{"error"').length - 1;
  const hold = async (until, episode) => {
    rmSync(file);
    mkdirSync(file);
    await until();
    rmSync(file, { recursive: true });
    writeFileSync(file, many(episode, 3));
    await expect.poll(() => said.join("")).toContain(episode.repeat(8));
  };
  await hold(() => wait(400), "b");
  expect(errors()).toBe(0);
  await hold(async () => {
    await expect.poll(errors).toBe(1);
    await wait(1500);
  }, "c");
  expect(errors()).toBe(1);
  await hold(() => expect.poll(errors).toBe(2), "d"); // it lasts once more, for the same reason
  // On Windows a file can be there, and still nobody may read it.
  const own = fs.readFileSync;
  let code = "EBUSY";
  fs.readFileSync = (path, ...more) => {
    if (path === file) throw Object.assign(new Error("busy"), { code });
    return own(path, ...more);
  };
  syncBuiltinESMExports();
  try {
    writeFileSync(file, many("e", 3));
    await expect.poll(errors).toBe(3);
    expect(said.join("")).toContain('{"error":"EBUSY"}');
    code = "EACCES"; // and then for another reason
    await expect.poll(errors).toBe(4);
    expect(said.join("")).toContain('{"error":"EACCES"}');
  } finally {
    fs.readFileSync = own;
    syncBuiltinESMExports();
  }
  await expect.poll(() => said.join("")).toContain("eeeeeeee");
  stream.destroy();
});

test("the first line of a long run can still be found", async ({ page, serve, folder }) => {
  const file = join(folder, "events.jsonl");
  writeFileSync(file, line("a", 0, "standby"));
  await page.goto(`http://127.0.0.1:${await serve(0)}/log.html#now`);
  await expect.poll(() => words(page)).toEqual(["에피소드 aaaaaaaa", "0.000초 대기 시작"]);
  for (const episode of ["b", "c"]) { // xterm.js alone keeps a thousand
    appendFileSync(file, many(episode, 700));
    await expect.poll(async () => (await words(page)).at(-1)).toBe("699.000초 운반 시작");
  }
  await page.getByRole("textbox", { name: "실행 로그" }).focus();
  await page.keyboard.press("Home");
  await expect.poll(async () => (await words(page)).slice(0, 2)).toEqual(["에피소드 aaaaaaaa", "0.000초 대기 시작"]);
});

test("a stored record never looks like the log of a run", async ({ page, serve }) => {
  await page.goto(`http://127.0.0.1:${await serve(0)}/log.html#bin8`);
  await expect(page.locator(".troubled button")).toHaveCount(1);
  await page.route("**/events", (route) => route.abort()); // the server is gone before its first word
  await page.getByRole("combobox", { name: "기록" }).selectOption({ label: "지금 실행하는 기록 · logs/events.jsonl" });
  await expect(page.getByText("개발 서버와 끊겼습니다.")).toBeVisible();
  await expect(page.locator(".troubled button")).toHaveCount(0);
  await expect(page.getByRole("combobox", { name: "에피소드" }).locator("option")).toHaveText(["모두"]);
  await expect.poll(() => words(page)).toEqual([]);
});

test("two episodes whose IDs begin alike are not mixed up", async ({ page, serve, folder }) => {
  const file = join(folder, "events.jsonl"), end = (episode_id, outcome, reason = "") => line("", 1, "FINISH", "judged", { episode_id, outcome, reason, safety: "clear" });
  writeFileSync(file, end("12345678a", "success") + end("12345678b", "failure", "out_of_bounds"));
  const port = await serve(0), choice = page.getByRole("combobox", { name: "에피소드" }), hash = () => page.evaluate(() => location.hash);
  const open = async (address) => { await page.goto("about:blank"); await page.goto(`http://127.0.0.1:${port}/log.html#now/${address}`); };
  await open("12345678"); // it fits both
  await expect(page.getByText("에피소드 2개, 사건 2건. 성공 1, 실패 1.")).toBeVisible();
  await expect(choice).toHaveValue("");
  await choice.selectOption({ index: 2 });
  await expect(page.getByText("사건 1건, 1초. 실패")).toBeVisible();
  await expect.poll(() => words(page)).toEqual(["에피소드 12345678b", expect.stringContaining("판정 실패 · out_of_bounds")]);
  expect(await hash()).toBe("#now/12345678b");
  await page.reload();
  await expect(choice).toHaveValue("12345678b");
  await choice.selectOption("");
  await page.locator(".troubled button").click();
  await expect(choice).toHaveValue("12345678b");

  await open("12345678a");
  await expect(choice).toHaveValue("12345678a");
  // A beginning that fits only one opens it, and it stays when another one like it comes.
  appendFileSync(file, end("ep 1/a", "success"));
  await open("ep");
  await expect(choice).toHaveValue("ep 1/a");
  await expect.poll(hash).toBe("#now/ep%201%2Fa");
  appendFileSync(file, end("ep 1/b", "success"));
  await expect(choice.locator("option")).toHaveCount(5);
  await expect(choice).toHaveValue("ep 1/a");
  await page.reload();
  await expect(choice).toHaveValue("ep 1/a");
});

test("the title of an episode has its whole ID as soon as another one begins alike", async ({ page, serve, folder }) => {
  const file = join(folder, "events.jsonl"), one = "12345678-0000-4000-8000-000000000001", twin = one.replace(/1$/, "2");
  const of = (episode_id, time) => line("", time, "carry", "started", { episode_id, seq: time }), titles = async () => (await words(page)).filter((row) => row.startsWith("에피소드"));
  writeFileSync(file, of(one, 1));
  await page.goto(`http://127.0.0.1:${await serve(0)}/log.html#now`);
  await expect.poll(titles).toEqual(["에피소드 12345678"]);
  appendFileSync(file, of(twin, 1));
  await expect.poll(titles).toEqual([`에피소드 ${one}`, `에피소드 ${twin}`]);
  await expect.poll(async () => (await words(page)).length).toBe(4); // and every line is there once
  await page.getByRole("combobox", { name: "에피소드" }).selectOption(one);
  await expect.poll(titles).toEqual([`에피소드 ${one}`]);
});

test("a last line without its end is shown when nobody goes on with it", async ({ page, serve, folder }) => {
  // An editor or a copy may leave it so. The robot writes every line with its end.
  const file = join(folder, "events.jsonl"), last = line("a", 5.4, "carry", "stopped", { seq: 2, reason: "Lost grip at carry" });
  await page.goto(`http://127.0.0.1:${await serve(0)}/log.html#now`);
  await expect(page.getByText("아직 기록이 없습니다.")).toBeVisible();
  writeFileSync(file, line("a", 5.2, "carry") + last.trimEnd());
  await expect.poll(() => words(page)).toEqual(["에피소드 aaaaaaaa", "5.200초 운반 시작"]); // for two seconds
  const whole = ["에피소드 aaaaaaaa", "5.200초 운반 시작", "5.400초 운반 멈춤 Lost grip at carry"];
  await expect.poll(() => words(page)).toEqual(whole);
  // It was only half of a line, and the rest comes after all.
  writeFileSync(file, line("a", 5.2, "carry") + last.slice(0, 40));
  await expect.poll(async () => (await words(page)).at(-1)).toMatch(/^읽을 수 없는 줄 · \{/);
  appendFileSync(file, last.slice(40));
  await expect.poll(() => words(page)).toEqual(whole);
  appendFileSync(file, line("a", 5.4, "FINISH", "judged", { seq: 3, outcome: "failure" }));
  await expect.poll(() => words(page)).toEqual([...whole, "5.400초 종료 판정 실패"]);
});

test("a screen reader hears the whole event in a narrow window as well", async ({ page, serve, folder }) => {
  const file = join(folder, "events.jsonl"), judged = { seq: 2, outcome: "failure", fault_stage: "carry", reason: "Lost grip at carry", safety: "clear" };
  writeFileSync(file, line("a", 5.2, "carry"));
  await page.setViewportSize({ width: 400, height: 800 });
  await page.goto(`http://127.0.0.1:${await serve(0)}/log.html#now`);
  const spoken = async () => (await page.locator(".spoken").textContent()).replace(/\s+/g, " ").trim();
  await expect.poll(spoken).toBe("5.200초 운반 시작");
  appendFileSync(file, line("a", 5.35, "FINISH", "judged", judged));
  await expect.poll(spoken).toBe("5.350초 종료 판정 실패 · Lost grip at carry · 안전 위반 없음 · 실패한 단계 운반");
  await expect.poll(async () => (await words(page)).at(-1)).toBe("실패한 단계 운반"); // there it has lines of its own
  await page.getByLabel("원문 보기").check();
  await expect.poll(spoken).toContain('"event":"judged"');
});

test("many failures leave the newest line in the window", async ({ page, serve, folder }) => {
  const ids = Array.from({ length: 60 }, (_, i) => (i + 10).toString(16)); // two signs, so each of them is another episode
  writeFileSync(join(folder, "events.jsonl"), ids.map((id) => line(id, 5.4, "carry", "stopped", { reason: "Lost grip at carry" })).join(""));
  await page.setViewportSize({ width: 1280, height: 720 });
  await page.goto(`http://127.0.0.1:${await serve(0)}/log.html#now`);
  const failed = page.locator(".troubled button");
  await expect(failed).toHaveCount(60);
  await expect(page.locator(".screen")).toBeInViewport({ ratio: 1 });
  await expect(page.getByLabel("찾기")).toBeInViewport({ ratio: 1 });
  await failed.last().focus(); // the list has its own way to scroll
  await expect(failed.last()).toBeInViewport({ ratio: 1 });
  expect(await page.evaluate(() => scrollY)).toBe(0);
});

test("another site cannot read the log of this computer", async ({ serve, folder }) => {
  writeFileSync(join(folder, "events.jsonl"), line("a", 0, "standby"));
  const port = await serve(0);
  const ask = (headers, path = "/events") => new Promise((resolve, reject) => {
    request({ host: "127.0.0.1", port, path, headers }, (answer) => {
      resolve([answer.statusCode, answer.headers["access-control-allow-origin"], answer.headers["content-type"]]);
      answer.destroy();
    }).on("error", reject).end();
  });
  expect(await ask({})).toEqual([200, undefined, "text/event-stream"]);
  for (const origin of ["http://evil.example", "http://127.0.0.1:5173", "http://localhost:3000"]) expect((await ask({ origin }))[1], origin).toBeUndefined(); // so its scripts get nothing
  expect((await ask({ host: "evil.example" }))[0]).toBe(403); // a name that leads to this computer
  // A picture or a frame tells no origin, but the browser says from where it is asked for.
  for (const path of ["/events", "/runs/", "/log.html"]) {
    for (const site of ["cross-site", "same-site"]) expect((await ask({ "sec-fetch-site": site, "sec-fetch-dest": "image" }, path))[0], path).toBe(403);
  }
  expect((await ask({ "sec-fetch-site": "same-origin", "sec-fetch-dest": "empty" }))[0]).toBe(200);
  expect((await ask({ "sec-fetch-site": "cross-site", "sec-fetch-dest": "document" }, "/log.html"))[0]).toBe(200); // a link
});

test("a page for others knows no log of this computer", async ({ page }) => {
  const asked = [];
  page.on("request", (one) => asked.push(new URL(one.url()).pathname));
  await page.goto("/log.html#now");
  await expect(page.getByRole("combobox", { name: "기록" })).toHaveValue("bin8");
  await expect(page.getByRole("combobox", { name: "기록" })).not.toContainText("지금 실행하는");
  expect(asked.filter((path) => path.endsWith("/events"))).toEqual([]);
  const scripts = readdirSync(join(pages, "dist/assets")).filter((name) => name.endsWith(".js")).map((name) => readFileSync(join(pages, "dist/assets", name), "utf8"));
  expect(scripts.filter((text) => /EventSource|지금 실행하는/.test(text))).toEqual([]);
});
