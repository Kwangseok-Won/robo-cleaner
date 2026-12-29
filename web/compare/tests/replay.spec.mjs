import { clock, expect, expectTime, failure, press, seconds, slider, success, test, view } from "./viewer.mjs";

const end = Math.max(success.elapsed_s, failure.elapsed_s);
const picture = (page, episode) => view(page, episode).locator("canvas").screenshot();

test("both episodes show their ID, result and reason", async ({ viewer }) => {
  await expect(view(viewer, success)).toContainText("안착 성공");
  await expect(view(viewer, failure)).toContainText("운반 실패");
  await expect(view(viewer, failure)).toContainText(failure.reason);
  for (const episode of [success, failure]) {
    await expect(view(viewer, episode)).toContainText("종료 " + seconds(episode.elapsed_s) + " s");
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

test("a time between two samples shows the earlier one", async ({ viewer }) => {
  const [before, after] = success.frames.slice(700, 702);
  await slider(viewer).fill(seconds((before.t + after.t) / 2));
  await expectTime(viewer, Number(await slider(viewer).inputValue()));
  await expect(view(viewer, success).locator(".stamp")).toContainText(seconds(before.t) + " s");
});

test("playing runs on and stops by itself at the end", async ({ viewer }) => {
  await slider(viewer).fill(seconds(end - 0.4));
  await press(viewer, "재생");
  await expect(viewer.getByRole("button", { name: "일시 정지" })).toBeVisible();
  await expectTime(viewer, end);
  await expect(viewer.getByRole("button", { name: "재생", exact: true })).toBeVisible();
});

test("playing again at the end starts from 0 and can be paused", async ({ viewer }) => {
  await press(viewer, "최종 판정");
  await press(viewer, "재생");
  await expect.poll(async () => Number(await clock(viewer).innerText())).toBeLessThan(end / 2);
  await press(viewer, "일시 정지");
  const paused = await clock(viewer).innerText();
  await viewer.waitForTimeout(300);
  await expect(clock(viewer)).toHaveText(paused);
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
