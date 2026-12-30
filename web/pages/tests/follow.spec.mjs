// The log page while a robot runs. Only the server for development can do that.
import { appendFileSync, mkdtempSync, readdirSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { request } from "node:http";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";
import { expect, test as base } from "@playwright/test";
import react from "@vitejs/plugin-react";
import { createServer } from "vite";
import { follow, header, reasons, settings } from "../plugins.js";

const pages = fileURLToPath(new URL("..", import.meta.url));
const test = base.extend({
  folder: async ({}, use) => {
    const folder = mkdtempSync(join(tmpdir(), "logs-"));
    await use(folder);
    rmSync(folder, { recursive: true });
  },
  serve: async ({ folder }, use) => {
    let server;
    const serve = async (port) => {
      await server?.close();
      server = await createServer({
        configFile: false, root: pages, base: "./", logLevel: "error", cacheDir: join(folder, "vite"),
        plugins: [react(), header, settings, reasons, follow(pathToFileURL(join(folder, "events.jsonl")))],
        server: { host: "127.0.0.1", port, strictPort: Boolean(port), fs: { allow: ["../.."] } },
      });
      await server.listen();
      return server.httpServer.address().port;
    };
    serve.stop = () => server.close();
    await use(serve);
    await server?.close();
  },
});

const event = (episode, sim_time_s, stage, name = "started", more = {}) => ({ episode_id: episode.repeat(8), seq: 1, sim_time_s, stage, event: name, bin_id: 8, attempt: 1, reason: "", ...more });
const line = (...all) => `${JSON.stringify(event(...all))}\n`;
const words = (page) => page.locator(".xterm-rows > div").evaluateAll((all) => all.map((one) => one.textContent.replace(/[\s\u00a0]+/g, " ").trim()).filter(Boolean));

test("a run that has just failed leads to the stage and to the line of code", async ({ page, serve, folder }) => {
  const port = await serve(0);
  // Only the judge tells the reason here, with the stage that failed.
  const failed = (episode, reason) => line(episode, 0, "standby") + line(episode, 3, "approach") + line(episode, 4, "descend")
    + line(episode, 4.25, "FINISH", "judged", { outcome: "failure", fault_stage: "descend", reason, safety: "clear" });
  writeFileSync(join(folder, "events.jsonl"), failed("a", "Disturbed lower box") + failed("b", "something new"));
  await page.goto(`http://127.0.0.1:${port}/log.html#now/aaaaaaaa`);
  const place = page.getByRole("region", { name: "문제가 난 곳" });
  await expect(place.locator("p").first()).toHaveText("문제가 난 곳 4.250초, 하강 단계를 시작하고 0.250초 뒤입니다. 접근 단계까지는 마쳤습니다.");
  // "Disturbed {name}" would fit as well, but says less.
  const code = readFileSync(new URL("../../../scripts/bin_motion.py", import.meta.url), "utf8").split("\n").findIndex((row) => row.includes('"Disturbed lower box"')) + 1;
  await expect(place.getByRole("link").filter({ hasNotText: "할 일" })).toHaveText([`scripts/bin_motion.py:${code}`]);
  await page.evaluate(() => { location.hash = "now/bbbbbbbb"; });
  await expect(place).toContainText("something new");
  await expect(place).not.toContainText("코드"); // nobody knows where that comes from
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
  const many = (episode, count) => Array.from({ length: count }, (_, i) => line(episode, i, "carry")).join("");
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

test("another site cannot read the log of this computer", async ({ serve, folder }) => {
  writeFileSync(join(folder, "events.jsonl"), line("a", 0, "standby"));
  const port = await serve(0);
  const ask = (headers) => new Promise((resolve, reject) => {
    request({ host: "127.0.0.1", port, path: "/events", headers }, (answer) => {
      resolve([answer.statusCode, answer.headers["access-control-allow-origin"], answer.headers["content-type"]]);
      answer.destroy();
    }).on("error", reject).end();
  });
  expect(await ask({})).toEqual([200, undefined, "text/event-stream"]);
  expect((await ask({ origin: "http://evil.example" }))[1]).toBeUndefined(); // so its scripts get nothing
  expect((await ask({ host: "evil.example" }))[0]).toBe(403); // a name that leads to this computer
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
