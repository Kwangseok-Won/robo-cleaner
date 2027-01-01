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
    await pull(page, handle, [0, 60, is(first + 60)], [-200, -5000, is(LEAST)], [300, 5000, is(860 - REST)]);
    await pull(page, handle, [0, first - 70 - (860 - REST), is(first - 70)]);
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
    expect(await page.evaluate(() => getSelection().type)).toBe("None"); // and nothing of the page is marked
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

  test(`the handle stays under the hand, and at the edge of the window the page goes on: ${id}`, async ({ page }) => {
    const handle = await open(page, one), first = firstHeight[id](860), most = 860 - REST, height = () => heightOf(page, one);
    await page.evaluate(() => scrollTo(0, 1e6)); // where the page would slide down as soon as it got shorter
    const middle = () => handle.evaluate((one) => { const { top, bottom } = one.getBoundingClientRect(); return (top + bottom) / 2; });
    let from = await middle();
    const at = (y) => expect.poll(async () => Math.abs(await middle() - y), `${y}`).toBeLessThan(1);
    const under = (down) => [0, down, async () => {
      await expect.poll(height, `${down}`).toBe(first + down);
      await at(from + down);
    }];
    await pull(page, handle, under(50), under(-40), under(-230), under(-90));
    const end = () => page.evaluate(() => Math.round(document.documentElement.scrollHeight - Math.max(innerHeight, document.querySelector("footer").getBoundingClientRect().bottom + scrollY)));
    expect(await end()).toBeCloseTo(0); // no empty room stays below the page
    // No hand gets below a window that fills the screen. After a pull to its edge the handle can be taken again.
    from = await middle();
    await pull(page, handle, [0, 859 - from]);
    await expect(handle).toBeInViewport({ ratio: 1 });
    // And as long as the hand stays there the pane grows. The handle is under it in every picture, and does not tremble.
    from = await middle();
    const growing = async () => {
      await at(859);
      expect(await page.evaluate((most) => new Promise((done) => {
        const handle = document.querySelector(".handle"), away = [];
        requestAnimationFrame(function look() {
          const { top, bottom } = handle.getBoundingClientRect();
          if (handle.previousElementSibling.offsetHeight === most || away.length > 600) return done(Math.max(...away));
          away.push(Math.abs((top + bottom) / 2 - 859));
          requestAnimationFrame(look);
        });
      }), most)).toBeLessThan(1);
    };
    const grown = async () => {
      await expect.poll(height).toBe(most);
      await page.waitForTimeout(200);
      expect(await middle()).toBeGreaterThan(830); // the page goes no further than it has to
    };
    await pull(page, handle, [0, 859 - from, growing], [0, 700 - from, () => at(700)], [0, 859 - from, grown]);
    await expect(handle).toBeInViewport({ ratio: 1 });
    expect(await end()).toBeCloseTo(0);
  });

  test(`what is marked on the page does not stop a pull, and neither does a click right before it: ${id}`, async ({ page }) => {
    const handle = await open(page, one), first = firstHeight[id](860), is = (height) => expect.poll(() => heightOf(page, one)).toBe(height);
    await page.locator("h1").click();
    await page.keyboard.press("ControlOrMeta+a"); // as for copying all of it
    expect((await page.evaluate(() => getSelection().toString())).length).toBeGreaterThan(200);
    await handle.scrollIntoViewIfNeeded();
    await pull(page, handle, [0, -100]);
    await is(first - 100);
    // The browser takes a click and the pull behind it for a double click. A hand may tremble in one that is meant as such.
    for (const [down, height] of [[-60, first - 160], [2, first]]) {
      const { x, y, width } = await handle.boundingBox(), at = [x + width / 2, y + 12];
      await page.mouse.click(...at);
      await page.mouse.down({ clickCount: 2 });
      await page.mouse.move(at[0], at[1] + down, { steps: 3 });
      await page.mouse.up({ clickCount: 2 });
      await is(height);
    }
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
    for (const other of ["Alt+ArrowUp", "Alt+Home", "Meta+ArrowUp", "Control+ArrowUp", "Control+Home"]) await page.keyboard.press(other);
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
    await pull(page, handle, [0, 5000]);
    await is(1000 - REST, 1000 - REST);
    handle = await open(page, one);
    await is(1000 - REST, 1000 - REST);
    for (const height of [300, 600]) {
      await page.setViewportSize({ width: 1280, height });
      await is(Math.max(LOW, height - REST), Math.max(LOW, height - REST));
    }
    handle = await open(page, one); // in a window that is low from the beginning
    await is(600 - REST, 600 - REST);
    // End can reach the handle before the page has announced the new limit.
    await handle.press("Home");
    await is(LEAST, 600 - REST);
    await handle.evaluate((one) => {
      addEventListener("resize", () => one.dispatchEvent(new KeyboardEvent("keydown", { key: "End", bubbles: true, cancelable: true })), { capture: true, once: true });
    });
    await page.setViewportSize({ width: 1280, height: 1000 });
    await is(1000 - REST, 1000 - REST);
    await page.setViewportSize({ width: 1280, height: 600 });
    await is(600 - REST, 600 - REST);
    // Whoever moves it there begins with the height that is seen, and not with the one that was chosen before.
    for (const [act, less] of [[() => handle.press("ArrowUp"), 40], [() => pull(page, handle, [0, -60]), 60]]) {
      await page.setViewportSize({ width: 1280, height: 1000 });
      await handle.press("End");
      await is(1000 - REST, 1000 - REST);
      await page.setViewportSize({ width: 1280, height: 600 });
      await is(600 - REST, 600 - REST);
      await act();
      await is(600 - REST - less, 600 - REST);
    }
    await page.setViewportSize({ width: 1280, height: 1000 });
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
        onPage: top + parseFloat(grip.top) > document.querySelector(pane).getBoundingClientRect().bottom, // and not on the pane, which has another colour
        front: grip.borderTopColor, back: getComputedStyle(document.documentElement).backgroundColor, thick: 2 * parseFloat(grip.borderTopWidth), long: parseFloat(grip.width),
        space: Math.round(document.querySelector(below).getBoundingClientRect().top - document.querySelector(pane).getBoundingClientRect().bottom),
      };
    }, [one.pane, one.below]);
    await page.mouse.move(5, 5);
    for (const forcedColors of ["none", "active"]) { // the second one is a contrast theme of Windows
      await page.emulateMedia({ forcedColors });
      const { taken, whole, onPage, front, back, thick, long, space } = await look();
      expect([taken >= 24, whole, onPage, space]).toEqual([true, true, true, one.space]);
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

test("the grip of the terminal lies on no outline, whatever has the focus", async ({ page }) => {
  await open(page, PANES.log);
  await page.setViewportSize({ width: 420, height: 860 }); // the search field is right below it here
  const look = () => page.evaluate(() => {
    const handle = document.querySelector(".handle"), { top, borderTopWidth, borderBottomWidth } = getComputedStyle(handle, "::before"), upper = handle.getBoundingClientRect().top + parseFloat(top);
    const [screen, search] = [".screen", "#sought"].map((one) => {
      const part = document.querySelector(one), { outlineStyle, outlineWidth, outlineOffset } = getComputedStyle(part), wide = outlineStyle === "none" ? 0 : parseFloat(outlineWidth) + parseFloat(outlineOffset);
      return { focus: wide > 0, top: part.getBoundingClientRect().top - wide, bottom: part.getBoundingClientRect().bottom + wide };
    });
    return { focus: [screen.focus, search.focus], above: upper - screen.bottom, below: search.top - upper - parseFloat(borderTopWidth) - parseFloat(borderBottomWidth) };
  });
  for (const [name, focus] of [[PANES.log.inside, [true, false]], ["찾기", [false, true]]]) {
    await page.getByLabel(name).focus();
    const { above, below, ...now } = await look();
    expect(now).toEqual({ focus });
    expect(above, name).toBeGreaterThan(0.5);
    expect(below, name).toBeGreaterThan(-0.5);
  }
});

test("the terminal and the settings keep heights of their own", async ({ page }) => {
  for (const [id, other] of [["log", "eval"], ["eval", "log"]]) {
    const handle = await open(page, PANES[id]);
    await handle.press("ArrowDown");
    await expect.poll(() => heightOf(page, PANES[id])).toBe(firstHeight[id](860) + 40);
    await open(page, PANES[other]);
    expect(await heightOf(page, PANES[other])).toBe(firstHeight[other](860));
    await page.evaluate(() => localStorage.clear());
  }
});

test("the keys and the handle use the small viewport even when the address bar is out of sight", async ({ browser }) => {
  const page = await browser.newPage(phone);
  // The browser reports more room than 100svh when its controls go away.
  await page.addInitScript(() => Object.defineProperty(window, "innerHeight", { get: () => document.documentElement.clientHeight + 100 }));
  await page.setViewportSize({ width: 390, height: 600 });
  const handle = await open(page, PANES.eval), most = 600 - REST;
  await expect(handle).toHaveAttribute("aria-valuemax", `${most}`);
  await handle.press("End");
  await expect(handle).toHaveAttribute("aria-valuenow", `${most}`);
  expect(await heightOf(page, PANES.eval)).toBe(most);
  await page.setViewportSize({ width: 390, height: 900 }); // what was chosen there must stay
  await expect(handle).toHaveAttribute("aria-valuemax", `${900 - REST}`);
  expect(await heightOf(page, PANES.eval)).toBe(most);
  await page.close();
});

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
  expect(height).toBeGreaterThanOrEqual(40); // a finger is thicker than a mouse
  const touch = await page.context().newCDPSession(page);
  const send = (type, ...fingers) => touch.send("Input.dispatchTouchEvent", { type, touchPoints: fingers.map(([right, down], id) => ({ x: x + width / 2 + right, y: y + height / 2 + down, id })) });
  await send("touchStart", [0, 0]);
  for (let step = 1; step <= 4; step++) await send("touchMove", [3 * step, 10 * step]);
  await expect.poll(() => heightOf(page, PANES.eval)).toBe(first + 40);
  for (let step = 1; step <= 4; step++) await send("touchMove", [12, 40 - 5 * step]);
  await expect.poll(() => heightOf(page, PANES.eval)).toBe(first + 20);
  // Another finger on the handle changes nothing as long as the first one holds it.
  await handle.evaluate((one) => {
    one.addEventListener("gotpointercapture", ({ pointerId }) => one.releasePointerCapture(pointerId), { once: true });
    one.addEventListener("lostpointercapture", ({ isPrimary }) => { if (!isPrimary) one.dataset.released = "yes"; });
  });
  await send("touchStart", [12, 20], [90, 20]);
  for (let step = 1; step <= 4; step++) await send("touchMove", [12, 20], [90, 20 - 20 * step]);
  await expect(handle).toHaveAttribute("data-released", "yes");
  expect(await heightOf(page, PANES.eval)).toBe(first + 20);
  await send("touchMove", [12, 40], [90, -60]); // the first finger takes it back to where it was, still in sight
  await send("touchEnd");
  await page.waitForTimeout(100);
  expect(await heightOf(page, PANES.eval)).toBe(first + 40);
  expect(await page.evaluate(() => scrollY)).toBe(at);
  // Everywhere else a finger moves the page or what is in it, as before.
  expect(await page.evaluate(() => [...document.querySelectorAll("*")].filter((one) => getComputedStyle(one).touchAction !== "auto").map((one) => one.className))).toEqual(["handle"]);
  await handle.tap();
  await handle.tap();
  await expect.poll(() => heightOf(page, PANES.eval)).toBe(first);
  await page.close();
});

test("nothing goes on by itself after a mouse and a finger have held the handle together", async ({ browser }) => {
  const page = await browser.newPage(phone), handle = await open(page, PANES.eval), touch = await page.context().newCDPSession(page);
  await handle.press("Home");
  await handle.evaluate((one) => scrollBy(0, one.getBoundingClientRect().bottom + 20 - innerHeight)); // a little above the edge
  const { x, y, height } = await handle.boundingBox(), high = page.viewportSize().height;
  const finger = (type, ...at) => touch.send("Input.dispatchTouchEvent", { type, touchPoints: at.map((down) => ({ x: x + 200, y: down })) });
  await page.mouse.move(x + 60, y + height / 2);
  await page.mouse.down();
  await finger("touchStart", y + height / 2);
  await finger("touchMove", high - 1); // there the pane goes on growing
  await finger("touchEnd");
  await page.mouse.up();
  await page.waitForTimeout(100);
  const left = await heightOf(page, PANES.eval);
  expect(left).toBeGreaterThan(LEAST);
  await page.waitForTimeout(300);
  expect(await heightOf(page, PANES.eval)).toBe(left);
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
