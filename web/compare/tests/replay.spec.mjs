import { clock, expect, expectTime, failure, press, seconds, slider, success, test, view } from "./viewer.mjs";

const end = Math.max(success.elapsed_s, failure.elapsed_s);
// The labels on top change with the time even if the drawing does not.
const picture = (page, episode) => view(page, episode).locator("canvas")
  .screenshot({ style: ".stamp, .grip, .target { visibility: hidden }" });

test("both episodes show their ID, result and reason", async ({ viewer }) => {
  for (const [episode, title] of [[success, "안착 성공"], [failure, "운반 실패"]]) {
    const ended = "종료 " + seconds(episode.elapsed_s) + " s";
    for (const text of [episode.episode_id, title, episode.reason, ended].filter(Boolean)) {
      await expect(view(viewer, episode).getByText(text)).toBeVisible();
    }
  }
});

test("each view draws the arm and the box as they move", async ({ viewer }) => {
  await viewer.getByLabel("상자 궤적").uncheck();
  for (const episode of [success, failure]) {
    await press(viewer, "처음으로");
    const start = await picture(viewer, episode);
    await press(viewer, "실패 시점");
    expect(start.equals(await picture(viewer, episode))).toBe(false);
  }
});

test("the failure button stops both views where the grip was lost", async ({ viewer }) => {
  await press(viewer, "실패 시점");
  await expectTime(viewer, failure.elapsed_s);
  await expect(view(viewer, success)).toContainText("집게 턱 접촉 2 / 2");
  await expect(view(viewer, failure)).not.toContainText("집게 턱 접촉 2 / 2");
});

test("the final button keeps the last pose of the episode that ended first", async ({ viewer }) => {
  await press(viewer, "최종 판정");
  await expectTime(viewer, end);
  const last = await picture(viewer, failure);
  await press(viewer, "실패 시점");
  expect(last.equals(await picture(viewer, failure))).toBe(true);
});

for (const episode of [success, failure]) {
  test(`every logged event of the ${episode.outcome} moves both views to its time`, async ({ viewer }) => {
    const log = viewer.getByRole("group").filter({ hasText: "사건 " + episode.events.length + "건" });
    await log.locator("summary").click();
    const rows = log.getByRole("button");
    await expect(rows).toHaveCount(episode.events.length);
    for (const [i, { seq, sim_time_s, reason }] of episode.events.entries()) {
      await expect(rows.nth(i)).toContainText("#" + seq + " · " + seconds(sim_time_s) + " s");
      await expect(rows.nth(i)).toContainText(reason ?? "");
      await rows.nth(i).click();
      await expect(rows.nth(i)).toHaveAttribute("aria-current", "step");
      await expectTime(viewer, sim_time_s);
    }
    await log.locator("summary").click();
  });
}

test("a stage button moves to the first sample of that stage", async ({ viewer }) => {
  const starts = success.frames.filter((frame, i) => i && frame.stage !== success.frames[i - 1].stage);
  const buttons = viewer.getByLabel("단계 시작으로 이동").getByRole("button");
  await expect(buttons).toHaveCount(starts.length);
  for (const [i, { t }] of starts.entries()) {
    await buttons.nth(i).click();
    await expectTime(viewer, t);
    await expect(buttons.nth(i)).toHaveAttribute("aria-current", "step");
    await expect(view(viewer, success).locator(".stamp")).toContainText(await buttons.nth(i).innerText());
  }
});

test("a time between two samples shows the earlier one, even if the later one is nearer", async ({ viewer }) => {
  const [before, after] = success.frames.slice(700, 702);
  await slider(viewer).fill(seconds(after.t - 0.001));
  await expectTime(viewer, after.t - 0.001);
  await expect(view(viewer, success).locator(".stamp")).toContainText(seconds(before.t) + " s");
});

test("playing runs on and stops by itself at the end", async ({ viewer }) => {
  await slider(viewer).fill(seconds(end - 0.4));
  await press(viewer, "재생");
  await expectTime(viewer, end);
  await expect(viewer.getByRole("button", { name: "재생", exact: true })).toBeVisible();
});

test("playing starts again from 0, keeps the chosen speed and holds while paused", async ({ viewer }) => {
  const speed = viewer.getByLabel("재생 속도");
  const after = async (milliseconds, time) => {
    await viewer.clock.fastForward(milliseconds);
    await expect(clock(viewer)).toHaveText(seconds(time));
  };
  await press(viewer, "최종 판정");
  await viewer.clock.install();
  await viewer.clock.pauseAt(Date.now() + 60_000);
  await press(viewer, "재생");
  await after(0, 0);
  await after(1000, 1);
  await speed.selectOption("2");
  await after(500, 2);
  await speed.selectOption("0.25");
  await after(1000, 2.25);
  await press(viewer, "일시 정지");
  await after(1000, 2.25);
  await press(viewer, "재생");
  await after(1000, 2.5);
  await after(60_000, end);
  await expect(viewer.getByRole("button", { name: "재생", exact: true })).toBeVisible();
  await viewer.clock.resume();
});

test("dragging one view turns both, and the reset brings them back", async ({ viewer }) => {
  await press(viewer, "최종 판정");
  const before = [await picture(viewer, success), await picture(viewer, failure)];
  const canvas = await view(viewer, success).locator("canvas").boundingBox();
  await viewer.mouse.move(canvas.x + canvas.width / 2, canvas.y + 60);
  await viewer.mouse.down();
  await viewer.mouse.move(canvas.x + canvas.width / 2 + 120, canvas.y + 60, { steps: 4 });
  await viewer.mouse.up();
  const turned = [await picture(viewer, success), await picture(viewer, failure)];
  expect(turned.map((image, i) => image.equals(before[i]))).toEqual([false, false]);
  await press(viewer, "시점 초기화");
  const reset = [await picture(viewer, success), await picture(viewer, failure)];
  expect(reset.map((image, i) => image.equals(before[i]))).toEqual([true, true]);
});

test("the path of the box can be hidden and shown again", async ({ viewer }) => {
  await press(viewer, "최종 판정");
  const before = await picture(viewer, success);
  await viewer.getByLabel("상자 궤적").uncheck();
  expect(before.equals(await picture(viewer, success))).toBe(false);
  await viewer.getByLabel("상자 궤적").check();
  expect(before.equals(await picture(viewer, success))).toBe(true);
});

test("a phone 390 pixels wide needs no sideways scrolling", async ({ viewer }) => {
  await viewer.setViewportSize({ width: 390, height: 844 });
  await press(viewer, "실패 시점");
  await expectTime(viewer, failure.elapsed_s);
  for (const episode of [success, failure]) {
    const { x, width } = await view(viewer, episode).boundingBox();
    expect(x).toBeGreaterThanOrEqual(0);
    expect(x + width).toBeLessThanOrEqual(390);
  }
  const overflow = () => document.documentElement.scrollWidth - document.documentElement.clientWidth;
  expect(await viewer.evaluate(overflow)).toBe(0);
});
