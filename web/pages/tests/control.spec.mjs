// The page that moves the robot. The program behind it, scripts/web_control.py, is played here: the test decides what
// it tells and answers. tests/integration/test_web_control.py has the real one.
import { readFileSync, writeFileSync } from "node:fs";
import { createServer, get } from "node:http";
import { join } from "node:path";
import { devices, expect } from "@playwright/test";
import { reasonOf, stateOf } from "../src/control/words.js";
import { contrast } from "./contrast.mjs";
import { ARM, EYES, mujoco, redIn, seenFrom } from "./drawn.mjs";
import { line, test as base } from "./following.mjs";
import { start } from "./live_server.mjs";

const pose = (x = 0.1, y = 0, z = 0.42) => [0, x, y, z, 1, 0, 0, 0]; // of the arm and of the box
const wait = (ms) => new Promise((done) => setTimeout(done, ms));
const models = new Map();
const model = (scene = ARM) => {
  if (!models.has(scene)) {
    models.set(scene, mujoco.then((mj) => {
      const own = mj.MjModel.from_xml_string(scene);
      mj.mj_saveModel(own, "small.mjb", null);
      own.delete();
      return Buffer.from(mj.FS.readFile("small.mjb"));
    }));
  }
  return models.get(scene);
};

async function play(port = 0) {
  const asked = [], open = new Map(), loaded = [], view = { state: "ready", stage: "", t: 0, words: "", model: 1, qpos: pose(), stops: 0, mine: true };
  let answer = () => [200, {}], count = 0, broken = false, stuck = false, later, scene;
  const server = createServer(async (request, response) => {
    const { url, headers } = request;
    if (stuck) return;
    if (url === "/state") {
      const page = `page ${++count}`, send = () => response.write(`data: ${JSON.stringify({ ...view, page })}\n\n`);
      response.writeHead(200, { "content-type": "text/event-stream" });
      open.set(response, send);
      response.on("close", () => open.delete(response));
      send();
    } else if (url === "/command") {
      let text = "";
      for await (const part of request) text += part;
      const command = JSON.parse(text);
      asked.push({ ...command, headers, at: Date.now() });
      const [status, told] = await answer(command) ?? [];
      if (status) response.writeHead(status, { "content-type": "application/json" }).end(JSON.stringify(told)); else response.destroy(); // it was heard, but the answer is lost
    } else {
      loaded.push(url);
      await later;
      if (broken) response.writeHead(500).end(); else response.end(await model(scene));
    }
  });
  await new Promise((done) => server.listen(port, "127.0.0.1", done));
  const tell = (more) => { Object.assign(view, more); if (!stuck) for (const send of open.values()) send(); };
  const clock = setInterval(tell, 1000); // so the page knows that the program runs
  return {
    asked, open, loaded, port: server.address().port,
    connections: () => new Promise((done) => server.getConnections((_, count) => done(count))),
    all: (what) => asked.filter((one) => one.do === what),
    pages: () => count, // until now
    tell,
    answers(given) { answer = given; },
    breaks(now = true) { broken = now; },
    hangs(now = true) { stuck = now; },
    waits(until) { later = until; }, // with a scene
    shows(xml) { scene = xml; }, // from now on
    hangUp() { for (const response of open.keys()) response.destroy(); },
    halves() { for (const response of open.keys()) response.write('data: {"state": "mov', () => response.destroy()); },
    end: () => new Promise((done) => { clearInterval(clock); server.close(done); server.closeAllConnections(); }),
  };
}

const test = base.extend({
  robot: async ({}, use) => {
    const robot = await play();
    await use(robot);
    await robot.end();
  },
  server: async ({ folder, robot }, use) => { // the one for development in front of it
    const server = await start(join(folder, "events.jsonl"), 0, join(folder, "vite"), robot.port);
    await use(server);
    await server.close();
  },
  pages: async ({ server }, use) => use(`http://127.0.0.1:${server.httpServer.address().port}`),
  desk: async ({ page, pages }, use) => { // the page, and the robot is ready
    await page.goto(`${pages}/control.html`);
    await expect(now(page)).toHaveText("기다리고 있습니다.");
    await use(page);
  },
});
const now = (page) => page.locator(".now");
const seed = (page) => page.getByRole("spinbutton", { name: "시드" });
const button = (page, name) => page.getByRole("button", { name, exact: true });
const stop = (page) => page.getByRole("button", { name: /^멈춤/ });
const said = (page) => page.getByRole("region", { name: "보낸 명령" }).getByRole("listitem");
const hand = (page) => page.getByRole("region", { name: "조금씩 움직이기" }).getByRole("button");
const seen = (page) => page.getByRole("img", { name: /^3D로 그린 로봇과 책상\. / });
const fromAbove = (page) => page.getByLabel("보는 곳").selectOption("위에서");
const drawnAt = (page, x, y) => expect(async () => { // the box, from above
  const red = await redIn(page, seen(page)), [u, v] = seenFrom(EYES.위에서, [x, y, 0.44], red);
  expect(red.count).toBeGreaterThan(300);
  expect(Math.hypot(red.x - u, red.y - v)).toBeLessThan(8);
}).toPass({ timeout: 60_000 });

test("an episode is asked for with what somebody has chosen", async ({ desk, robot, pages }) => {
  await button(desk, "시작").click();
  await seed(desk).fill("207");
  await desk.getByLabel("배치").selectOption("시드마다 다른 자리");
  await desk.getByLabel("목적지").selectOption("7번");
  robot.tell({ stops: 4 });
  await expect.poll(async () => { await button(desk, "시작").click(); return robot.all("start").at(-1).stops; }).toBe(4);
  const [first, last] = [robot.all("start")[0], robot.all("start").at(-1)];
  expect(first).toMatchObject({ seed: 0, condition: "fixed", target: null, page: "page 1", stops: 0 });
  expect(last).toMatchObject({ seed: 207, condition: "layout", target: 7 });
  await expect(said(desk).first()).toHaveText(/^\d\d:\d\d:\d\d 시드 207 시작$/);
  // The program decides by these two whether a page of this computer asks.
  expect(first.headers).toMatchObject({ origin: pages, host: new URL(pages).host, "content-type": "application/json" });
  // The browser itself does not send what is no seed.
  const before = robot.all("start").length;
  for (const wrong of ["", "-1", "1.5", "1000000"]) { await seed(desk).fill(wrong); await button(desk, "시작").click(); }
  await wait(200);
  expect(robot.all("start")).toHaveLength(before);
});

test("the newest commands are listed, and no more than eight", async ({ desk, robot }) => {
  for (let i = 1; i <= 10; i++) {
    await seed(desk).fill(String(i));
    await button(desk, "시작").click();
    await expect(said(desk).first()).toContainText(`시드 ${i} 시작`);
  }
  await expect(said(desk)).toHaveText([10, 9, 8, 7, 6, 5, 4, 3].map((i) => new RegExp(`시드 ${i} 시작$`)));
  expect(robot.all("start")).toHaveLength(10);
});

test("the stop button works at once, in every way and only once", async ({ desk, robot }) => {
  const count = async (number) => { await expect.poll(() => robot.all("stop").length).toBe(number); await wait(150); expect(robot.all("stop")).toHaveLength(number); };
  await stop(desk).hover();
  await desk.mouse.down(); // nobody waits until the finger is up again
  await count(1);
  await desk.mouse.up();
  await count(1);
  await stop(desk).focus();
  await desk.keyboard.press("Enter");
  await count(2);
  await desk.keyboard.press("Space");
  await count(3);
  await stop(desk).evaluate((one) => one.click()); // as a screen reader does it
  await count(4);
  await seed(desk).focus();
  for (let i = 0; i < 4; i++) await desk.keyboard.down("Escape"); // it repeats while it is held
  await count(5);
  await desk.keyboard.up("Escape");
  await stop(desk).click({ button: "right" }); // whichever button of the mouse it is
  await count(6);
  await expect(said(desk).first()).toContainText("멈춤");
});

test("a key on the stop button works as soon as it is down", async ({ desk, robot }) => {
  let count = 0;
  for (const key of ["Space", "Enter"]) {
    await stop(desk).focus();
    for (let i = 0; i < 4; i++) await desk.keyboard.down(key); // it repeats while it is held
    count += 1;
    await expect.poll(() => robot.all("stop").length, key).toBe(count);
    await wait(300);
    await desk.keyboard.up(key);
    await wait(150);
    expect(robot.all("stop"), key).toHaveLength(count); // the end of the press is no other stop
  }
});

test("a stop is heard while a list or a menu of the browser is open", async ({ desk, robot }) => {
  // That one keeps the beginning of the press to itself, to close. Playwright cannot do so, and sends what is left.
  const count = async (number) => { await expect.poll(() => robot.all("stop").length).toBe(number); await wait(150); expect(robot.all("stop")).toHaveLength(number); };
  const rest = () => stop(desk).dispatchEvent("pointerup", { button: 0, pointerType: "mouse", bubbles: true });
  await rest();
  await count(1);
  await desk.evaluate(() => dispatchEvent(new KeyboardEvent("keyup", { key: "Escape", bubbles: true })));
  await count(2);
  // Somebody has pressed the button before and let it go somewhere else, or held Esc while another window came in front.
  await stop(desk).hover();
  await desk.mouse.down();
  await desk.mouse.move(5, 5);
  await desk.mouse.up();
  await count(3);
  await rest();
  await count(4);
  await desk.keyboard.down("Escape");
  await count(5);
  await desk.evaluate(() => { dispatchEvent(new Event("blur")); dispatchEvent(new KeyboardEvent("keyup", { key: "Escape", bubbles: true })); });
  await count(6);
});

test("nothing in the page holds a stop back", async ({ desk, robot }) => {
  await desk.evaluate(() => { // by the clock of the page, so that a busy computer does not matter
    const { send } = WebSocket.prototype;
    addEventListener("pointerdown", () => { window.pressed = performance.now(); }, true);
    WebSocket.prototype.send = function (text) { if (text.includes('"stop"')) window.took ??= performance.now() - window.pressed; return send.call(this, text); };
  });
  robot.tell({ state: "moving", stage: "carry", t: 5.2 });
  await stop(desk).click();
  await expect.poll(() => robot.all("stop").length).toBe(1);
  expect(await desk.evaluate(() => window.took)).toBeLessThan(100);
});

test("an error of the server for development does not lie over the stop button", async ({ desk, robot, server }) => {
  server.ws.send({ type: "error", err: { message: "half a line", stack: "" } }); // somebody saves a page that is not ready
  await expect(desk.locator("vite-error-overlay")).toBeAttached();
  await stop(desk).click({ timeout: 3000 });
  await expect.poll(() => robot.all("stop").length).toBe(1);
});

test("a stop gets through at once, however many pages are open", async ({ desk, robot, pages }) => {
  // A browser opens six connections to a server at most. Playwright shows all pages, as windows side by side.
  const context = desk.context(), others = [];
  for (let i = 0; i < 7; i++) {
    others.push(await context.newPage());
    await others[i].goto(`${pages}/control.html`, { timeout: 60_000 });
    await expect(now(others[i])).toHaveText("기다리고 있습니다.");
  }
  await expect.poll(() => robot.open.size).toBe(8); // all of them see the robot
  for (const page of [desk, others[6]]) {
    await page.evaluate(() => addEventListener("pointerdown", () => { window.pressed = Date.now(); }, true)); // the program has the same clock
    const before = robot.all("stop").length;
    await stop(page).click();
    await expect.poll(() => robot.all("stop").length).toBe(before + 1);
    expect(robot.all("stop").at(-1).at - await page.evaluate(() => window.pressed)).toBeLessThan(500);
  }
  // Every page still tells that it is there, and the robot waits for 3 s.
  const heard = Date.now();
  await expect.poll(() => new Set(robot.all("here").filter(({ at }) => at > heard).map(({ page }) => page)).size, { timeout: 2500 }).toBe(8);
});

test("a stop and all else gets through, however many logs are open", async ({ desk, robot, pages, folder }) => {
  // Each of them keeps one of the six connections, so nothing is left for anybody who has to wait for one.
  writeFileSync(join(folder, "events.jsonl"), line("a", 0, "standby"));
  const context = desk.context(), logs = [];
  for (let i = 0; i < 6; i++) {
    logs.push(await context.newPage());
    await logs[i].goto(`${pages}/log.html#now`, { waitUntil: "commit" });
    await expect.poll(() => logs[i].evaluate(() => performance.getEntriesByType("resource").length)).toBeGreaterThan(0);
  }
  await expect.poll(() => desk.evaluate(() => Promise.race([fetch("./control.html").then(() => "free"), new Promise((done) => setTimeout(done, 1000, "taken"))])), { timeout: 60_000 }).toBe("taken");
  await stop(desk).click();
  await expect.poll(() => robot.all("stop").length, { timeout: 1000 }).toBe(1);
  await button(desk, "시작").click();
  await expect.poll(() => robot.all("start").length, { timeout: 1000 }).toBe(1);
  const heard = robot.all("here").length;
  await expect.poll(() => robot.all("here").length, { timeout: 2500 }).toBeGreaterThan(heard);
});

test("nothing but the stop button works while another page moves the robot", async ({ desk, robot }) => {
  robot.tell({ state: "moving", stage: "carry", t: 5.64, mine: false });
  await expect(now(desk)).toHaveText("움직이는 중입니다. 5.6초, 운반. 다른 화면에서 움직이고 있습니다. 여기서는 멈추기만 할 수 있습니다.");
  for (const name of ["시작", "잠깐 멈춤", "이어서 하기"]) await expect(button(desk, name)).toBeDisabled();
  for (const one of await hand(desk).all()) await expect(one).toBeDisabled();
  robot.tell({ state: "turning", stage: "" }); // nor can two of them turn the joints
  await expect(now(desk)).not.toContainText("운반");
  for (const one of await hand(desk).all()) await expect(one).toBeDisabled();
  await stop(desk).click();
  await expect.poll(() => robot.all("stop").length).toBe(1);
});

test("the robot can be held in the middle of an episode, and it goes on", async ({ desk, robot }) => {
  await expect(button(desk, "잠깐 멈춤")).toBeDisabled();
  robot.tell({ state: "looking" });
  await expect(now(desk)).toHaveText("사진을 찍고 빈 수납장을 고르는 중입니다.");
  await expect(button(desk, "잠깐 멈춤")).toBeDisabled();
  robot.tell({ state: "moving", stage: "carry", t: 5.21 });
  for (const name of ["시작", "이어서 하기"]) await expect(button(desk, name)).toBeDisabled();
  for (const one of await hand(desk).all()) await expect(one).toBeDisabled();
  await button(desk, "잠깐 멈춤").click();
  await expect.poll(() => robot.all("pause").length).toBe(1);
  robot.tell({ state: "paused", t: 5.4 });
  await expect(now(desk)).toHaveText("잠깐 멈췄습니다. 5.4초, 운반.");
  // Whoever presses twice wants it to wait, and not to go on.
  await expect(button(desk, "잠깐 멈춤")).toBeDisabled();
  await button(desk, "이어서 하기").click();
  await expect.poll(() => robot.all("go on").length).toBe(1);
  expect(robot.all("pause")).toHaveLength(1);
});

test("a joint turns for as long as its button is held", async ({ desk, robot }) => {
  const left = button(desk, "몸통 왼쪽"), presses = () => robot.all("press");
  await left.hover();
  await desk.mouse.down();
  await expect.poll(() => presses().length).toBeGreaterThan(4); // again and again
  await desk.mouse.move(5, 5); // the finger slips off, and it is let go there
  await desk.mouse.up();
  await expect.poll(() => robot.all("let go").length).toBe(1);
  const before = presses().length;
  await wait(400);
  expect(presses().length - before).toBeLessThan(2); // one may have been on its way
  expect(new Set(presses().map(({ press, joint, way }) => `${press} ${joint} ${way}`))).toEqual(new Set(["1 shoulder_pan -1"]));
  expect(robot.all("let go")[0].press).toBe(1);
  await expect(said(desk)).toHaveText([/몸통 왼쪽$/]); // told once, not every time
  // The next press is another one, with the keyboard as well. A key that is held repeats.
  for (const [i, key] of ["Space", "Enter"].entries()) {
    const press = i + 2, own = () => presses().filter((one) => one.press === press).length;
    await button(desk, "집게 벌리기").focus();
    for (let k = 0; k < 4; k++) await desk.keyboard.down(key);
    await expect.poll(() => presses().at(-1)).toMatchObject({ press, joint: "gripper", way: 1 });
    await expect.poll(own).toBeGreaterThan(2);
    await desk.keyboard.up(key);
    await expect.poll(() => robot.all("let go").length).toBe(press);
    expect(robot.all("let go").at(-1).press).toBe(press);
  }
});

test("only the first button of the mouse turns a joint", async ({ desk, robot }) => {
  for (const which of ["right", "middle"]) await button(desk, "손목 들기").click({ button: which, delay: 150 });
  await wait(200);
  expect(robot.all("press")).toEqual([]);
  await button(desk, "손목 들기").click();
  await expect.poll(() => robot.all("press").length).toBeGreaterThan(0);
});

test("the angle of every joint stands beside its buttons, in degrees", async ({ desk, robot }) => {
  robot.tell({ qpos: [0.1, -0.2, 0.3, -0.4, 0.5, 0.6, 0, 0] });
  await expect(desk.getByRole("region", { name: "조금씩 움직이기" }).getByRole("row")).toHaveText(
    [["pan", "5.7"], ["lift", "-11.5"], ["elbow_flex", "17.2"], ["wrist_flex", "-22.9"], ["roll", "28.6"], ["gripper", "34.4"]]
      .map(([joint, angle]) => new RegExp(`${joint}\\D*[^\\d-]${angle.replace(".", "\\.")}°$`)),
  );
});

for (const [how, leave] of [
  ["another window comes in front", (page) => page.evaluate(() => dispatchEvent(new Event("blur")))],
  ["the page is hidden", (page) => page.evaluate(() => { Object.defineProperty(document, "hidden", { value: true }); document.dispatchEvent(new Event("visibilitychange")); })],
  ["the browser takes the finger for another gesture", (page) => page.evaluate(() => dispatchEvent(new Event("pointercancel")))],
  // From here on the page may never hear that the button itself is up.
  ["another button of the mouse is pressed", async (page) => { await page.mouse.move(5, 5); await page.mouse.down({ button: "right" }); }],
  ["another finger presses somewhere else", (page) => page.locator("h1").dispatchEvent("pointerdown", { pointerId: 7, pointerType: "touch", bubbles: true })],
  ["a key is pressed", (page) => page.keyboard.down("Shift")],
]) {
  test(`a button is let go when ${how}`, async ({ desk, robot }) => {
    await button(desk, "어깨 숙이기").hover();
    await desk.mouse.down();
    await expect.poll(() => robot.all("press").length).toBeGreaterThan(1);
    await leave(desk);
    await expect.poll(() => robot.all("let go").length).toBe(1);
    const before = robot.all("press").length;
    await wait(400);
    expect(robot.all("press").length - before).toBeLessThan(2);
  });
}

test("a button that the program refuses is not held any more", async ({ desk, robot }) => {
  robot.answers(({ do: what }) => (what === "press" ? [409, { words: "The robot is still busy" }] : [200, {}]));
  await button(desk, "손목 들기").hover();
  await desk.mouse.down();
  await expect(desk.getByRole("alert")).toHaveText("손목 들기: 로봇이 아직 움직이는 중입니다.");
  await expect(said(desk).first()).toContainText("손목 들기 · 로봇이 아직 움직이는 중입니다.");
  await wait(400);
  expect(robot.all("press").length).toBeLessThan(4);
  await desk.mouse.up();
  robot.answers(() => [200, {}]); // and what works clears the words
  await button(desk, "손목 들기").click();
  await expect(desk.getByRole("alert")).toHaveCount(0);
});

for (const [when, number] of [["at once", 1], ["after a while", 4]]) {
  test(`a button that is refused ${when} is let go, although the next press would do`, async ({ desk, robot }) => {
    robot.answers(({ do: what }) => (what === "press" && robot.all("press").length === number ? [409, { words: "Outside the reach" }] : [200, {}]));
    await button(desk, "손목 들기").hover();
    await desk.mouse.down();
    await expect.poll(() => robot.all("let go").length).toBe(1);
    const before = robot.all("press").length;
    await wait(400);
    expect(robot.all("press").length - before).toBeLessThan(2); // one may have been on its way
  });
}

const codeOf = (name) => readFileSync(new URL(`../../../scripts/${name}.py`, import.meta.url), "utf8");
// The program speaks English, as all code of this repository does.
test("the page has Korean words for everything that the program refuses", () => {
  const code = codeOf("web_control") + codeOf("known_desk");
  const said = [...code.matchAll(/(?:RefusedError\(\s*|words ?= ?|return )"([A-Z][^"]+)"/g)].map(([, words]) => words);
  const things = ["desk", "box", "lower box", "arm", "bin {number}"], touched = [...things.slice(0, 4), "bin 6", "bin 7", "bin 8"].map((thing) => `Touches the ${thing}`);
  for (const thing of things) expect(code).toContain(`"${thing}"`);
  expect(code).toContain('f"Touches the {');
  expect(new Set(said).size).toBeGreaterThan(20);
  for (const words of [...said, ...touched]) expect(reasonOf(words), words).toMatch(/^[^A-Za-z]+$/);
  expect(reasonOf("Box fell off the desk")).toBe("Box fell off the desk"); // the robot says that, and the log as well
});

test("the page has words for every state that the program can be in", () => {
  const told = [...codeOf("web_control").matchAll(/\bstate"?[=:] ?(".+)/g)].flatMap(([, rest]) => rest.split(",")[0].match(/(?<=")[a-z]+(?=")/g));
  expect([...new Set(told)].sort()).toEqual(["broken", "looking", "moving", "paused", "ready", "restless", "starting", "stopping", "turning"]);
  for (const state of told) expect(stateOf({ state, stage: "carry", t: 1 }), state).toMatch(/^[^A-Za-z]+\.$/);
});

test("a button that was pressed before a stop turns nothing after it", async ({ desk, robot }) => {
  let first;
  robot.answers(({ do: what }) => { if (what === "press") first ??= robot.tell({ stops: 1 }) ?? true; return [200, {}]; }); // somebody else stops at that moment
  await button(desk, "손목 들기").hover();
  await desk.mouse.down();
  await expect.poll(() => robot.all("press").length).toBeGreaterThan(4);
  await desk.mouse.up();
  expect(new Set(robot.all("press").map(({ stops }) => stops))).toEqual(new Set([0])); // so the program refuses them all
  await button(desk, "손목 들기").click();
  await expect.poll(() => robot.all("press").at(-1)).toMatchObject({ press: 2, stops: 1 });
});

test("a command tells of every stop that the page has heard of", async ({ desk, robot }) => {
  robot.answers(({ do: what }) => [200, what === "stop" ? { stops: 7 } : {}]);
  await stop(desk).click(); // the answer comes before the next view does
  await expect(said(desk)).toHaveCount(1);
  robot.tell({ t: 1, state: "moving", stage: "carry" }); // and this one was on its way before the stop
  await expect(now(desk)).toContainText("운반");
  robot.tell({ state: "ready" });
  await expect(now(desk)).toHaveText("기다리고 있습니다.");
  await button(desk, "시작").click();
  await expect.poll(() => robot.all("start").at(-1)?.stops).toBe(7);
  robot.tell({ stops: 9 });
  await expect.poll(async () => { await button(desk, "시작").click(); return robot.all("start").at(-1).stops; }).toBe(9);
});

test("the page says again and again that it is there", async ({ desk, robot }) => {
  await expect.poll(() => robot.all("here").length, { timeout: 5000 }).toBeGreaterThan(2);
  await expect(said(desk)).toHaveCount(0); // that is nothing to tell
  await desk.close();
  await expect.poll(() => robot.open.size).toBe(0); // the program notices at once
});

test("a page behind another tab still says so", async ({ page, pages, robot }) => {
  await page.addInitScript(() => { window.setInterval = () => 0; }); // a browser runs the timers of a hidden page once a minute
  await page.goto(`${pages}/control.html`);
  await expect(now(page)).toHaveText("기다리고 있습니다.");
  for (const _ of "123") {
    const before = robot.all("here").length;
    await expect.poll(() => robot.all("here").length, { timeout: 2500 }).toBeGreaterThan(before); // the robot waits for 3 s
  }
});

test("a page that somebody has left keeps no connection, and finds the program on the way back", async ({ desk, robot }) => {
  // A browser may keep such a page for the button "back". Playwright switches that off, so the page is told.
  const turn = (name) => desk.evaluate((name) => dispatchEvent(new PageTransitionEvent(name, { persisted: true })), name);
  await turn("pagehide");
  await expect.poll(() => robot.open.size).toBe(0);
  await wait(1500); // nor does it look for the program again
  expect(robot.open.size).toBe(0);
  await turn("pageshow");
  await expect(now(desk)).toHaveText("기다리고 있습니다.");
  await button(desk, "시작").click();
  await expect.poll(() => robot.all("start").at(-1)?.page).toBe("page 2");
});

const ENDS = {
  success: [{ outcome: "success", words: "", bin: 8 }, "상자를 8번 수납장에 놓았습니다."],
  "a full bin": [{ outcome: "stop", words: "No empty bin", bin: null }, "집기 전에 멈췄습니다: No empty bin"],
  failure: [{ outcome: "failure", words: "Lost grip at carry", bin: 8 }, "놓지 못했습니다: Lost grip at carry"],
  "a stop": [{ outcome: "failure", words: "operator_stop", bin: 8 }, "사람이 멈췄습니다."],
  "a stop before the grasp": [{ outcome: "stop", words: "operator_stop", bin: null }, "사람이 멈췄습니다."],
  "a lost page": [{ outcome: "failure", words: "operator_lost", bin: 8 }, "화면과 연결이 끊겨 멈췄습니다."],
  "a pause": [{ outcome: "failure", words: "operator_pause", bin: 7 }, "상자를 7번 수납장에 놓았습니다. 사람이 잠깐 멈췄으므로 성공으로 세지 않습니다."],
  "an error": [{ outcome: "error", words: "disk full", bin: 8 }, "오류가 났습니다: disk full"],
};
test("the end of an episode is told, and its log is one click away", async ({ desk, robot }) => {
  const end = desk.locator(".end");
  for (const [what, [view, words]] of Object.entries(ENDS)) {
    robot.tell({ state: "moving", stage: "carry", outcome: "", words: "" });
    await expect(end, what).toHaveCount(0);
    robot.tell({ state: "ready", episode: "0a1b2c3d-0000-4000-8000-000000000000", ...view });
    await expect(end, what).toHaveText(`${words} 이 에피소드의 기록 보기`);
    await expect(end, what).toHaveCSS("background-color", view.outcome === "success" ? "rgb(226, 243, 232)" : "rgb(233, 240, 245)"); // green is for a success alone
  }
  await expect(end.getByRole("link")).toHaveAttribute("href", "./log.html#now/0a1b2c3d");
  robot.tell({ state: "moving", stage: "unfold" }); // the next one, while the program still tells how the last one ended
  await expect(end).toHaveCount(0);
  robot.tell({ state: "ready" });
  await expect(end).toHaveCount(1);
  robot.tell({ episode: "" }); // it broke off before it began
  await expect(end.getByRole("link")).toHaveCount(0);
  robot.tell({ outcome: "", words: "End of the workspace" }); // a joint that somebody has turned
  await expect(end).toHaveText("작업 영역의 끝입니다.");
  robot.tell({ words: "" });
  await expect(end).toHaveCount(0);
});

test("the robot is drawn as the program has told it last", async ({ desk, robot }) => {
  await fromAbove(desk);
  await drawnAt(desk, 0.1, 0);
  for (let i = 1; i <= 40; i++) robot.tell({ qpos: pose(0.1 + i / 400, i / 200) }); // faster than it can be drawn
  await drawnAt(desk, 0.2, 0.2);
  robot.tell({ model: 2, qpos: pose(0.2, -0.2) }); // another scene
  await drawnAt(desk, 0.2, -0.2);
  expect(robot.loaded).toEqual(["/model/1.mjb", "/model/2.mjb"]);
  await expect(seen(desk)).toHaveAccessibleName("3D로 그린 로봇과 책상. 기다리고 있습니다.");
});

test("a scene that takes its time shows what was chosen until then, and no pose before it is there", async ({ page, pages, robot }) => {
  let come;
  const slow = () => robot.waits(new Promise((done) => { come = done; }));
  slow();
  await page.goto(`${pages}/control.html`);
  await expect(now(page)).toHaveText("기다리고 있습니다.");
  await fromAbove(page);
  come();
  await drawnAt(page, 0.1, 0); // from there, although nothing was drawn when somebody chose it
  slow();
  robot.tell({ model: 2, qpos: pose(0.2, 0.2) });
  await expect.poll(() => robot.loaded.length).toBe(2);
  await wait(500);
  await drawnAt(page, 0.1, 0); // the scene before does not take over the pose of the next one
  come();
  await drawnAt(page, 0.2, 0.2);
});

test("a slow computer draws only the newest pose", async ({ page, pages, robot }) => {
  await page.addInitScript(() => { // it needs 150 ms to draw one
    const own = window.requestAnimationFrame;
    window.drawn = 0;
    window.requestAnimationFrame = (draw) => own(() => setTimeout(() => { window.drawn++; draw(performance.now()); }, 150));
  });
  await page.goto(`${pages}/control.html`);
  await fromAbove(page);
  await drawnAt(page, 0.1, 0);
  const before = await page.evaluate(() => window.drawn);
  for (let i = 1; i <= 40; i++) { robot.tell({ qpos: pose(0.1 + i / 400) }); await wait(20); }
  await drawnAt(page, 0.2, 0);
  expect((await page.evaluate(() => window.drawn)) - before).toBeLessThan(20);
});

test("a scene is not drawn before its first pose is known", async ({ page, pages, robot }) => {
  await page.addInitScript(() => { // how many shapes were drawn until now
    const own = WebGL2RenderingContext.prototype, { drawElements } = own;
    window.shapes = 0;
    own.drawElements = function (...rest) { window.shapes++; return drawElements.apply(this, rest); };
  });
  await page.goto(`${pages}/control.html`);
  const shapes = async () => { // that another look at it draws
    const before = await page.evaluate(() => window.shapes);
    for (const from of ["위에서", "비스듬히"]) await page.getByLabel("보는 곳").selectOption(from);
    return (await page.evaluate(() => window.shapes)) - before;
  };
  await expect.poll(shapes).toBeGreaterThan(0);
  robot.tell({ model: 2, qpos: null });
  await expect.poll(shapes).toBe(0); // all its parts would lie in one heap
  robot.tell({ qpos: pose() });
  await expect.poll(shapes).toBeGreaterThan(0);
});

// As on the real desk when the next episode has a box less. MuJoCo takes no longer pose than the model has.
const MORE = ARM.replace("</worldbody>", '<body pos="0 0 3"><freejoint/><geom type="sphere" size=".01"/></body></worldbody>');
test("a pose of the scene before does not end the drawing", async ({ page, pages, robot }) => {
  await page.addInitScript(() => { // a pose waits for a second until it is drawn. By then the next scene is there
    const own = window.requestAnimationFrame;
    window.slow = 0;
    window.requestAnimationFrame = (draw) => own(() => setTimeout(() => draw(performance.now()), window.slow));
  });
  robot.shows(MORE);
  robot.tell({ qpos: [...pose(), 0, 0, 3, 1, 0, 0, 0] });
  await page.goto(`${pages}/control.html`);
  await fromAbove(page);
  await drawnAt(page, 0.1, 0);
  const errors = [];
  page.on("pageerror", ({ message }) => errors.push(message));
  robot.shows(ARM);
  await page.evaluate(() => { window.slow = 1000; });
  robot.tell({ qpos: [...pose(0.15), 0, 0, 3, 1, 0, 0, 0] });
  await wait(200);
  robot.tell({ model: 2, qpos: null });
  await expect.poll(() => robot.loaded.length).toBe(2);
  await wait(1500);
  await page.evaluate(() => { window.slow = 0; });
  robot.tell({ qpos: pose(0.2, 0.2) });
  await drawnAt(page, 0.2, 0.2);
  expect(errors).toEqual([]);
  // Whatever goes wrong with one pose, the next one is drawn. The program tells the wrong one again every second.
  robot.tell({ qpos: [...pose(), 1] });
  await expect.poll(() => errors.length).toBeGreaterThan(0);
  robot.tell({ qpos: pose(0.2, -0.2) });
  await drawnAt(page, 0.2, -0.2);
});

test("a scene that could not be loaded hides none after it", async ({ desk, robot }) => {
  robot.breaks();
  robot.tell({ model: 2 });
  await expect(desk.getByRole("alert")).toHaveText("로봇을 그리지 못했습니다(model 500). 멈추기와 움직이기는 그대로 됩니다.");
  await expect(desk.locator("canvas")).toBeHidden(); // it would show the scene before
  robot.breaks(false);
  robot.tell({ model: 3, qpos: pose(0.2, 0.2) });
  await expect(desk.getByRole("alert")).toHaveCount(0);
  await fromAbove(desk);
  await expect.poll(async () => (await redIn(desk, seen(desk))).count, { timeout: 60_000 }).toBeGreaterThan(300);
});

test("without a drawing the buttons work as before", async ({ page, pages, robot }) => {
  robot.breaks();
  await page.goto(`${pages}/control.html`);
  await expect(page.getByRole("alert")).toHaveText("로봇을 그리지 못했습니다(model 500). 멈추기와 움직이기는 그대로 됩니다.");
  await stop(page).click();
  await button(page, "시작").click();
  await expect.poll(() => robot.asked.filter(({ do: what }) => what !== "here").map(({ do: what }) => what)).toEqual(["stop", "start"]);
});

test("a page without the program says how to start it, and finds it by itself", async ({ page, folder }) => {
  const first = await play(), { port } = first;
  await first.end();
  const server = await start(join(folder, "events.jsonl"), 0, join(folder, "vite"), port);
  await page.goto(`http://127.0.0.1:${server.httpServer.address().port}/control.html`);
  await expect(now(page)).toHaveText("로봇 프로그램에 연결되지 않았습니다.");
  await expect(page.getByText("uv run --locked python scripts/web_control.py")).toBeVisible();
  await expect(page.getByText("npm run dev --prefix web/pages")).toBeVisible(); // it cannot know which of the two is missing
  for (const one of [button(page, "시작"), button(page, "잠깐 멈춤"), button(page, "이어서 하기"), ...(await hand(page).all())]) await expect(one).toBeDisabled();
  await stop(page).click(); // and it says that nobody has heard this
  await expect(page.getByRole("alert")).toHaveText("멈춤: 로봇 프로그램에 닿지 않았습니다.");
  const robot = await play(port);
  await expect(now(page)).toHaveText("기다리고 있습니다.");
  await expect(button(page, "시작")).toBeEnabled();
  // The program breaks the connection while a button is held. What comes back is another page for it.
  await button(page, "팔꿈치 접기").hover();
  await page.mouse.down();
  await expect.poll(() => robot.all("press").length).toBeGreaterThan(1);
  robot.answers(({ page: name }) => (name === "page 1" ? [409, { words: "연결이 끊긴 화면입니다" }] : [200, {}]));
  robot.hangUp();
  await expect.poll(() => robot.all("here").at(-1)?.page).toBe("page 2");
  await wait(300);
  expect(robot.all("press").filter(({ page: name }) => name !== "page 1")).toEqual([]);
  await page.mouse.up();
  await robot.end();
  await expect(now(page)).toHaveText("로봇 프로그램에 연결되지 않았습니다.");
  await server.close();
});

test("a start that nobody answers is taken back", async ({ desk, robot }) => {
  // The program is only slow. It would begin to move when nobody expects it any more.
  robot.answers(({ do: what }) => (what === "start" ? new Promise(() => {}) : [200, {}]));
  await button(desk, "시작").click();
  await expect(desk.getByRole("alert")).toHaveText("시드 0 시작: 로봇 프로그램이 제때 답하지 않았습니다. 늦게 움직이지 않도록 멈춤을 보냈습니다.", { timeout: 6000 });
  await expect.poll(() => robot.all("stop").length).toBe(1);
});

test("a page whose stop nobody confirms hangs up", async ({ desk, robot }) => {
  // The robot stops when it loses the page that moves it. That needs no answer.
  robot.answers(({ do: what }) => (["start", "stop"].includes(what) ? undefined : [200, {}]));
  await button(desk, "시작").click();
  await expect.poll(() => robot.all("stop").length).toBe(1);
  await expect.poll(() => robot.open.size).toBe(0);
  await expect(now(desk)).toHaveText("로봇 프로그램에 연결되지 않았습니다.");
  await expect(now(desk)).toHaveText("기다리고 있습니다."); // and it comes back as another page
  await stop(desk).click();
  await expect(desk.getByRole("alert")).toHaveText("멈춤: 로봇 프로그램에 닿았는지 알 수 없습니다.");
  await expect.poll(() => robot.open.size).toBe(0);
  expect(new Set(robot.all("stop").map(({ page }) => page))).toEqual(new Set(["page 1", "page 2"]));
});

test("a program that breaks off in the middle of its news breaks nothing", async ({ desk, robot }) => {
  robot.halves();
  await expect(now(desk)).toHaveText("로봇 프로그램에 연결되지 않았습니다.");
  await expect(now(desk)).toHaveText("기다리고 있습니다.");
  await button(desk, "시작").click();
  await expect.poll(() => robot.all("start").at(-1)?.page).toBe("page 2");
});

for (const [name, state, words] of [["시작", "ready", "시드 0 시작"], ["이어서 하기", "paused", "이어서 하기"]]) {
  test(`${name} is taken back when its answer is lost`, async ({ desk, robot }) => {
    // The program has heard it. Nobody may believe that the robot stands still, and it moves.
    robot.answers(({ do: what }) => (["start", "go on"].includes(what) ? undefined : [200, {}]));
    robot.tell({ state, stage: "carry", t: 5.2 });
    await button(desk, name).click();
    await expect.poll(() => robot.all("stop").length).toBe(1);
    await expect(desk.getByRole("alert")).toHaveText(`${words}: 로봇 프로그램에 닿았는지 알 수 없습니다. 늦게 움직이지 않도록 멈춤을 보냈습니다.`);
    await wait(300);
    expect(robot.all("stop")).toHaveLength(1);
    expect(robot.open.size).toBe(1); // that was enough, and the page stays
  });
}

test("the page tells whether the program or its own server is gone", async ({ page, folder }) => {
  const robot = await play(), server = await start(join(folder, "events.jsonl"), 0, join(folder, "vite"), robot.port);
  await page.goto(`http://127.0.0.1:${server.httpServer.address().port}/control.html`);
  await expect(now(page)).toHaveText("기다리고 있습니다.");
  await expect.poll(() => robot.loaded.length).toBe(1); // the page has all of its scripts, also that of the drawing
  robot.answers(() => new Promise(() => {}));
  await button(page, "시작").click();
  await expect.poll(() => robot.all("start").length).toBe(1);
  await server.close(); // while somebody still waits for an answer
  await expect(page.locator(".refused")).toHaveText("시드 0 시작: 개발 서버에 닿지 않았습니다.", { timeout: 1500 });
  await stop(page).click();
  await expect(page.locator(".refused")).toHaveText("멈춤: 개발 서버에 닿지 않았습니다.");
  await expect(now(page)).toHaveText("로봇 프로그램에 연결되지 않았습니다.");
  await robot.end();
});

test("a program that hangs is no robot that waits", async ({ desk, robot }) => {
  await wait(6000);
  await expect(now(desk)).toHaveText("기다리고 있습니다.");
  await expect(said(desk)).toHaveCount(0);
  robot.hangs();
  await stop(desk).click();
  await expect(desk.getByRole("alert")).toHaveText("멈춤: 로봇 프로그램이 제때 답하지 않았습니다.", { timeout: 6000 });
  await expect(now(desk)).toHaveText("로봇 프로그램에 연결되지 않았습니다.", { timeout: 6000 });
  robot.hangs(false);
  robot.hangUp();
  await expect(now(desk)).toHaveText("기다리고 있습니다.");
});

const { defaultBrowserType: _, ...phone } = devices["Pixel 7"];
test.describe("on a phone", () => {
  test.use(phone);
  test("the stop button is always in sight, and a finger holds a joint", async ({ desk, robot }) => {
    const wide = await desk.evaluate(() => document.documentElement.scrollWidth - innerWidth);
    expect(wide).toBeLessThanOrEqual(0);
    for (const place of ["보낸 명령", "조금씩 움직이기"]) {
      if (place === "보낸 명령") await button(desk, "시작").tap();
      await desk.getByRole("region", { name: place }).scrollIntoViewIfNeeded();
      await expect(stop(desk)).toBeInViewport({ ratio: 1 });
    }
    for (const one of [stop(desk), button(desk, "시작"), ...(await hand(desk).all())]) expect((await one.boundingBox()).height).toBeGreaterThanOrEqual(40);
    const before = robot.all("stop").length;
    await stop(desk).tap();
    await wait(200);
    expect(robot.all("stop")).toHaveLength(before + 1); // the click behind the touch is not another stop
    // A long press neither selects the words nor scrolls.
    const { x, y, width, height } = await button(desk, "몸통 오른쪽").boundingBox(), finger = await desk.context().newCDPSession(desk);
    const touch = (type, points) => finger.send("Input.dispatchTouchEvent", { type, touchPoints: points });
    await touch("touchStart", [{ x: x + width / 2, y: y + height / 2 }]);
    await touch("touchMove", [{ x: x + width / 2, y: y + height / 2 - 60 }]);
    await expect.poll(() => robot.all("press").length).toBeGreaterThan(4);
    expect(robot.all("let go")).toEqual([]);
    expect(await desk.evaluate(() => String(getSelection()))).toBe("");
    await touch("touchEnd", []);
    await expect.poll(() => robot.all("let go").length).toBe(1);
  });
});

test("another site shows no page of this computer in a frame, and only a link leads here", async ({ page, pages, robot }) => {
  const paths = ["control.html", "robot/model/1.mjb"], frames = paths.map((path) => `<iframe src="${pages}/${path}"></iframe>`).join("");
  const other = createServer((_, response) => response.writeHead(200, { "content-type": "text/html" }).end(`${frames}<a href="${pages}/control.html">a link</a>`));
  await new Promise((done) => other.listen(0, "127.0.0.1", done));
  for (const name of ["127.0.0.1", "localhost"]) { // for the browser the same site, and another one
    const answers = Promise.all(paths.map((path) => page.waitForResponse(`${pages}/${path}`)));
    await page.goto(`http://${name}:${other.address().port}`);
    for (const answer of await answers) expect(answer.status(), `${name} ${answer.url()}`).toBe(403);
  }
  expect(robot.open.size).toBe(0);
  await page.getByRole("link").click();
  await expect(now(page)).toHaveText("기다리고 있습니다.");
  other.close();
});

test("nothing stays open at a program that hangs when nobody waits for it any more", async ({ page, pages, robot }) => {
  robot.hangs();
  const before = await robot.connections(), asked = get(`${pages}/robot/model/1.mjb`);
  asked.on("error", () => {});
  await expect.poll(robot.connections).toBe(before + 1);
  asked.destroy();
  await expect.poll(robot.connections).toBe(before);
  await page.goto(`${pages}/control.html`);
  await expect(now(page)).toHaveText("로봇 프로그램에 연결되지 않았습니다.");
  await stop(page).click();
  await expect.poll(robot.connections).toBe(before + 2); // for the news and for the stop
  await page.close();
  await expect.poll(robot.connections, { timeout: 10_000 }).toBe(before);
});

// A page of another site cannot open the socket, because it does not know the sign of Vite. If it could, the program
// would still hear where it comes from.
test("the program hears from which site a command comes", async ({ pages, robot, server }) => {
  const open = async (origin, token) => {
    const socket = new WebSocket(`${pages.replace("http", "ws")}/${token ? `?token=${token}` : ""}`, { protocols: "vite-hmr", headers: origin ? { origin } : {} });
    const ready = await new Promise((done) => { socket.onopen = () => done(true); socket.onerror = () => done(false); });
    const told = new Promise((done) => { socket.onmessage = ({ data }) => { const { event, data: what } = JSON.parse(data); if (event === "robot:told") done(what); }; });
    if (ready) socket.send(JSON.stringify({ type: "custom", event: "robot:ask", data: { id: 7, command: { do: "stop" } } }));
    return [ready, ready && await told, socket];
  };
  expect((await open("http://example.com"))[0]).toBe(false);
  expect(robot.asked).toEqual([]);
  robot.answers(() => [403, { words: "Only for pages of this computer" }]);
  const [ready, told, socket] = await open("http://example.com", server.config.webSocketToken);
  expect([ready, told]).toEqual([true, { id: 7, status: 403, what: { words: "Only for pages of this computer" } }]);
  expect(robot.asked[0].headers).toMatchObject({ origin: "http://example.com", host: new URL(pages).host });
  socket.close();
  const [, , local] = await open(); // a program of this computer has no site, and it could ask the other one as well
  expect(robot.asked[1].headers.origin).toBeUndefined();
  for (let joined = 1; joined <= 3; joined++) {
    local.send(JSON.stringify({ type: "custom", event: "robot:join" }));
    await expect.poll(() => robot.pages()).toBe(joined);
  }
  await expect.poll(() => robot.open.size).toBe(1); // every page has one connection
  local.close();
  await expect.poll(() => robot.open.size).toBe(0);
});

test("every page of the server for development leads here", async ({ page, pages, robot }) => {
  await page.goto(`${pages}/log.html`);
  const links = page.getByRole("navigation", { name: "화면" }).getByRole("link");
  await expect(links).toHaveText(["소개", "평가", "설정 비교", "실행 로그", "웹 제어"]);
  await links.last().click();
  await expect(now(page)).toHaveText("기다리고 있습니다.");
  expect(robot.open.size).toBe(1);
});

test("everything on the page can be read", async ({ desk, robot }) => {
  robot.answers(() => [409, { words: "The robot is still busy" }]);
  await button(desk, "시작").click();
  robot.tell({ outcome: "success", bin: 8, episode: "0a1b2c3d-0000-4000-8000-000000000000" });
  await expect(desk.locator(".end")).toBeVisible();
  const colours = await desk.evaluate(() => {
    const found = [];
    for (const one of document.querySelectorAll("main *")) {
      const own = [...one.childNodes].some((node) => node.nodeType === 3 && node.data.trim());
      if (!own || !one.checkVisibility() || one.closest(":disabled, option")) continue;
      let behind = one;
      while (behind && ["rgba(0, 0, 0, 0)", "transparent"].includes(getComputedStyle(behind).backgroundColor)) behind = behind.parentElement;
      found.push([one.textContent.trim().slice(0, 30), getComputedStyle(one).color, behind ? getComputedStyle(behind).backgroundColor : "rgb(255, 255, 255)"]);
    }
    return found;
  });
  expect(colours.length).toBeGreaterThan(30);
  for (const [text, front, back] of colours) expect(contrast(front, back), text).toBeGreaterThan(4.5);
});

test("the pages for everybody have no way to the robot", async ({ page }) => {
  await page.goto("./log.html"); // the built ones, see playwright.config.mjs
  const links = page.getByRole("navigation", { name: "화면" }).getByRole("link");
  await expect(links).toHaveText(["소개", "평가", "설정 비교", "실행 로그"]);
  for (const path of ["control.html", "robot/state"]) { // there is nothing, so the server gives its first page
    const answer = await page.request.get(`./${path}`);
    expect(answer.headers()["content-type"], path).toContain("text/html");
    expect(await answer.text(), path).toContain("<title>빈 수납장을 골라 정리하는 로봇");
  }
});
