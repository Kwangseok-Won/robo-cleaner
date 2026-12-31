import { readFile } from "node:fs/promises";
import { devices, expect, test as base } from "@playwright/test";
import { Vector3 } from "three";
import { anglesAt, buildArm, lastSecond } from "../src/intro/arm.js";

const file = new URL("../src/intro/scene.json", import.meta.url);
const scene = JSON.parse(await readFile(file, "utf8"));
const wide = { width: 1280, height: 860 };
const slow = { timeout: 240_000 }; // the move takes 11 seconds, much longer where pictures do
const soon = { timeout: 6_000 }; // less than the move takes

const button = (page, name) => page.getByRole("button", { name, exact: true });
const press = (page, name) => button(page, name).click();
const said = (page) => page.getByRole("status");
const number = (page, bin) => page.locator(".number", { has: page.getByText(String(bin), { exact: true }) });

async function open(page) {
  await page.goto("/");
  await expect(button(page, "로봇에게 맡기기")).toBeEnabled(slow);
}

const test = base.extend({
  intro: async ({ page }, use) => {
    const problems = [];
    page.on("pageerror", (error) => problems.push(error.message));
    page.on("console", (message) => { if (message.type() === "error") problems.push(message.text()); });
    await page.setViewportSize(wide);
    await open(page);
    await use(page);
    expect(problems).toEqual([]);
  },
});

// Count the pixels of one picture with the colour of the boxes, or the share of the pixels
// that a person would see change between two. The browser reads the pictures.
const count = (page, ...pictures) => page.evaluate(async (files) => {
  const [a, b] = await Promise.all(files.map(async (file) => {
    const image = await createImageBitmap(await (await fetch("data:image/png;base64," + file)).blob());
    const context = new OffscreenCanvas(image.width, image.height).getContext("2d");
    context.drawImage(image, 0, 0);
    return context.getImageData(0, 0, image.width, image.height).data;
  }));
  let found = 0;
  for (let i = 0; i < a.length; i += 4) {
    const [red, green, blue] = a.subarray(i, i + 3);
    if (b) found += [0, 1, 2].some((k) => Math.abs(a[i + k] - b[i + k]) > 24) / (a.length / 4);
    else found += green > red + 50 && blue > red + 50 && Math.abs(green - blue) < 40;
  }
  return found;
}, pictures.map((picture) => picture.toString("base64")));

// How much of the bin behind its number has the colour of the boxes.
async function boxIn(page, bin) {
  const { x, y, width } = await number(page, bin).boundingBox();
  return count(page, await page.screenshot({
    clip: { x: x + width / 2 - 40, y: y - 95, width: 80, height: 90 },
    style: ".labels { visibility: hidden }",
  }));
}
const FULL = 600; // pixels. An empty bin has almost none

// The two boxes that wait beside bin 6, with the marker on the upper one.
async function tower(page) {
  const { x, y, width } = await number(page, 6).boundingBox();
  return page.screenshot({
    clip: { x: x + width / 2 + 50, y: y - 65, width: 80, height: 105 },
    style: ".labels { visibility: hidden }",
  });
}

test("the page moves the arm to where MuJoCo had it", async () => {
  for (const move of Object.values(scene.moves)) {
    const arm = buildArm(scene.links);
    arm.root.position.fromArray(scene.arm.at);
    arm.pose(anglesAt(move, lastSecond(move)));
    arm.root.updateMatrixWorld(true);
    const hand = arm.bodies[scene.tip.on].getWorldPosition(new Vector3());
    expect(hand.distanceTo(new Vector3(...move.hand))).toBeLessThan(0.0003);
    const middle = anglesAt(move, 100.5 * move.step_s);
    expect(middle).toEqual(move.joints[100].map((angle, i) => expect.closeTo((angle + move.joints[101][i]) / 2, 9)));
  }
});

test("the robot takes the nearest empty bin each time and stops when none is left", async ({ intro }) => {
  const heard = () => intro.evaluate(() => window.heard);
  await intro.evaluate(() => {
    window.heard = [];
    const status = document.querySelector("[role=status]");
    const watch = new MutationObserver(() => {
      const step = document.querySelector("[aria-current=step]")?.textContent;
      window.heard.push([step, status.textContent].join(": "));
    });
    watch.observe(document.querySelector(".report"), { subtree: true, childList: true, characterData: true, attributes: true });
  });
  await expect(said(intro)).toHaveText("지금 맡기면 6번에 넣습니다.");
  expect(await boxIn(intro, 6)).toBeLessThan(20);
  const waiting = await tower(intro);
  await press(intro, "로봇에게 맡기기");
  await expect(button(intro, "7번 채우기")).toBeDisabled();
  await expect(said(intro)).toHaveText("6번 수납장에 넣었습니다. 지금 맡기면 8번에 넣습니다.", slow);
  const moving = "빈 곳 가운데 6번이 150mm로 가장 가깝습니다. 6번으로 옮깁니다.";
  expect([...new Set(await heard())]).toEqual([
    "사진: 사진을 찍어 수납장 번호와 빈 곳을 확인합니다.",
    ...["접근", "집기", "운반", "놓기"].map((step) => `${step}: ${moving}`),
    expect.stringMatching(/^(놓기|복귀): 6번 수납장에 넣었습니다\.$/),
    ": 6번 수납장에 넣었습니다. 지금 맡기면 8번에 넣습니다.",
  ]);
  expect(await boxIn(intro, 6)).toBeGreaterThan(FULL);
  await expect(number(intro, 6)).toHaveText("6참");
  // The next box takes the place of the first one, and the only marker 5 moves to it.
  await expect.poll(async () => count(intro, waiting, await tower(intro))).toBeLessThan(0.05);
  for (const [bin, then] of [[8, "지금 맡기면 7번에 넣습니다."], [7, "세 곳이 모두 찼습니다. 지금 맡기면 집지 않고 멈춥니다."]]) {
    await press(intro, "로봇에게 맡기기");
    await press(intro, "끝까지 건너뛰기");
    await expect(said(intro)).toHaveText(`${bin}번 수납장에 넣었습니다. ${then}`, soon);
  }
  expect(await boxIn(intro, 8)).toBeGreaterThan(FULL);
  const before = await intro.locator("canvas").screenshot();
  await press(intro, "로봇에게 맡기기");
  await expect(said(intro)).toHaveText("빈 수납장이 없습니다. 상자를 집기 전에 멈췄습니다.");
  await expect(intro.locator("[aria-current=step]")).toHaveCount(0);
  expect(await count(intro, before, await intro.locator("canvas").screenshot())).toBeLessThan(0.001);
});

test("the page does not claim a box in a bin where there is none", async ({ page }) => {
  let changed = 0;
  await page.route("**/*.js", async (route) => { // the same page with the arm 10 cm too low
    const answer = await route.fetch();
    const body = (await answer.text()).replace(/arm:\{at:\[0,0,\.4\]/, () => { changed++; return "arm:{at:[0,0,.3]"; });
    await route.fulfill({ response: answer, body });
  });
  await open(page);
  expect(changed).toBe(1);
  await press(page, "로봇에게 맡기기");
  await press(page, "끝까지 건너뛰기");
  await expect(said(page)).toHaveText("상자가 6번 수납장 안에 놓이지 않았습니다. 지금 맡기면 6번에 넣습니다.", soon);
  await expect(number(page, 6)).toHaveText("6150mm");
});

test("a visitor fills and empties the bins, and the robot follows", async ({ intro }) => {
  await press(intro, "6번 채우기");
  await expect(number(intro, 6)).toHaveText("6참");
  await expect(said(intro)).toHaveText("지금 맡기면 8번에 넣습니다.");
  await expect.poll(() => boxIn(intro, 6)).toBeGreaterThan(FULL);
  await press(intro, "로봇에게 맡기기");
  await press(intro, "끝까지 건너뛰기");
  await expect(said(intro)).toHaveText("8번 수납장에 넣었습니다. 지금 맡기면 7번에 넣습니다.", soon);
  await press(intro, "6번 비우기");
  await expect(number(intro, 6)).toHaveText("6150mm");
  await expect(said(intro)).toHaveText("지금 맡기면 6번에 넣습니다.");
  await expect.poll(() => boxIn(intro, 6)).toBeLessThan(20);
});

test("falling boxes come to rest on the floors of the bins", async ({ intro }) => {
  for (const bin of [6, 7, 8]) await press(intro, `${bin}번 채우기`);
  await expect(said(intro)).toHaveText("세 곳이 모두 찼습니다. 지금 맡기면 집지 않고 멈춥니다.");
  // A box that sinks into the thin floor of bin 8 shows 1,600 pixels, and one on it 2,300.
  for (const bin of [6, 8]) await expect.poll(() => boxIn(intro, bin)).toBeGreaterThan(2000);
});

test("a press on a bin in the scene works like its button, and a drag turns the view", async ({ intro }) => {
  const { x, y, width } = await number(intro, 6).boundingBox();
  const middle = [x + width / 2, y - 45];
  await intro.mouse.click(...middle);
  await expect(button(intro, "6번 비우기")).toBeVisible();
  await intro.mouse.click(...middle);
  await expect(button(intro, "6번 채우기")).toBeVisible();
  for (const way of [[20], [120, 0], [90]]) { // the first ends on the same bin, the second where it began
    await intro.mouse.move(...middle);
    await intro.mouse.down();
    for (const far of way) await intro.mouse.move(middle[0] + far, middle[1], { steps: 6 });
    await intro.mouse.up();
    // A box would change this at once, but only after the click has arrived.
    await intro.evaluate(() => new Promise((done) => setTimeout(done, 50)));
    await expect(button(intro, "6번 채우기")).toBeVisible();
  }
  await expect.poll(async () => Math.abs((await number(intro, 6).boundingBox()).x - x)).toBeGreaterThan(20);
  // The numbers belong to the last picture, not to the one before it: drawing again moves nothing.
  const { x: last } = await number(intro, 6).boundingBox();
  await press(intro, "7번 채우기");
  await expect(number(intro, 7)).toHaveText("7참");
  expect((await number(intro, 6).boundingBox()).x).toBeCloseTo(last, 1);
  await press(intro, "처음으로");
  await expect.poll(async () => (await number(intro, 6).boundingBox()).x).toBeCloseTo(x, 0);
});

test("starting again in the middle of a move brings everything back", async ({ intro }) => {
  const canvas = intro.locator("canvas");
  const before = await canvas.screenshot();
  await press(intro, "7번 채우기");
  await press(intro, "로봇에게 맡기기");
  await expect(intro.locator("[aria-current=step]")).toHaveText("운반", slow);
  expect(await count(intro, before, await canvas.screenshot())).toBeGreaterThan(0.01);
  await press(intro, "처음으로");
  await expect(said(intro)).toHaveText("지금 맡기면 6번에 넣습니다.");
  await expect(intro.locator("[aria-current=step]")).toHaveCount(0);
  await expect.poll(async () => count(intro, before, await canvas.screenshot())).toBeLessThan(0.001);
});

test("an impatient double click does not skip the move", async ({ intro }) => {
  await button(intro, "로봇에게 맡기기").dblclick();
  await expect(said(intro)).toHaveText(/^(사진을 찍어|빈 곳 가운데 6번)/);
  await expect(button(intro, "끝까지 건너뛰기")).toBeVisible();
});

test("who asked for less motion sees the result at once", async ({ intro }) => {
  await intro.emulateMedia({ reducedMotion: "reduce" });
  await press(intro, "로봇에게 맡기기");
  await expect(said(intro)).toHaveText("6번 수납장에 넣었습니다. 지금 맡기면 8번에 넣습니다.", soon);
});

const HINTS = { 카메라: "650mm", "상판 마커": "네 개", "수납장 번호": "테두리", "바닥 격자": "36칸", 집게: "맨 위 상자" };
const tip = (page) => page.getByRole("tooltip");

async function expectInside(page) {
  const [inner, outer] = [await tip(page).boundingBox(), await page.locator(".stage").boundingBox()];
  expect(inner.x).toBeGreaterThanOrEqual(outer.x);
  expect(inner.y).toBeGreaterThanOrEqual(outer.y);
  expect(inner.x + inner.width).toBeLessThanOrEqual(outer.x + outer.width);
  expect(inner.y + inner.height).toBeLessThanOrEqual(outer.y + outer.height);
}

test("the explanation of the camera shows what it sees", async ({ intro }) => {
  // Hidden marks would lose the mouse, and the explanation would close.
  const look = () => intro.locator("canvas").screenshot({ style: ".labels { opacity: 0 }" });
  const before = await look();
  await button(intro, "카메라").hover();
  await expect.poll(async () => count(intro, before, await look())).toBeGreaterThan(0.1);
});

test("each explanation opens with a mouse and with the keyboard", async ({ intro }) => {
  for (const [name, words] of Object.entries(HINTS)) {
    await button(intro, name).hover();
    await expect(tip(intro)).toContainText(words);
    await expectInside(intro);
    // The mouse can go to the text, to read or to select it.
    const { x, y, width, height } = await tip(intro).boundingBox();
    await intro.mouse.move(x + width / 2, y + height / 2, { steps: 12 });
    await expect(tip(intro)).toBeVisible();
    await intro.mouse.move(5, 5);
    await expect(tip(intro)).toHaveCount(0);
  }
  await button(intro, "로봇에게 맡기기").focus();
  await intro.keyboard.press("Shift+Tab");
  for (const name of Object.keys(HINTS).reverse()) {
    await expect(button(intro, name)).toBeFocused();
    await expect(tip(intro)).toContainText(name);
    await expect(button(intro, name)).toHaveAccessibleDescription(new RegExp(HINTS[name]));
    await intro.keyboard.press("Escape");
    await expect(tip(intro)).toHaveCount(0);
    await intro.keyboard.press("Enter");
    await expect(tip(intro)).toHaveCount(1);
    await intro.keyboard.press("Shift+Tab");
  }
  await expect(tip(intro)).toHaveCount(0);
});

test("the keyboard stays inside the scene after zooming in", async ({ intro }) => {
  const stage = await intro.locator(".stage").boundingBox();
  await intro.mouse.move(stage.x + 60, stage.y + 60);
  for (let i = 0; i < 20; i++) await intro.mouse.wheel(0, -90);
  await expect(button(intro, "카메라")).toBeHidden();
  await button(intro, "로봇에게 맡기기").focus();
  const reached = [];
  for (let i = 0; i < Object.keys(HINTS).length; i++) {
    await intro.keyboard.press("Shift+Tab");
    const { name, inside, scrolled } = await intro.evaluate(() => {
      const [stage, focus] = [document.querySelector(".stage"), document.activeElement];
      const [outer, inner] = [stage, focus].map((one) => one.getBoundingClientRect());
      const [x, y] = [inner.x + inner.width / 2, inner.y + inner.height / 2];
      return {
        name: stage.contains(focus) && focus.ariaLabel,
        inside: x >= outer.left && x <= outer.right && y >= outer.top && y <= outer.bottom,
        scrolled: stage.scrollTop + stage.scrollLeft,
      };
    });
    if (!name) break;
    reached.push(name);
    expect({ name, inside, scrolled }).toEqual({ name, inside: true, scrolled: 0 });
  }
  expect(reached.length).toBeGreaterThan(0);
  expect(reached.length).toBeLessThan(Object.keys(HINTS).length);
});

test("an explanation stays beside the gripper and inside a narrow scene in every picture of a move", async ({ intro }) => {
  await intro.setViewportSize({ width: 390, height: 860 });
  await button(intro, "로봇에게 맡기기").focus();
  await intro.keyboard.press("Shift+Tab");
  await expect(tip(intro)).toContainText("집게");
  await intro.evaluate(() => {
    window.seen = [];
    const read = () => {
      const [dot, arrow, text, stage] = [".hint[data-open] button", ".tip i", ".tip", ".stage"].map((one) => document.querySelector(one).getBoundingClientRect());
      window.seen.push({
        x: dot.x,
        across: Math.abs(arrow.x + arrow.width / 2 - dot.x - dot.width / 2),
        away: Math.min(Math.abs(arrow.top - dot.bottom), Math.abs(arrow.bottom - dot.top)),
        out: Math.max(stage.left - text.left, stage.top - text.top, text.right - stage.right, text.bottom - stage.bottom),
      });
      // A slow computer draws four pictures a second, and the arm goes far between them.
      const end = performance.now() + 200;
      while (performance.now() < end);
      requestAnimationFrame(read);
    };
    requestAnimationFrame(read);
  });
  await button(intro, "로봇에게 맡기기").dispatchEvent("click");
  await expect(said(intro)).toHaveText("6번 수납장에 넣었습니다. 지금 맡기면 8번에 넣습니다.", slow);
  const seen = await intro.evaluate(() => window.seen);
  const most = (what) => Math.max(...seen.map((one) => one[what]));
  expect(most("x") - Math.min(...seen.map(({ x }) => x))).toBeGreaterThan(25);
  expect(most("across")).toBeLessThan(6);
  expect(most("away")).toBeLessThan(12);
  expect(most("out")).toBeLessThanOrEqual(0);
});

test("a finger reads the explanations, turns the view and still scrolls the page", async ({ browser }) => {
  const page = await browser.newPage({ ...devices["iPhone 13"], defaultBrowserType: undefined });
  // Safari gives no focus to a button that a finger touches, so losing it closes nothing there.
  await page.addInitScript(() => addEventListener("mousedown", (event) => event.preventDefault(), true));
  await open(page);
  for (const [name, words] of Object.entries(HINTS)) {
    await button(page, name).tap();
    await expect(tip(page)).toContainText(words);
    await expectInside(page);
    await tip(page).tap();
    await expect(tip(page)).toHaveCount(0);
    for (const open of [1, 0]) {
      await button(page, name).tap();
      await expect(tip(page)).toHaveCount(open);
    }
  }
  const cdp = await page.context().newCDPSession(page);
  const send = (type, ...touchPoints) => cdp.send("Input.dispatchTouchEvent", { type, touchPoints });
  const swipe = async (...path) => {
    const box = await page.locator(".stage").boundingBox();
    // The page may have glided on. A finger can only touch what the window still shows of the scene.
    const [x, y] = [box.x + box.width * 0.6, Math.max(box.y + box.height * 0.3, 40)];
    await send("touchStart", { x, y });
    for (const [right, down] of path) await send("touchMove", { x: x + right, y: y + down });
    await send("touchEnd");
  };
  const place = async () => {
    const [bin, stage] = [await number(page, 6).boundingBox(), await page.locator(".stage").boundingBox()];
    return [bin.x - stage.x, bin.y - stage.y];
  };
  const top = () => page.evaluate(() => scrollY);
  const start = await place();
  await swipe([-3, -12], [-6, -30], [-9, -80], [-12, -150]); // a thumb never goes straight up
  await expect.poll(top).toBeGreaterThan(50);
  let last;
  await expect.poll(async () => last === (last = await top())).toBe(true); // the page glides on
  expect((await place()).map(Math.round)).toEqual(start.map(Math.round));
  await swipe([-20, 1], [-50, 3], [-90, 4]);
  await expect.poll(async () => Math.abs((await place())[0] - start[0])).toBeGreaterThan(15);
  await page.close();
});

test("everything fits on narrow and wide screens", async ({ intro }) => {
  for (const [width, height] of [[280, 650], [320, 570], [390, 800], [701, 700], [720, 700], [768, 1024], [844, 390], [912, 1368], [1024, 700], [1024, 1366]]) {
    await intro.setViewportSize({ width, height });
    await expect.poll(() => intro.evaluate(() => document.documentElement.scrollWidth - innerWidth)).toBe(0);
    // The scene and its marks follow when it is drawn in the new size.
    await expect.poll(() => intro.evaluate((width) => {
      const [stage, canvas, ...marks] = [".stage", "canvas", ".number", ".hint"].flatMap(
        (one) => [...document.querySelectorAll(one)].map((element) => element.getBoundingClientRect()));
      const space = marks.map(({ left, top, right, bottom }) =>
        Math.min(left - stage.left, top - stage.top, stage.right - right, stage.bottom - bottom));
      return { big: canvas.width > 0.45 * width && canvas.height > 270, space: Math.min(...space) > 8 };
    }, width)).toEqual({ big: true, space: true });
  }
});

test("the page says why it shows no scene", async ({ browser }) => {
  const page = await browser.newPage();
  await page.addInitScript(() => { HTMLCanvasElement.prototype.getContext = () => null; });
  await page.goto("/");
  await expect(page.getByRole("alert")).toContainText("WebGL 2를 지원하는 브라우저");
  await page.close();
  const other = await browser.newPage();
  await other.route("**/*.stl", (route) => route.abort());
  await other.goto("/");
  await expect(other.getByRole("alert")).toContainText("Scene을 불러오지 못했습니다.");
  await other.close();
});

test("the licences go where the built pages go", async ({ intro, request }) => {
  await intro.getByText("SO-101 모델의 라이선스").click();
  const licence = await readFile(new URL("../../../models/robotstudio_so101/LICENSE", import.meta.url), "utf8");
  expect(await intro.locator(".licence pre").textContent()).toBe(licence);
  await expect(intro.locator(".licence pre")).toBeVisible();
  const { dependencies } = JSON.parse(await readFile(new URL("../package.json", import.meta.url), "utf8"));
  const packages = await (await request.get("licenses.md")).text();
  for (const name of Object.keys(dependencies)) expect(packages).toContain(name);
});
