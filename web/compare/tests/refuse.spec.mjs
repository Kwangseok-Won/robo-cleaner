import { expect, record, seconds, slider, success, test } from "./viewer.mjs";

test.describe.configure({ timeout: 120_000 });

// A wrong picture is worse than none, so the page hides the viewer and says why.
async function expectRefusal(page, reason) {
  await expect(page.getByText("재생할 수 없습니다. " + reason)).toBeVisible({ timeout: 60_000 });
  await expect(page.locator("#viewer").locator("canvas:visible, button:visible, input:visible")).toHaveCount(0);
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

test("a sample whose box is 1 mm away from the replayed pose", async ({ page }) => {
  const { t } = success.frames[700];
  await open(page, (_, success) => { success.frames[700].box[0] += 0.001; });
  await expect(slider(page)).toBeVisible({ timeout: 60_000 });
  await slider(page).fill(seconds(t));
  await expectRefusal(page, "Recorded and reconstructed poses differ at " + t + " s");
});
