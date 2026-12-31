// The handle below a pane that makes it higher or lower: the terminal of the log page and the settings of the evaluations.
// The one between two columns needs a run beside its log, so run.spec.mjs has it.
import { devices, expect, test as base } from "@playwright/test";
import { contrast } from "./contrast.mjs";
import { pull } from "./pull.mjs";

const PANES = {
  log: { address: "/log.html#day12", name: "터미널 높이", pane: "#terminal", text: ".xterm-rows span", inside: "실행 로그, 읽기 전용", below: "[role=search]", space: 12 },
  eval: { address: "/eval.html#day13/v10_same_layout", name: "설정 파일 높이", pane: "#settings", text: ".cm-line", inside: "설정 파일 내용", below: "footer", space: 30 },
};
const phone = { ...devices["iPhone 13"], defaultBrowserType: undefined };
const REST = 96; // px of the window that no pane takes
const [LEAST, LOW] = [160, 260]; // px. In a window that is very low a pane may still get so high

async function open(page, { address, text, name }) {
  await page.goto("about:blank");
  await page.goto(address);
  await expect(page.locator(text).first()).toBeVisible();
  const handle = page.getByRole("separator", { name });
  await handle.click({ trial: true }); // when nothing moves any more
  return handle;
}
const heightOf = (page, { pane }) => page.locator(pane).evaluate((one) => one.offsetHeight);
// The height that the style sheet gives a pane in this window, as long as nobody has chosen another one.
const firstHeight = {
  log: (high) => Math.min(Math.max(220, high - 434), 560), // with the row of buttons for the episodes that failed
  eval: (high) => Math.round(Math.min(440, 0.62 * high)) + 2,
};
const kept = (page) => page.evaluate(() => Object.keys(localStorage).length);
const test = base.extend({
  page: async ({ page }, use) => {
    const problems = [];
    page.on("pageerror", (error) => problems.push(error.message));
    page.on("console", (message) => { if (["error", "warning"].includes(message.type())) problems.push(message.text()); });
    await page.setViewportSize({ width: 1280, height: 860 });
    await use(page);
    expect(problems).toEqual([]);
  },
});

for (const [id, one] of Object.entries(PANES)) {
  test(`a mouse makes the pane higher and lower, and a double click brings its first height back: ${id}`, async ({ page }) => {
    const handle = await open(page, one), first = firstHeight[id](860), is = (height) => async () => {
      await expect.poll(() => heightOf(page, one), `${height}`).toBe(height);
      await expect(handle).toHaveAttribute("aria-valuenow", `${height}`);
    };
    await is(first)();
    // The hand goes far away from the handle, and the pane does not go on where it has an end.
    await pull(page, handle, [0, 90, is(first + 90)], [300, 5000, is(860 - REST)], [-200, -5000, is(LEAST)], [0, -70, is(first - 70)]);
    await handle.hover({ position: { x: 90, y: 3 } }); // nobody holds it any more
    await is(first - 70)();
    // The text has all of the pane, and the whole rows of the terminal do.
    const [inside, row] = await page.locator(one.pane).evaluate((pane) => {
      const rows = pane.querySelectorAll(".xterm-rows > div"), box = (pane.querySelector(".xterm-screen") ?? pane.querySelector(".cm-scroller")).getBoundingClientRect();
      return [box.height, rows[0]?.getBoundingClientRect().height ?? 0];
    });
    expect(inside).toBeLessThanOrEqual(first - 70);
    expect(inside).toBeGreaterThan(first - 70 - 21 - row);
    await handle.dblclick();
    await is(first)();
    // Now it goes with the window again.
    await page.setViewportSize({ width: 1280, height: 640 });
    await is(firstHeight[id](640))();
    expect(firstHeight[id](640)).toBeLessThan(first);
    // Only the first button of the mouse moves it.
    const { x, y } = await handle.boundingBox();
    await page.mouse.move(x + 200, y + 12);
    await page.mouse.down({ button: "middle" });
    await page.mouse.move(x + 200, y - 60, { steps: 3 });
    await page.mouse.up({ button: "middle" });
    await is(firstHeight[id](640))();
    if (id !== "log") return;
    // What stands above it changes as well.
    await page.setViewportSize({ width: 1280, height: 860 });
    await page.locator(".troubled button").first().click();
    await is(860 - 486)();
  });

  test(`the keyboard moves the handle as well: ${id}`, async ({ page }) => {
    const handle = await open(page, one), first = firstHeight[id](860), press = async (key, height) => {
      await page.keyboard.press(key);
      await expect.poll(() => heightOf(page, one), key).toBe(height);
      await expect(handle).toHaveAttribute("aria-valuenow", `${height}`);
      await expect(handle).toBeInViewport({ ratio: 1 }); // whoever moves it still sees it
    };
    await page.getByRole("textbox", { name: one.inside }).focus();
    await page.keyboard.press("Tab");
    await expect(handle).toBeFocused();
    await expect(handle).toHaveCSS("outline-style", "solid");
    await expect(handle).toHaveAttribute("aria-orientation", "horizontal");
    await expect(page.locator(one.pane)).toHaveId(await handle.getAttribute("aria-controls"));
    await expect(handle).toHaveAttribute("aria-valuemin", `${LEAST}`);
    await expect(handle).toHaveAttribute("aria-valuemax", `${860 - REST}`);
    await expect(handle).toHaveAttribute("aria-valuetext", `${first}픽셀`);
    await expect(handle).toHaveAccessibleDescription(/방향키.*Enter/); // it says how
    const before = await page.evaluate(() => scrollY);
    await press("ArrowUp", first - 40);
    await press("ArrowDown", first);
    await press("ArrowDown", first + 40);
    if (id === "log") expect(await page.evaluate(() => scrollY)).toBe(before); // the keys do not move the page
    await press("End", 860 - REST);
    await press("ArrowDown", 860 - REST);
    await press("Home", LEAST);
    await press("ArrowUp", LEAST);
    await page.setViewportSize({ width: 1280, height: 760 }); // the pane stays, but it could not get so high any more
    await expect(handle).toHaveAttribute("aria-valuemax", `${760 - REST}`);
    await page.setViewportSize({ width: 1280, height: 860 });
    await press("Enter", first);
    expect(await kept(page)).toBe(0);
    // With another key they belong to the browser. Alt and an arrow go back to the page before.
    await page.keyboard.press("Control+Home");
    await expect.poll(() => page.evaluate(() => scrollY)).toBe(0);
    expect(await heightOf(page, one)).toBe(first);
  });

  test(`a height stays for the next visit, and fits in a lower window: ${id}`, async ({ page }) => {
    await page.setViewportSize({ width: 1280, height: 1000 });
    let handle = await open(page, one);
    await pull(page, handle, [25, 0]); // a press chooses nothing, and neither does a hand that only goes sideways
    expect(await kept(page)).toBe(0);
    const first = firstHeight[id](1000), is = async (height, most) => {
      await expect.poll(() => heightOf(page, one)).toBe(height);
      await expect(handle).toHaveAttribute("aria-valuenow", `${height}`);
      await expect(handle).toHaveAttribute("aria-valuemax", `${most}`);
    };
    await is(first, 1000 - REST);
    await pull(page, handle, [0, 200]);
    await is(first + 200, 1000 - REST);
    handle = await open(page, one);
    await is(first + 200, 1000 - REST);
    for (const height of [300, 600]) {
      await page.setViewportSize({ width: 1280, height });
      await is(Math.max(LOW, height - REST), Math.max(LOW, height - REST));
    }
    handle = await open(page, one); // in a window that is low from the beginning
    await is(600 - REST, 600 - REST);
    await page.setViewportSize({ width: 1280, height: 1000 });
    await is(first + 200, 1000 - REST);
    await handle.dblclick();
    await is(first, 1000 - REST);
    handle = await open(page, one);
    await is(first, 1000 - REST);
  });

  test(`a stored height that makes no sense is left out, and so is a browser that stores nothing: ${id}`, async ({ page }) => {
    let handle = await open(page, one);
    await handle.press("ArrowDown");
    const first = firstHeight[id](860), [key] = await page.evaluate(() => Object.keys(localStorage));
    for (const broken of ["", "high", "NaN", "-400", "12", "Infinity", "99999999", "[400]", '{"height":400}']) {
      await page.evaluate(([key, broken]) => localStorage.setItem(key, broken), [key, broken]);
      handle = await open(page, one);
      expect(await heightOf(page, one), broken).toBe(first);
    }
    await page.addInitScript(() => { // as when somebody has forbidden all data of the page
      Object.defineProperty(window, "localStorage", { get() { throw new DOMException("Access is denied", "SecurityError"); } });
    });
    handle = await open(page, one);
    expect(await heightOf(page, one)).toBe(first);
    await pull(page, handle, [0, -50]);
    await expect.poll(() => heightOf(page, one)).toBe(first - 50);
    await handle.press("Enter");
    await expect.poll(() => heightOf(page, one)).toBe(first);
  });

  test(`the handle is there for every eye and every hand, and takes no room: ${id}`, async ({ page }) => {
    const handle = await open(page, one);
    const look = () => handle.evaluate((one, [pane, below]) => {
      const { left, width, top } = one.getBoundingClientRect(), grip = getComputedStyle(one, "::before");
      const taken = Array.from({ length: 60 }, (_, i) => document.elementFromPoint(left + width / 3, top - 10 + i)).filter((there) => there === one).length;
      return {
        taken, whole: width === document.querySelector(pane).getBoundingClientRect().width,
        front: grip.borderTopColor, back: getComputedStyle(document.documentElement).backgroundColor, thick: 2 * parseFloat(grip.borderTopWidth), long: parseFloat(grip.width),
        space: Math.round(document.querySelector(below).getBoundingClientRect().top - document.querySelector(pane).getBoundingClientRect().bottom),
      };
    }, [one.pane, one.below]);
    await page.mouse.move(5, 5);
    for (const forcedColors of ["none", "active"]) { // the second one is a contrast theme of Windows
      await page.emulateMedia({ forcedColors });
      const { taken, whole, front, back, thick, long, space } = await look();
      expect([taken >= 24, whole, space]).toEqual([true, true, one.space]);
      expect([thick >= 4, long >= 40]).toEqual([true, true]);
      expect(contrast(front, back)).toBeGreaterThan(3); // it is no text
    }
    await page.emulateMedia({ forcedColors: "none" });
    await expect(handle).toHaveCSS("cursor", "ns-resize");
    const { front } = await look();
    await handle.hover();
    expect((await look()).front).not.toBe(front); // it answers
  });
}

test("a reader keeps the first line of the settings while they get another height", async ({ page }) => {
  const handle = await open(page, PANES.eval), scroller = page.locator(".cm-scroller");
  const first = () => scroller.evaluate((one) => {
    const { top } = one.getBoundingClientRect(), line = [...one.querySelectorAll(".cm-line")].find((line) => line.getBoundingClientRect().bottom > top + 3);
    return [line.textContent, Math.round(line.getBoundingClientRect().top - top)];
  });
  for (const down of [0, 777, 3000]) {
    await scroller.evaluate((one, down) => { one.scrollTop = down; }, down);
    let before;
    const same = async () => {
      await page.evaluate(async () => { for (let i = 0; i < 6; i++) await new Promise(requestAnimationFrame); }); // CodeMirror measures and draws its lines in one of the next pictures
      await expect.poll(first, { message: `${down}`, timeout: 2000 }).toEqual(before);
    };
    await expect(async () => { before = await first(); await same(); }).toPass();
    await pull(page, handle, [0, -150, same], [0, 120, same], [0, 0, same]);
  }
});

test("a finger moves the handle of the settings, and the page stays", async ({ browser }) => {
  const page = await browser.newPage(phone), handle = await open(page, PANES.eval);
  const { x, y, width, height } = await handle.boundingBox(), first = await heightOf(page, PANES.eval), at = await page.evaluate(() => scrollY);
  const touch = await page.context().newCDPSession(page);
  const send = (type, right, down) => touch.send("Input.dispatchTouchEvent", { type, touchPoints: right === undefined ? [] : [{ x: x + width / 2 + right, y: y + height / 2 + down }] });
  await send("touchStart", 0, 0);
  for (let step = 1; step <= 7; step++) await send("touchMove", 3 * step, 10 * step);
  await expect.poll(() => heightOf(page, PANES.eval)).toBe(first + 70);
  for (let step = 1; step <= 5; step++) await send("touchMove", 21, 70 - 10 * step);
  await send("touchEnd");
  await expect.poll(() => heightOf(page, PANES.eval)).toBe(first + 20);
  expect(await page.evaluate(() => scrollY)).toBe(at);
  // Everywhere else a finger moves the page or what is in it, as before.
  expect(await page.evaluate(() => [...document.querySelectorAll("*")].filter((one) => getComputedStyle(one).touchAction !== "auto").map((one) => one.className))).toEqual(["handle"]);
  await handle.tap();
  await handle.tap();
  await expect.poll(() => heightOf(page, PANES.eval)).toBe(first);
  await page.close();
});

test("a terminal that is as high as its log has no handle", async ({ browser }) => {
  const page = await browser.newPage(phone);
  await page.addInitScript(() => localStorage.setItem("robo-cleaner.log.height", "300")); // from a day with a mouse
  await page.goto(PANES.log.address);
  await expect.poll(() => heightOf(page, PANES.log)).toBeGreaterThan(2000);
  await expect(page.getByRole("separator")).toHaveCount(0);
  await page.close();
});
