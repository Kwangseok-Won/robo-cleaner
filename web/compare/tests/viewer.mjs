import { readFile } from "node:fs/promises";
import { expect, test as base } from "@playwright/test";

// The page is compared with the record it replays, never with numbers written here.
const file = new URL("../../../results/compare/compare.json", import.meta.url);
export const record = JSON.parse(await readFile(file, "utf8"));
export const [success, failure] = ["success", "failure"].map(
  outcome => record.episodes.find(episode => episode.outcome === outcome));

export const seconds = time => time.toFixed(3);
export const view = (page, episode) => page.getByRole("article").filter({ hasText: episode.episode_id });
export const clock = page => page.getByRole("region", { name: "동시 재생" }).locator("b");
export const slider = page => page.getByRole("slider", { name: "시뮬레이션 시각(초)" });
export const press = (page, name) => page.getByRole("button", { name, exact: true }).click();

export async function expectTime(page, time) {
  await expect(clock(page)).toHaveText(seconds(time));
  for (const episode of [success, failure]) {
    const sample = episode.frames.findLast(frame => frame.t <= time);
    const shown = view(page, episode);
    await expect(shown.locator(".stamp")).toContainText(seconds(sample.t) + " s");
    await expect(shown).toContainText("집게 턱 접촉 " + sample.jaws + " / 2");
    const ended = expect(shown.locator(".stamp"));
    await (time >= episode.elapsed_s ? ended : ended.not).toContainText("종료");
  }
}

export { expect };
export const test = base.extend({
  // Loading the model takes seconds, so the tests of a file share one loaded page.
  loaded: [async ({ browser }, use) => {
    const page = await browser.newPage();
    const problems = [];
    const failed = new Promise((_, reject) => {
      const note = text => { problems.push(text); reject(Error(text)); };
      page.on("pageerror", error => note(error.message));
      page.on("console", message => message.type() === "error" && note(message.text()));
    });
    await page.goto("/");
    const ready = page.getByText("MuJoCo " + record.version + " · WASM");
    await Promise.race([failed, ready.waitFor({ timeout: 90_000 })]);
    await use({ page, problems });
    await page.close();
  }, { scope: "worker", timeout: 120_000 }],

  viewer: async ({ loaded: { page, problems } }, use) => {
    await page.setViewportSize({ width: 1280, height: 900 });
    await press(page, "처음으로");
    await page.getByLabel("상자 궤적").check();
    await press(page, "시점 초기화");
    await page.getByLabel("재생 속도").selectOption("1");
    await use(page);
    expect(problems.splice(0)).toEqual([]);
  },
});
