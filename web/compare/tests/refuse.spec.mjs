import { expect, record, seconds, slider, test } from "./viewer.mjs";

// A wrong picture is worse than none, so the page hides the viewer and says why.
async function expectRefusal(page, reason) {
  await expect(page.getByText("재생할 수 없습니다. " + reason)).toBeVisible({ timeout: 60_000 });
  await expect(page.getByRole("region", { name: "시뮬레이션 비교" })).toBeHidden();
  await expect(page.getByRole("button", { name: "재생", exact: true })).toBeHidden();
}

async function open(page, change) {
  const changed = structuredClone(record);
  change(changed);
  await page.route("**/data/compare.json", route => route.fulfill({ json: changed }));
  await page.goto("/");
}

test("a record of another MuJoCo version", async ({ page }) => {
  await open(page, changed => { changed.version = "0.0.0"; });
  await expectRefusal(page, "MuJoCo version mismatch");
});

test("a record of another model file", async ({ page }) => {
  await open(page, changed => { changed.model_sha256 = "0".repeat(64); });
  await expectRefusal(page, "Model checksum mismatch");
});

test("a missing record", async ({ page }) => {
  await page.route("**/data/compare.json", route => route.fulfill({ status: 404 }));
  await page.goto("/");
  await expectRefusal(page, "compare.json HTTP 404");
});

test("a sample whose box is 1 mm away from the replayed pose", async ({ page }) => {
  test.slow();
  const { t } = record.episodes[0].frames[700];
  await open(page, changed => { changed.episodes[0].frames[700].box[0] += 0.001; });
  await expect(slider(page)).toBeVisible({ timeout: 60_000 });
  await slider(page).fill(seconds(t));
  await expectRefusal(page, "Recorded and reconstructed poses differ at " + t + " s");
});
