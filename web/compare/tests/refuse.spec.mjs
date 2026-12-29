import { compare, expect, pictures, record, seconds, slider, slow, success, test } from "./viewer.mjs";

// Whichever comes first, so that a page that should refuse but opens fails at once.
const decided = page =>
  expect(page.getByText("재생할 수 없습니다. ").or(slider(page)).first()).toBeVisible(slow);

// A wrong picture is worse than none, so the page hides the viewer and says why.
async function expectRefusal(page, reason) {
  await decided(page);
  await expect(page.getByText("재생할 수 없습니다. " + reason)).toBeVisible();
  await expect(page.locator("#viewer").locator("canvas:visible, svg:visible, button:visible, input:visible")).toHaveCount(0);
}

async function open(page, change) {
  const changed = structuredClone(record);
  const episodes = ["success", "failure"].map(name => changed.episodes.find(e => e.outcome === name));
  change(changed, ...episodes);
  await page.route("**/data/compare.json", route => route.fulfill({ json: changed }));
  await page.goto("/");
}

for (const [name, reason, change] of [
  ["a record of another MuJoCo version", "MuJoCo version mismatch",
    changed => { changed.version = "0.0.0"; }],
  ["a record of another model file", "Model checksum mismatch",
    changed => { changed.model_sha256 = "0".repeat(64); }],
  ["a record without a failure", "Expected one success and one failure",
    (_, __, failure) => { failure.outcome = "success"; }],
  ["samples that go back in time", "Invalid samples for " + success.episode_id,
    (_, success) => { success.frames[700].t = 0; }],
]) {
  test(name, async ({ page }) => {
    await open(page, change);
    await expectRefusal(page, reason);
  });
}

test("a missing record", async ({ page }) => {
  await page.route("**/data/compare.json", route => route.fulfill({ status: 404 }));
  await page.goto("/");
  await expectRefusal(page, "compare.json HTTP 404");
});

// Samples 701 and 702 repeat the arm of 700, so only the box can change the pictures.
// In 703 the box is 1 mm away from the joints of the same sample.
function moveBox({ frames }) {
  const [{ qpos, box, tip }, aside, turned, wrong] = frames.slice(700);
  const at = qpos.findIndex((_, i) => box.every((x, k) => qpos[i + k] === x));
  const [w, x, y, z] = qpos.slice(at + 3), c = Math.cos(Math.PI / 8), s = Math.sin(Math.PI / 8);
  const turn = [c * w - s * z, c * x - s * y, c * y + s * x, c * z + s * w]; // 45 degrees about z
  Object.assign(aside, { tip, box: box.with(0, box[0] - 0.05), qpos: qpos.with(at, qpos[at] - 0.05) });
  Object.assign(turned, { tip, box, qpos: qpos.toSpliced(at + 3, 4, ...turn) });
  wrong.box[0] += 0.001;
}

test("the box is drawn as the record places it, and 1 mm of doubt hides the viewer", async ({ page }) => {
  await open(page, (_, ...episodes) => episodes.forEach(moveBox));
  await decided(page);
  await expect(slider(page)).toBeVisible();
  await page.getByLabel("상자 궤적").uncheck();
  const [kept, aside, turned, wrong] = success.frames.slice(700).map(({ t }) => t);
  const drawn = [];
  for (const time of [kept, aside, turned]) {
    await slider(page).fill(seconds(time));
    drawn.push(await pictures(page));
  }
  for (const other of [1, 2]) {
    expect(await compare(page, drawn[0], drawn[other])).toEqual(["changed", "changed"]);
  }
  await slider(page).fill(seconds(wrong));
  await expectRefusal(page, "Recorded and reconstructed poses differ at " + wrong + " s");
});
