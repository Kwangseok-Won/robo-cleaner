import {
  compare, end, eventText, expect, expectTime, failure, pictures, press, seconds, slider, stages, success, test, view,
} from "./viewer.mjs";

const starts = success.frames.filter((frame, i) => i && frame.stage !== success.frames[i - 1].stage);

const logged = (page, title) => page.getByRole("group").filter({ hasText: title + " 에피소드" });

test("each card names its episode, its result and the reason", async ({ viewer }) => {
  const { max_error_mm, min_gap_mm } = success.metrics;
  for (const [episode, title, detail] of [
    [success, "안착 성공", `최대 중심 오차 ${seconds(max_error_mm)} mm · 벽 위 최소 여유 ${seconds(min_gap_mm)} mm`],
    [failure, "운반 실패", "운반 중 집게를 미리 열어 상자를 놓침 · " + failure.reason],
  ]) {
    const card = view(viewer, episode);
    const ended = `종료 ${seconds(episode.elapsed_s)} s · R-05 위반 없음 · core`;
    for (const text of [title, episode.episode_id, detail, ended]) {
      await expect(card.getByText(text, { exact: true })).toBeVisible();
    }
    for (const label of [".stamp", ".grip", ".target"]) await expect(card.locator(label)).toBeVisible();
  }
  await expect(viewer.locator(".clock")).toBeVisible();
});

test("each view draws its own episode as it moves", async ({ viewer }) => {
  await viewer.getByLabel("상자 궤적").uncheck();
  const start = await pictures(viewer);
  await press(viewer, "실패 시점");
  const lost = await pictures(viewer);
  expect(await compare(viewer, start, lost)).toEqual(["changed", "changed"]);
  await press(viewer, "최종 판정");
  // Only the success went on. The other view keeps the pose in which it stopped.
  expect(await compare(viewer, lost, await pictures(viewer))).toEqual(["changed", "same"]);
});

test("the failure button shows where only one episode lost its grip", async ({ viewer }) => {
  await press(viewer, "실패 시점");
  await expectTime(viewer, failure.elapsed_s);
  await expect(view(viewer, success).getByText("집게 턱 접촉 2 / 2")).toBeVisible();
  await expect(view(viewer, failure).getByText("집게 턱 접촉 2 / 2")).toBeHidden();
});

for (const [episode, title] of [[success, "성공"], [failure, "실패"]]) {
  test(`every logged event of the ${episode.outcome} moves both views to its time`, async ({ viewer }) => {
    const summary = logged(viewer, title).locator("summary");
    await expect(summary).toHaveText(`${title} 에피소드 · 사건 ${episode.events.length}건`);
    await summary.click();
    const rows = logged(viewer, title).getByRole("button");
    await expect(rows).toHaveText(episode.events.map(eventText));
    for (const [i, { sim_time_s }] of episode.events.entries()) {
      await rows.nth(i).click();
      await expectTime(viewer, sim_time_s);
    }
    await summary.click();
  });
}

test("a stage button moves to the first sample of that stage", async ({ viewer }) => {
  const buttons = viewer.getByLabel("단계 시작으로 이동").getByRole("button");
  await expect(buttons).toHaveText(starts.map(({ stage }) => stages[stage]));
  for (const [i, { t }] of starts.entries()) {
    await buttons.nth(i).click();
    await expectTime(viewer, t);
  }
});

test("a time between two samples shows the earlier one, even if the later one is nearer", async ({ viewer }) => {
  const time = success.frames[701].t - 0.001;
  await slider(viewer).fill(seconds(time));
  await expectTime(viewer, time);
});

test("playing runs on and stops by itself at the end", async ({ viewer }) => {
  await slider(viewer).fill(seconds(end - 0.4));
  await press(viewer, "재생");
  await expectTime(viewer, end);
  await expect(viewer.getByRole("button", { name: "재생", exact: true })).toBeVisible();
});

test("playing starts again from 0, keeps the chosen speed and holds while paused", async ({ stopped }) => {
  const after = async (milliseconds, time) => {
    await stopped.clock.fastForward(milliseconds);
    await expectTime(stopped, time);
  };
  await press(stopped, "최종 판정");
  await press(stopped, "재생");
  await after(0, 0);
  let time = 0;
  for (const speed of [1, 2, 0.5, 0.25]) {
    await stopped.getByLabel("재생 속도").selectOption(String(speed));
    await after(1000, time += speed);
  }
  await press(stopped, "일시 정지");
  await after(1000, time);
  await press(stopped, "재생");
  await after(1000, time += 0.25);
  // The clock rounds 4.75 ms to 5, so the cards have to be there too. Three times as much is
  // 14.25 ms and not 15: what was rounded away must not change the speed.
  await after(19, time + 0.005);
  await stopped.clock.fastForward(19);
  await after(19, time + 0.014);
  await after(60_000, end);
  await expect(stopped.getByRole("button", { name: "재생", exact: true })).toBeVisible();
});

test("playing draws both views as a jump to the same time does", async ({ stopped }) => {
  // Without the path first: it grows even if the arm and the box stand still.
  for (const path of [false, true]) {
    await stopped.getByLabel("상자 궤적").setChecked(path);
    await press(stopped, "처음으로");
    const start = await pictures(stopped);
    await press(stopped, "재생");
    await stopped.clock.fastForward(3000);
    await expectTime(stopped, 3);
    const playing = await pictures(stopped);
    expect(await compare(stopped, start, playing)).toEqual(["changed", "changed"]);
    await press(stopped, "처음으로");
    await slider(stopped).fill("3");
    expect(await compare(stopped, playing, await pictures(stopped))).toEqual(["same", "same"]);
  }
});

test("every jump stops the replay, and so does a hidden tab", async ({ stopped }) => {
  const { stage, t } = starts.at(-1);
  const summary = logged(stopped, "성공").locator("summary");
  await summary.click();
  const hide = () => {
    Object.defineProperty(document, "hidden", { value: true, configurable: true });
    document.dispatchEvent(new Event("visibilitychange"));
    delete document.hidden;
  };
  for (const [time, go] of [
    [0, () => press(stopped, "처음으로")],
    [failure.elapsed_s, () => press(stopped, "실패 시점")],
    [end, () => press(stopped, "최종 판정")],
    [2.5, () => slider(stopped).fill("2.5")],
    [t, () => press(stopped, stages[stage])],
    [success.events[5].sim_time_s, () => logged(stopped, "성공").getByRole("button").nth(5).click()],
    [1, () => stopped.evaluate(hide)],
  ]) {
    await press(stopped, "처음으로");
    await press(stopped, "재생");
    await stopped.clock.fastForward(1000);
    await expectTime(stopped, 1);
    await go();
    await stopped.clock.fastForward(1000);
    await expectTime(stopped, time);
  }
  await summary.click();
});

test("turning or zooming one view does the same to both until the reset", async ({ viewer }) => {
  await press(viewer, "최종 판정");
  const before = await pictures(viewer);
  const { x, y, width } = await view(viewer, success).locator("canvas").boundingBox();
  const { mouse } = viewer;
  const turn = async () => {
    await mouse.down();
    await mouse.move(x + width / 2 + 120, y + 60, { steps: 4 });
    await mouse.up();
  };
  for (const gesture of [turn, () => mouse.wheel(0, -400)]) {
    await mouse.move(x + width / 2, y + 60);
    await gesture();
    await expect.poll(async () => compare(viewer, before, await pictures(viewer))).toEqual(["changed", "changed"]);
    await press(viewer, "시점 초기화");
    expect(await compare(viewer, before, await pictures(viewer))).toEqual(["same", "same"]);
  }
});

test("the path of each box ends at its present place and can be hidden", async ({ viewer }) => {
  const path = viewer.getByLabel("상자 궤적");
  for (const [button, long] of [["처음으로", false], ["최종 판정", true]]) {
    await press(viewer, button);
    const before = await pictures(viewer);
    await path.uncheck();
    const shown = long ? "changed" : "same";
    expect(await compare(viewer, before, await pictures(viewer))).toEqual([shown, shown]);
    await path.check();
    expect(await compare(viewer, before, await pictures(viewer))).toEqual(["same", "same"]);
  }
});

test("a phone 390 pixels wide shows everything without sideways scrolling", async ({ viewer }) => {
  await viewer.setViewportSize({ width: 390, height: 844 });
  await press(viewer, "실패 시점");
  await expectTime(viewer, failure.elapsed_s);
  const summaries = viewer.locator("summary");
  for (const summary of await summaries.all()) await summary.click();
  // An element that is cut off or scrolls inside counts, not only a page that is too wide.
  const wide = await viewer.evaluate(() => {
    const out = ({ left, right }) => left < 0 || right > document.documentElement.clientWidth;
    const scrolls = e => e.scrollWidth > e.clientWidth && getComputedStyle(e).overflowX !== "visible";
    return [...document.querySelectorAll("body, body *")]
      .filter(e => e.getClientRects().length && (out(e.getBoundingClientRect()) || scrolls(e)))
      .map(e => e.outerHTML.slice(0, 80));
  });
  expect(wide).toEqual([]);
  for (const summary of await summaries.all()) await summary.click();
});

test("the page leads to its source and to the licence", async ({ viewer }) => {
  const source = "https://github.com/Kwangseok-Won/robo-cleaner";
  const links = viewer.getByRole("contentinfo").getByRole("link");
  expect(await links.evaluateAll((all) => all.map((one) => [one.textContent, one.href])))
    .toEqual([["소스 코드", source], ["AGPL-3.0-or-later", `${source}/blob/main/LICENSE`]]);
});
