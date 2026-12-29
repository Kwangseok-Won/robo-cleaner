import { readFile } from "node:fs/promises";
import { expect, test as base } from "@playwright/test";

// The page is compared with the record it replays, never with numbers written here.
const file = new URL("../../../results/compare/compare.json", import.meta.url);
export const record = JSON.parse(await readFile(file, "utf8"));
export const [success, failure] = ["success", "failure"].map(
  outcome => record.episodes.find(episode => episode.outcome === outcome));

// What a person should read for each stage of the record.
export const stages = {
  standby: "대기", unfold: "팔 펴기", prepare: "준비", approach: "접근", descend: "하강",
  close: "집기", hold: "유지", lift: "들기", carry: "운반", lower: "내리기", release: "놓기",
  retreat: "후퇴", settle: "안착 확인", SELECT: "수납장 선택", FINISH: "종료",
};
export const end = Math.max(success.elapsed_s, failure.elapsed_s);
export const seconds = time => time.toFixed(3);
export const eventText = ({ seq, sim_time_s, stage, event, reason }) =>
  `#${seq} · ${seconds(sim_time_s)} s` + [stages[stage], event, reason].filter(Boolean).join(" · ");

export const view = (page, episode) => page.getByRole("article").filter({ hasText: episode.episode_id });
export const slider = page => page.getByRole("slider", { name: "시뮬레이션 시각(초)" });
export const press = (page, name) => page.getByRole("button", { name, exact: true }).click();
export const slow = { timeout: 240_000 }; // reading the model without a graphics card

export async function pictures(page) {
  // The labels on top change with the time even if the drawing does not.
  const style = ".stamp, .grip, .target { visibility: hidden }";
  const taken = [];
  for (const episode of [success, failure]) {
    taken.push(await view(page, episode).locator("canvas").screenshot({ style }));
  }
  return taken;
}

// "same" is every byte and "changed" is what a person can see. The shorter path changes 96
// values by more than 16 of 255. Rounding changes a few by one, and that is neither.
export const compare = (page, before, after) => Promise.all(before.map((image, i) =>
  image.equals(after[i]) ? "same" : page.evaluate(async files => {
    const [a, b] = await Promise.all(files.map(async file => {
      const picture = await createImageBitmap(await (await fetch("data:image/png;base64," + file)).blob());
      const context = new OffscreenCanvas(picture.width, picture.height).getContext("2d");
      context.drawImage(picture, 0, 0);
      return context.getImageData(0, 0, picture.width, picture.height).data;
    }));
    const values = a.filter((value, k) => Math.abs(value - b[k]) > 16).length;
    return values > 50 ? "changed" : "barely changed";
  }, [image, after[i]].map(file => file.toString("base64")))));

// Everything the page says about a time, read at once. The success comes first.
const shown = page => page.evaluate(() => {
  const text = element => element.textContent.replace(/\s+/g, " ");
  const marked = list => [...list.querySelectorAll("[aria-current=step]")].map(text);
  return {
    clock: text(document.querySelector(".clock")),
    slider: Number(document.querySelector("#seek").value),
    stage: marked(document.querySelector("#stages")),
    views: [...document.querySelectorAll("article")].map(
      card => [".stamp b", ".stamp span", ".grip"].map(part => text(card.querySelector(part)))),
    events: [...document.querySelectorAll("#logs details")].map(marked),
  };
});

// The same, worked out from the record. An ended episode keeps its last sample.
function recorded(time) {
  const sample = episode => episode.frames.findLast(frame => frame.t <= time);
  const { stage } = sample(success);
  return {
    clock: seconds(time) + " / " + seconds(end) + " s",
    slider: Number(seconds(time)),
    stage: stage === "standby" ? [] : [stages[stage]],
    views: [success, failure].map(episode => {
      const { stage, t, jaws } = sample(episode);
      const ended = time >= episode.elapsed_s ? " · 종료" : "";
      return [stages[stage] + ended, seconds(t) + " s", "집게 턱 접촉 " + jaws + " / 2"];
    }),
    events: [success, failure].map(({ events }) => {
      const last = events.findLast(event => event.sim_time_s <= time);
      return events.filter(event => event.sim_time_s === last.sim_time_s).map(eventText);
    }),
  };
}

export const expectTime = (page, time) => expect.poll(() => shown(page)).toEqual(recorded(time));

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
    await page.clock.install();
    await page.goto("/");
    const ready = page.getByText("MuJoCo " + record.version + " · WASM");
    await Promise.race([failed, ready.waitFor(slow)]);
    await use({ page, problems });
    await page.close();
  }, { scope: "worker", timeout: 300_000 }],

  viewer: async ({ loaded: { page, problems } }, use) => {
    await page.setViewportSize({ width: 1280, height: 900 });
    await press(page, "처음으로");
    await page.getByLabel("상자 궤적").check();
    await press(page, "시점 초기화");
    await page.getByLabel("재생 속도").selectOption("1");
    await use(page);
    expect(problems.splice(0)).toEqual([]);
  },

  // Here the time of the browser moves only when the test says so.
  stopped: async ({ viewer }, use) => {
    // Far ahead, because the page may be busy with drawing for longer than a second.
    await viewer.clock.pauseAt(await viewer.evaluate(() => Date.now()) + 60_000);
    await use(viewer);
    await viewer.clock.resume();
  },
});
