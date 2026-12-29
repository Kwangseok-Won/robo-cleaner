import { devices } from "@playwright/test";
import {
  compare, end, expect, expectTime, failure, press, seconds, slider, slow, stages, success, test,
} from "./viewer.mjs";

const chart = page => page.getByRole("img", { name: "상자 높이와 상자에 닿은 턱 수의 시간 그래프" });
const center = page => chart(page).evaluate(element => element.scrollIntoView({ block: "center" }));
const height = ({ box }) => 1000 * (box[2] - success.desk);
const tip = page => page.locator("#chart .tip");
const lines = async page => await tip(page).isVisible() ? (await tip(page).textContent()).split("\n") : [];
const expectSame = async page => // the tip and the views tell one sample
  expect(parseFloat((await lines(page))[0])).toBe(Number(await slider(page).inputValue()));

// Read the lines as a person does: values from the numbers beside them, names from the key.
const read = page => page.locator("#chart").evaluate(figure => {
  const svgs = [...figure.querySelectorAll("svg")];
  const scale = (svg, label, axis) => {
    const marks = [...svg.querySelectorAll(`[aria-label="${label}"] text`)]
      .map(text => [parseFloat(text.textContent), Number(text.getAttribute("transform").match(/[\d.]+/g)[axis])])
      .filter(([number]) => Number.isFinite(number));
    const [[a, from], [b, to]] = [marks[0], marks.at(-1)];
    return pixel => a + (pixel - from) / (to - from) * (b - a);
  };
  const names = new Map([...figure.querySelectorAll(".key")].map(
    key => [getComputedStyle(key, "::before").backgroundColor, key.textContent]));
  const time = scale(svgs[1], "x-axis tick label", 0);
  return svgs.map(svg => {
    const value = scale(svg, "text", 1);
    const points = text => [...text.matchAll(/([\d.]+),([\d.]+)/g)].map(([, x, y]) => [time(x), value(y)]);
    const lines = [...svg.querySelectorAll('[aria-label="line"] path')].map(
      path => [names.get(getComputedStyle(path).stroke), points(path.getAttribute("d"))]);
    // The name written at the end of a line belongs to the line that ends there.
    const ends = [...svg.querySelectorAll('[aria-label="text"] text')].map(
      text => [text.textContent, points(text.getAttribute("transform"))[0]]);
    return { lines: Object.fromEntries(lines), ends: Object.fromEntries(ends) };
  });
});

// Where a time is on the screen, from the first and the last number below the chart.
async function places(page) {
  const [[a, from], [b, to]] = await page.locator('#chart [aria-label="x-axis tick label"] text').evaluateAll(
    all => [all[0], all.at(-1)].map(text => {
      const { left, right } = text.getBoundingClientRect();
      return [parseFloat(text.textContent), (left + right) / 2];
    }));
  return { x: time => from + (time - a) / (b - a) * (to - from), time: x => a + (x - from) / (to - from) * (b - a) };
}

test("both charts have every sample of both episodes, also on a phone", async ({ viewer }) => {
  for (const width of [1280, 390]) {
    await viewer.setViewportSize({ width, height: 900 });
    const wide = await chart(viewer).evaluate(element => Math.floor(element.getBoundingClientRect().width));
    await expect(viewer.locator("#chart svg").first()).toHaveAttribute("width", String(wide));
    const charts = await read(viewer);
    for (const [i, title, value] of [
      [0, "상자 높이 · 상판 위 mm", height], [1, "상자에 닿은 턱 · 개", frame => frame.jaws]]) {
      const { lines, ends } = charts[i];
      expect(Object.keys(ends)).toContain(title);
      for (const [name, { frames }] of [["안착 성공", success], ["운반 실패", failure]]) {
        expect(lines[name]).toHaveLength(frames.length);
        const off = frames.map((frame, i) =>
          Math.max(Math.abs(lines[name][i][0] - frame.t), Math.abs(lines[name][i][1] - value(frame))));
        expect(Math.max(...off)).toBeLessThan(0.02);
        expect(ends[name]).toEqual(lines[name].at(-1).map(number => expect.closeTo(number, 1)));
      }
    }
  }
});

test("the sentence says until when both jaws touched the box", async ({ viewer }) => {
  const until = ({ frames }) => frames[frames.map(frame => frame.jaws).lastIndexOf(2) + 1].t;
  expect(until(failure)).toBe(failure.events.find(({ event }) => event === "stopped").sim_time_s);
  await expect(viewer.locator("#chart p")).toHaveText("두 턱이 함께 상자에 닿아 있던 때는 "
    + `성공이 ${seconds(until(success))}초, 실패가 ${seconds(until(failure))}초까지입니다.`);
});

test("each part of the chart can be seen", async ({ viewer }) => {
  await press(viewer, "실패 시점");
  await center(viewer);
  await viewer.mouse.move((await places(viewer)).x(3), (await chart(viewer).boundingBox()).y + 40);
  const whole = await chart(viewer).screenshot();
  // Take one part away at a time, and none at first. If nothing changes, nobody could see it.
  for (const part of ["none", "g[stroke-width='2'] path", "g[stroke-width='7'] path", "circle", "text", "line",
    ".now", ".tip", ".tip span"]) {
    const without = await chart(viewer).screenshot({ style: `#chart :is(${part}) { visibility: hidden }` });
    const seen = part === "none" ? "same" : "changed";
    expect([part, ...await compare(viewer, [whole], [without])]).toEqual([part, seen]);
  }
});

test("the line of now stays on the time of the slider", async ({ stopped }) => {
  const now = async () => {
    const { x, width } = await stopped.locator("#chart .now").boundingBox();
    return (await places(stopped)).time(x + width / 2);
  };
  for (const time of [0, failure.elapsed_s, end]) {
    await slider(stopped).fill(seconds(time));
    expect(await now()).toBeCloseTo(time, 2);
  }
  await press(stopped, "재생");
  await stopped.clock.fastForward(2000);
  await expectTime(stopped, 2);
  expect(await now()).toBeCloseTo(2, 2);
});

async function expectNear(page, time) {
  const value = async () => Number(await slider(page).inputValue());
  await expect.poll(async () => Math.abs(await value() - time)).toBeLessThan(0.01);
  await expectTime(page, await value());
}

test("a press or a drag on the chart stops the replay at that time", async ({ stopped }) => {
  const { mouse } = stopped, { x } = await places(stopped);
  const { y, height: tall } = await chart(stopped).boundingBox();
  const near = time => expectNear(stopped, time);
  await press(stopped, "재생");
  await mouse.move(x(2), y + tall / 3);
  await expect(stopped.getByRole("button", { name: "일시 정지", exact: true })).toBeVisible();
  await mouse.down();
  await stopped.clock.fastForward(1000);
  await near(2);
  await mouse.move(x(failure.elapsed_s), y + tall / 3);
  await near(failure.elapsed_s);
  await expectSame(stopped);
  await mouse.move(x(0) - 60, y + tall / 3);
  await near(0);
  await mouse.move(x(end) + 60, y + tall / 3);
  await near(end);
  await mouse.up();
  await expect(tip(stopped)).toBeHidden();
  await mouse.move(x(1), y + tall / 3);
  await near(end);
});

test("pointing at a time tells both episodes there, and a press goes to that very sample", async ({ viewer }) => {
  await center(viewer);
  const { x, time } = await places(viewer), { x: left, y, width, height: tall } = await chart(viewer).boundingBox();
  const told = frame => frame ? `${height(frame).toFixed(1)} mm · 턱 ${frame.jaws}개` : "이미 끝남";
  // The times when a jaw touches or lets go for good in each episode, and both sides of the chart.
  const turn = ({ frames }) => frames[frames.map(frame => frame.jaws).lastIndexOf(2) + 1].t;
  const times = [turn(failure), 0.1, turn(success), success.frames.find(({ jaws }) => jaws === 2).t, end - 0.1];
  // A pixel is wider than the time between two samples, and a sharp screen has places between pixels.
  const across = [-1, -0.5, 0, 0.5].flatMap(beside => times.map(at => Math.round(x(at)) + beside));
  for (const [k, pixel] of across.entries()) {
    const place = [pixel, y + tall * (k % 2 ? 0.04 : 0.7)]; // the title of the upper chart, or in the lower one
    await viewer.mouse.move(...place);
    const said = await lines(viewer);
    expect(said).toHaveLength(3);
    const i = success.frames.findIndex(({ t }) => t === parseFloat(said[0])), { t, stage } = success.frames[i];
    expect(said).toEqual([
      `${seconds(t)}초 · ${stages[stage]}`, "성공  " + told(success.frames[i]), "실패  " + told(failure.frames[i])]);
    expect(Math.abs(t - time(pixel))).toBeLessThan(0.01);
    // It stands where it says, and all of it can be read.
    expect(time((await tip(viewer).boundingBox()).x)).toBeCloseTo(t, 2);
    const words = await tip(viewer).locator("span").boundingBox();
    expect(words.x).toBeGreaterThanOrEqual(left);
    expect(words.x + words.width).toBeLessThanOrEqual(left + width);
    await viewer.mouse.click(...place);
    await expectTime(viewer, t);
    expect(await lines(viewer)).toEqual(said);
  }
});

test("fingers scroll and zoom the page over the chart, and a tap or a sideways drag moves the time", async ({ browser }) => {
  const page = await browser.newPage(devices["Pixel 7"]);
  await page.goto("/");
  await expect(slider(page)).toBeVisible(slow);
  const touch = name => page.getByRole("button", { name, exact: true }).tap(); // no mouse, it would clear the tip
  await touch("처음으로");
  const top = () => page.evaluate(() => scrollY);
  const middle = async () => {
    const { x, y, width, height: tall } = await chart(page).boundingBox();
    return { x: x + width / 2, y: y + tall / 2 };
  };
  const cdp = await page.context().newCDPSession(page);
  const send = (type, ...touchPoints) => cdp.send("Input.dispatchTouchEvent", { type, touchPoints });
  async function swipe(...path) {
    const { x, y } = await middle();
    await send("touchStart", { x, y });
    for (const [right, down] of path) await send("touchMove", { x: x + right, y: y + down });
    await send("touchEnd");
    return (await places(page)).time(x + path.at(-1)[0]);
  }
  // A thumb never goes straight down, and it may even start sideways.
  for (const path of [[[6, 13], [12, 26], [16, 52], [22, 138]], [[10, 5], [12, 55], [13, 132]]]) {
    await center(page);
    const before = await top();
    await swipe(...path);
    await expect.poll(top).toBeLessThan(before - 50);
    let last;
    await expect.poll(async () => last === (last = await top())).toBe(true); // a tap only stops a page that still glides
    await expectTime(page, 0);
    await expect(tip(page)).toBeHidden();
  }
  const expectTold = async time => {
    await expectNear(page, time);
    await expectSame(page);
  };
  await center(page);
  const { x, y } = await middle();
  await page.touchscreen.tap(x, y);
  await expectTold((await places(page)).time(x));
  await expectTold(await swipe([9, 4])); // a finger often slips a little while it taps
  await expectTold(await swipe([14, 6], [40, 10], [80, 12]));
  // The tip would tell another time than the views, and no finger is there to take it away.
  await touch("실패 시점");
  await expectTime(page, failure.elapsed_s);
  await expect(tip(page)).toBeHidden();
  await center(page);
  const from = await middle(), two = apart => [-apart, apart].map((side, id) => ({ x: from.x + side, y: from.y, id }));
  await send("touchStart", two(30)[0]);
  await send("touchStart", ...two(30));
  for (const apart of [36, 42, 60, 90]) await send("touchMove", ...two(apart));
  await send("touchEnd");
  await expect.poll(() => page.evaluate(() => visualViewport.scale)).toBeGreaterThan(1.2);
  await expectTime(page, failure.elapsed_s);
  await page.close();
});
