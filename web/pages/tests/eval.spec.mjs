import { readFile } from "node:fs/promises";
import { devices, expect, test as base } from "@playwright/test";
import { csvParse } from "d3";
import { PAGES } from "../plugins.js";
import { contrast } from "./contrast.mjs";
import { diff, git, root } from "./git.mjs";
import { serve } from "./served.mjs";
import { files, fixes, fresh, main } from "./tables.mjs";

const layouts = JSON.parse(await readFile(new URL("web/pages/src/eval/layouts.json", root), "utf8"));
const { boxes } = JSON.parse(await readFile(new URL("web/pages/src/intro/scene.json", root), "utf8"));

const tables = Object.fromEntries(await Promise.all(files.map(async (file) => [file, csvParse(await readFile(new URL(`docs/demo/${file}.csv`, root), "utf8"))])));
const good = (rows) => rows.filter((row) => row.all === "1").length;
function meaning({ outcome, chosen, all }) {
  if (outcome === "stop") return all === "1" ? "모두 차서 멈춤(맞음)" : "빈 곳이 있는데 멈춤";
  if (outcome === "success" && chosen === "0") return "더 먼 곳에 놓음";
  return all === "1" ? "안착" : "안착 기준을 어김";
}
// What docs/runbook.md says about each reason.
const WORDS = {
  "": ({ chosen, asked, bin }) => (chosen === "1" ? `${bin}번에 놓았습니다` : `더 가까운 ${asked}번이 비어 있는데 ${bin}번에 놓았습니다`),
  "No empty bin": ({ all }) => (all === "1" ? "세 곳에 모두 상자가 있어" : "빈 곳을 찾지 못해"),
  "No reachable empty bin": () => "가는 길을 만들지 못해",
  "Missing marker IDs": ({ reason }) => `${reason.match(/\d+/)[0]}번 마커를 읽지 못해`,
  "Off centre": ({ chosen, bin }) => (chosen === "1" ? `${bin}번 안에 놓았지만` : `비어 있는데 ${bin}번에 놓았고`),
  "Not a vertical lift": () => "위 상자가 옆으로 밀렸습니다",
  "Disturbed lower box": () => "아래 상자를 밀었습니다",
  "Lost grip at": ({ reason }) => ({ carry: "옮기다가 상자를 놓쳤", lower: "내리다가 상자를 놓쳤" })[reason.split(" ").at(-1)],
  "Upper box turned": ({ stage }) => ({
    approach: "다가가던 집게가", descend: "다가가던 집게가", release: "놓는 순간", retry: "집지 못하고 물러나다가",
  })[stage] ?? "집게 안에서",
};
const kindOf = ({ reason }) => Object.keys(WORDS).findLast((kind) => reason.startsWith(kind));
const distance = (row) => row.center_error_mm || row.reason.match(/^Off centre ([\d.]+) mm$/)?.[1];

const runs = (page) => page.getByLabel("평가", { exact: true });
const seed = (page, number) => page.getByRole("radio", { name: `시드 ${number},` });
const one = (page) => page.getByRole("region", { name: "고른 배치" });
const file = (page) => page.getByRole("textbox", { name: "설정 파일 내용" });

async function open(page, episode = "") {
  await page.goto("about:blank");
  await page.goto(`/eval.html${episode && `#${episode}`}`);
  await expect(file(page)).toBeVisible();
}

const test = base.extend({
  evaluation: async ({ page }, use) => {
    const problems = [];
    page.on("pageerror", (error) => problems.push(error.message));
    page.on("console", (message) => { if (message.type() === "error") problems.push(message.text()); });
    await page.setViewportSize({ width: 1280, height: 900 });
    await open(page);
    await use(page);
    expect(problems).toEqual([]);
  },
});

// The names and the colours beside the small plans.
const states = (page) => page.locator(".key li").evaluateAll((all) => Object.fromEntries(
  all.map((one) => [one.dataset.state, { name: one.textContent, colour: getComputedStyle(one, "::before").backgroundColor }])));

test("every evaluation shows its own table", async ({ evaluation }) => {
  expect(await runs(evaluation).locator("option").evaluateAll((all) => all.map((one) => one.value))).toEqual(files);
  for (const [name, rows] of Object.entries(tables)) {
    await runs(evaluation).selectOption(name);
    await expect(evaluation.getByRole("status")).toHaveText(`${rows.length}회 가운데 ${good(rows)}회 요구사항을 모두 지켰습니다.`);
    expect(await runs(evaluation).locator(":checked").textContent()).toContain(` · ${good(rows)}/${rows.length}`);
    const said = await evaluation.getByRole("radio").evaluateAll((all) => all.map((one) => one.ariaLabel));
    expect(said).toEqual(rows.map((row) => `시드 ${row.seed}, ${meaning(row)}`));
    // The colour says the same as the words.
    const key = await states(evaluation);
    const colours = await evaluation.locator(".card").evaluateAll((all) => all.map((one) => one.dataset.state));
    expect(colours.map((state) => key[state].name)).toEqual(rows.map(meaning));
  }
  const names = await runs(evaluation).locator("optgroup").first().locator("option").allTextContents();
  names.forEach((name, i) => expect(name).toContain(fixes[i]));
  const { pass, right_stop, wrong_stop, farther, fail } = await states(evaluation);
  expect(new Set([pass, right_stop, wrong_stop, fail].map(({ colour }) => colour)).size).toBe(4);
  expect(farther.colour).toBe(wrong_stop.colour);
});

test("each kind of result is told in words that a visitor knows", async ({ evaluation }) => {
  const kinds = {};
  for (const [name, rows] of Object.entries(tables)) {
    for (const row of rows) kinds[[row.outcome, row.reason.replace(/[\d.]+ mm/, ""), row.stage, row.chosen, meaning(row)]] ??= [name, row];
  }
  expect(Object.keys(kinds).length).toBeGreaterThan(20);
  for (const [name, row] of Object.values(kinds)) {
    await evaluation.evaluate((hash) => { location.hash = hash; }, `${name}/${row.seed}`);
    await expect(one(evaluation).getByRole("heading")).toHaveText(`시드 ${row.seed}`);
    await expect(one(evaluation).locator(".state")).toHaveText(meaning(row));
    const [, why] = await one(evaluation).locator("p").allTextContents();
    expect(why, row.reason).toContain(WORDS[kindOf(row)](row));
    expect(why.replaceAll("mm", "")).toMatch(/^[^A-Za-z]+(습니다|입니다)\.$/);
    const [full, answer, bin, off, , reason, code] = await one(evaluation).locator("dd").allTextContents();
    const numbers = (text) => (text.match(/\d+(?=번)/g) ?? []).join(" ");
    expect([numbers(full), numbers(answer), numbers(bin)]).toEqual([row.full_bins, row.asked, row.bin]);
    expect(code).toBe(name === "day12/layout" ? `${row.code} · 실행 로그` : row.code); // the log of one evaluation is stored
    expect(await evaluation.evaluate(() => scrollY)).toBe(0); // the settings below do not pull the page down
    expect(off).toBe(distance(row) ? `${Number(distance(row))}mm (기준 5mm)` : "없음");
    expect(reason).toBe(row.reason ? `${[row.reason, row.stage].filter(Boolean).join(" · ")} 할 일` : "없음");
  }
});

test("an address with the name that v0.9.1 had before leads to the same episode", async ({ evaluation }) => {
  const seed = tables["day13/v091_same_layout"].at(-1).seed;
  await evaluation.evaluate((hash) => { location.hash = hash; }, `day13/v10_same_layout/${seed}`);
  await expect(runs(evaluation)).toHaveValue("day13/v091_same_layout");
  await expect(one(evaluation).getByRole("heading")).toHaveText(`시드 ${seed}`);
  expect(new URL(evaluation.url()).hash).toBe(`#day13/v091_same_layout/${seed}`);
});

test("the plan has the bins, the boxes and the way of the episode", async ({ evaluation }) => {
  for (const [name, row] of [["day12/layout", tables["day12/layout"][7]], ["day12/layout", tables["day12/layout"][3]], ["day13/v091_new_layout", tables["day13/v091_new_layout"][0]]]) {
    await evaluation.evaluate((hash) => { location.hash = hash; }, `${name}/${row.seed}`);
    await expect(one(evaluation).getByRole("heading")).toHaveText(`시드 ${row.seed}`);
    const drawn = await one(evaluation).locator("svg").evaluate((svg) => {
      const place = (element) => element.getAttribute("transform").match(/-?[\d.]+/g).map(Number);
      const box = (element) => [...place(element), element.width.baseVal.value, element.height.baseVal.value];
      return {
        bins: [...svg.querySelectorAll(".bin")].map((bin) => ({
          number: bin.querySelector("text").textContent, at: place(bin.querySelector("g")),
          answer: "answer" in bin.dataset, stored: [...bin.querySelectorAll(".stored")].map(box)[0],
          markerAhead: bin.querySelector(".tab").x.baseVal.value > 0,
        })),
        tower: box(svg.querySelector(".tower")),
        way: svg.querySelector(".way")?.getAttribute("d").match(/-?[\d.]+/g).map(Number),
        stopped: Boolean(svg.querySelector(".halt")),
      };
    });
    const { tower, bins, stored } = layouts[row.seed];
    const seen = ([x, y, turn]) => [1000 * x, -1000 * y, -turn].map((value) => expect.closeTo(value, 6)); // y goes down on a screen
    const [long, short] = boxes[1].half.map((half) => 2000 * half);
    expect(drawn.tower).toEqual([...seen(tower), short, long]); // the jaws close from left and right
    expect(drawn.bins).toEqual(Object.entries(bins).map(([number, at]) => ({
      number, at: seen(at), answer: row.asked.split(" ").includes(number),
      stored: stored[number] && [...seen(stored[number]), long, short], markerAhead: false,
    })));
    expect(drawn.stopped).toBe(!row.bin);
    if (row.bin) {
      expect(drawn.way.slice(0, 2)).toEqual(seen(tower).slice(0, 2));
      expect(drawn.way.slice(-2)).toEqual(seen(bins[row.bin]).slice(0, 2));
    }
  }
});

// Read the dots as a person does, with the numbers beside the lines.
const chart = (page) => page.locator(".history svg").evaluate((svg) => {
  const ticks = [...svg.querySelectorAll(".tick")].map((tick) => [Number(tick.textContent), Number(tick.getAttribute("transform").match(/[\d.]+(?=\))/)[0])]);
  const [[a, from], [b, to]] = [ticks[0], ticks.at(-1)];
  const lanes = [...svg.querySelectorAll(".lane")].map((lane) => [lane.textContent, Number(lane.getAttribute("y"))]);
  const value = (y) => lanes.find(([, at]) => at === y)?.[0] ?? a + (y - from) / (to - from) * (b - a);
  const columns = [...svg.querySelectorAll(".column")].map((column) => {
    const [left, width] = ["x", "width"].map((name) => Number(column.getAttribute(name)));
    const dots = [...svg.querySelectorAll(".dot")].filter((dot) => dot.cx.baseVal.value >= left && dot.cx.baseVal.value <= left + width);
    return {
      here: "here" in column.dataset,
      dots: dots.map((dot) => {
        const [x, y] = [dot.cx.baseVal.value, dot.cy.baseVal.value];
        return { x, y, value: value(y), chosen: "chosen" in dot.dataset, state: dot.dataset.state };
      }),
    };
  });
  const limit = value(Number(svg.querySelector(".limit").getAttribute("y1")));
  return { columns, limit, moreIsHigher: b > a && to < from && lanes.every(([, y]) => y < to), way: svg.querySelector(".way").getAttribute("d"), passed: [...svg.querySelectorAll(".name tspan")].map((count) => count.textContent) };
});

test("the chart has every episode at its distance and joins the chosen ones", async ({ evaluation }) => {
  const key = await states(evaluation);
  for (const [choice, shown] of [["day13/fix1_layout/113", main], ["day13/v09_new_layout/204", fresh], ["day14/zero_1/201", [...fresh, "day14/zero_1"]]]) {
    await evaluation.evaluate((hash) => { location.hash = hash; }, choice);
    const [day, name, number] = choice.split("/");
    await expect(evaluation.locator(".column[data-here]")).toHaveCount(1);
    await expect(runs(evaluation)).toHaveValue(`${day}/${name}`);
    const { columns, limit, moreIsHigher, way, passed } = await chart(evaluation);
    expect(limit).toBeCloseTo(5, 2);
    expect(moreIsHigher).toBe(true);
    expect(columns.map(({ here }) => here)).toEqual(shown.map((one) => one === `${day}/${name}`));
    expect(passed).toEqual(shown.map((one) => `${good(tables[one])}/30`));
    for (const [i, { dots }] of columns.entries()) {
      const rows = tables[shown[i]];
      expect(dots.map(({ value }) => value)).toEqual(rows.map((row) =>
        distance(row) ? expect.closeTo(Number(distance(row)), 2) : row.outcome === "stop" ? "멈춤" : "실패"));
      expect(dots.map(({ chosen }) => chosen)).toEqual(rows.map((row) => row.seed === number));
      expect(dots.map(({ state }) => key[state].name)).toEqual(rows.map(meaning));
    }
    const joined = columns.flatMap(({ dots }) => dots.filter(({ chosen, value }) => chosen && typeof value === "number")).map(({ x, y }) => [x, y]);
    expect((way?.match(/-?[\d.]+,-?[\d.]+/g) ?? []).map((pair) => pair.split(",").map(Number))).toEqual(joined.map((pair) => pair.map((value) => expect.closeTo(value, 2))));
  }
});

test("a dot tells its episode, and a press chooses it everywhere", async ({ evaluation }) => {
  const picture = evaluation.locator(".history svg");
  await picture.scrollIntoViewIfNeeded();
  const { columns } = await chart(evaluation);
  const target = columns[2].dots[7]; // D-06, seed 107
  const { x, y } = await picture.boundingBox();
  await evaluation.mouse.move(x + target.x + 1, y + target.y - 1);
  await expect(evaluation.locator(".told")).toHaveText("밀리는 만큼 미리 옮김(D-06) · 시드 107 · 더 가까운 8번이 비어 있는데 6번에 놓았습니다.");
  await expect(runs(evaluation)).toHaveValue(main[0]);
  await evaluation.mouse.down();
  await evaluation.mouse.up();
  await expect(runs(evaluation)).toHaveValue(main[2]);
  await expect(seed(evaluation, 107)).toBeChecked();
  await expect(one(evaluation).getByRole("heading")).toHaveText("시드 107");
  expect(new URL(evaluation.url()).hash).toBe(`#${main[2]}/107`);
  const now = await picture.boundingBox();
  expect(Math.abs(now.y - y)).toBeLessThan(1); // the chart stays where it was pressed
  await evaluation.mouse.click(now.x + 8, now.y + 270); // no dot is near the corner
  await expect(seed(evaluation, 107)).toBeChecked();
  await expect(runs(evaluation)).toHaveValue(main[2]);
});

test("a press chooses the dot that the chart told", async ({ evaluation }) => {
  await evaluation.setViewportSize({ width: 390, height: 800 });
  const told = evaluation.locator(".told"), picture = evaluation.locator(".history svg");
  for (const [start, number] of [["day12/warm/103", 3], ["day12/warm/103", 4], ["day12/warm/103", 97], ["day12/warm/103", 200], ["day14/none/212", 14], ["day13/fix1_layout/107", 66]]) {
    await evaluation.mouse.move(5, 5);
    await evaluation.evaluate((hash) => { location.hash = hash; }, start);
    await expect(told).toContainText(`시드 ${start.split("/").at(-1)}`);
    await picture.scrollIntoViewIfNeeded();
    const { x, y } = (await chart(evaluation)).columns.flatMap(({ dots }) => dots)[number];
    const box = await picture.boundingBox();
    await evaluation.mouse.move(box.x + x, box.y + y);
    const words = await told.textContent();
    await evaluation.mouse.down();
    await evaluation.mouse.up();
    // The columns may be other ones now. The text and the ring are about the chosen dot.
    await expect(told).toHaveText(words);
    await expect(one(evaluation).getByRole("heading")).toHaveText(words.match(/.* · (시드 \d+) · /)[1]);
    expect(await picture.evaluate((svg) => {
      const [here, ring] = [svg.querySelector(".column[data-here]"), svg.querySelector(".ring")].map((one) => one.getBoundingClientRect());
      const chosen = [...svg.querySelectorAll(".dot[data-chosen]")].map((dot) => dot.getBoundingClientRect()).find(({ x }) => x > here.left && x < here.right);
      return Math.hypot(ring.x + ring.width / 2 - chosen.x - chosen.width / 2, ring.y + ring.height / 2 - chosen.y - chosen.height / 2);
    })).toBeLessThan(0.5);
  }
  // A press that is dragged away chooses nothing.
  await evaluation.mouse.move(5, 5);
  await evaluation.evaluate(() => { location.hash = "day12/layout/104"; });
  await expect(told).toContainText("시드 104");
  await picture.scrollIntoViewIfNeeded();
  const { x, y } = (await chart(evaluation)).columns[2].dots[7], box = await picture.boundingBox();
  await evaluation.mouse.move(box.x + x, box.y + y);
  await evaluation.mouse.down();
  await evaluation.mouse.move(box.x + x + 60, box.y + y - 40, { steps: 5 });
  await evaluation.mouse.up();
  await expect(runs(evaluation)).toHaveValue(main[0]);
  await expect(seed(evaluation, 104)).toBeChecked();
  // Another evaluation from the list, while the mouse stays on the chart.
  await runs(evaluation).selectOption("day13/v09_new_layout");
  await expect(told).toHaveText(/^고치기 전\(v0\.9\) · 시드 2\d\d · /);
});

test("the keyboard goes through the layouts, and a link opens the same episode", async ({ evaluation }) => {
  await expect(seed(evaluation, 104)).toBeChecked(); // the first one that has something to tell
  await seed(evaluation, 104).focus();
  await evaluation.keyboard.press("ArrowRight");
  await expect(seed(evaluation, 105)).toBeChecked();
  await expect(one(evaluation).getByRole("heading")).toHaveText("시드 105");
  await runs(evaluation).selectOption("day12/warm");
  await expect(seed(evaluation, 105)).toBeChecked(); // the same layout in the other light
  await runs(evaluation).selectOption("day14/worn_0.5");
  await expect(seed(evaluation, 105)).toHaveCount(0);
  const link = evaluation.url();
  const chosen = await one(evaluation).getByRole("heading").textContent();
  await open(evaluation, new URL(link).hash.slice(1));
  await expect(runs(evaluation)).toHaveValue("day14/worn_0.5");
  await expect(one(evaluation).getByRole("heading")).toHaveText(chosen);
  for (const wrong of ["day12/layout/999", "nothing/here/1", "%"]) {
    await open(evaluation, wrong);
    await expect(runs(evaluation)).toHaveValue(main[0]);
    await expect(seed(evaluation, 104)).toBeChecked();
  }
});

// CodeMirror only draws the lines on the screen, so go there and scroll through all of them.
const lines = (page) => page.locator(".settings").evaluate(async (place) => {
  place.scrollIntoView({ block: "center" });
  const scroller = place.querySelector(".cm-scroller"), found = new Map();
  const drawn = () => new Promise((done) => requestAnimationFrame(() => requestAnimationFrame(done)));
  const start = scroller.scrollTop;
  // It moves the text again when it learns how high the lines are, so some may need another round.
  for (let top = 0, rounds = 5; ; top += 250) {
    if (top > scroller.scrollHeight) {
      if (!--rounds) break;
      top = 0;
    }
    scroller.scrollTop = top;
    await drawn();
    const height = (one) => Math.round(one.getBoundingClientRect().top);
    const lines = new Map([...place.querySelectorAll(".cm-line")].map((line) => [height(line), line]));
    for (const number of place.querySelectorAll(".cm-lineNumbers .cm-gutterElement")) {
      const line = number.style.visibility !== "hidden" && lines.get(height(number));
      if (line) found.set(Number(number.textContent), [line.textContent, line.classList.contains("changed")]);
    }
    if (top + scroller.clientHeight >= scroller.scrollHeight && found.size === Math.max(...found.keys())) break;
  }
  scroller.scrollTop = start;
  await drawn();
  return [...found].sort(([a], [b]) => a - b).map(([number, [text, changed]]) => ({ number, text, changed }));
});

test("each evaluation shows the settings of its commit and marks what is new in them", async ({ evaluation }) => {
  const commits = ["day12/layout", ...main.slice(1, 3), "day13/fix4_layout", "day14/none"];
  let before;
  for (const name of commits) {
    const { code } = tables[name][0], commit = code.replace("+", "");
    await runs(evaluation).selectOption(name);
    const lead = evaluation.locator("section", { hasText: "이 평가에 쓴 설정 파일" }).locator(".lead");
    await expect(lead).toContainText(`커밋 ${code}`);
    expect(/커밋하지 않은 변경/.test(await lead.textContent())).toBe(code.endsWith("+"));
    const shown = await lines(evaluation);
    expect(shown.map(({ text }) => text).join("\n")).toBe(git("show", `${commit}:config/robo_cleaner.toml`));
    const added = before ? diff(before, commit, "config/robo_cleaner.toml").split("\n").filter((line) => /^\+(?!\+\+)/.test(line)) : [];
    expect(shown.filter(({ changed }) => changed).map(({ text }) => `+${text}`)).toEqual(added);
    const told = added.length ? `앞 설정에 없던 줄 ${added.length}개를 칠했습니다.` : "앞 설정에 없던 줄은 없고 빠진 줄만 있습니다.";
    await expect(lead).toContainText(before ? told : "비교할 앞 설정이 없습니다.");
    if (added.length) await expect(evaluation.locator(".cm-line.changed").first()).toBeInViewport();
    before = commit;
  }
});

test("the settings can be searched but not changed", async ({ evaluation }) => {
  await runs(evaluation).selectOption("day13/v091_same_layout");
  const before = await lines(evaluation);
  await file(evaluation).focus();
  await expect(file(evaluation)).toHaveAttribute("aria-readonly", "true");
  await evaluation.keyboard.type("x = 1");
  await evaluation.keyboard.press("Backspace");
  await evaluation.keyboard.press("Enter");
  expect(await lines(evaluation)).toEqual(before);
  await evaluation.keyboard.press("ControlOrMeta+f");
  const search = evaluation.getByRole("textbox", { name: "찾을 말" });
  await expect(search).toBeFocused();
  await expect(evaluation.locator(".cm-search input[name=replace]")).toHaveCount(0);
  await expect(evaluation.locator(".cm-search")).not.toContainText(/[A-Za-z]/);
  await evaluation.keyboard.type("carry_offset_m");
  await evaluation.keyboard.press("Enter");
  await expect(evaluation.locator(".cm-searchMatch-selected")).toHaveText("carry_offset_m");
  await expect(evaluation.locator(".cm-searchMatch-selected")).toBeInViewport();
  await evaluation.keyboard.press("Escape");
  await expect(search).toHaveCount(0);
  const first = () => evaluation.locator(".settings").evaluate((place) => {
    const { top } = place.querySelector(".cm-scroller").getBoundingClientRect();
    return [...place.querySelectorAll(".cm-line")].find((line) => line.getBoundingClientRect().bottom > top + 6).textContent;
  });
  const section = evaluation.getByLabel("절");
  await section.selectOption({ label: "io" });
  await expect.poll(first).toMatch(/^\[io\]/);
  await section.focus();
  for (const next of ["io.random_layout", "perception", "decision"]) { // from one to the next with the keyboard
    await evaluation.keyboard.press("ArrowDown");
    await expect.poll(first).toMatch(new RegExp(`^\\[${next}\\]`));
  }
  await runs(evaluation).selectOption("day12/layout"); // other settings begin again without a section
  await expect(section).toHaveValue("");
});

test("every colour of the settings can be read", async ({ evaluation }) => {
  await runs(evaluation).selectOption("day13/v091_same_layout"); // the first evaluation has nothing new
  await evaluation.locator(".settings").scrollIntoViewIfNeeded(); // only the part in the window is there
  await expect(evaluation.locator(".cm-line.changed").first()).toBeInViewport();
  await expect(evaluation.locator(".cm-line.changed span", { hasText: /^# / }).first()).toBeAttached(); // the colours come after the words
  const colours = await evaluation.locator(".cm-line, .cm-line span, .cm-gutterElement").evaluateAll((all) => all.map((one) => {
    let back = one;
    while (/^rgba\(.*, 0\)$/.test(getComputedStyle(back).backgroundColor)) back = back.parentElement;
    const kind = ["changed", "cm-line"].find((name) => one.closest(`.${name}`)) ?? "number";
    return [one.textContent, kind, getComputedStyle(one).color, getComputedStyle(back).backgroundColor];
  }));
  const paper = (kind) => [...new Set(colours.filter(([, one]) => one === kind).map(([, , , back]) => back))];
  expect(paper("changed")).toHaveLength(1); // the lines that are new in these settings are among them
  expect(paper("cm-line")).toHaveLength(1);
  expect(paper("changed")).not.toEqual(paper("cm-line"));
  for (const [text, , front, back] of colours) expect(contrast(front, back), text).toBeGreaterThan(4.5);
});

test("a clone without the old commits shows the present settings and says so", async ({ page }) => {
  const clone = (history) => serve(page, ({ now }) => ({ texts: [], at: {}, ids: {}, now, history }));
  await clone("shallow clone");
  await open(page);
  await expect(page.getByText("git fetch --unshallow")).toBeVisible();
  expect((await lines(page)).map(({ text }) => text).join("\n")).toBe(git("show", "HEAD:config/robo_cleaner.toml"));
  await clone("no repository"); // a folder that never was a clone
  await open(page);
  await expect(page.getByText("이 폴더에는 Git 이력이 없습니다.")).toBeVisible();
});

test("a finger can use everything, and no keyboard opens over the settings", async ({ browser }) => {
  const page = await browser.newPage({ ...devices["iPhone 13"], defaultBrowserType: undefined });
  await open(page);
  await page.locator(".card", { hasText: "106" }).tap();
  await expect(one(page).getByRole("heading")).toHaveText("시드 106");
  await page.locator(".history svg").scrollIntoViewIfNeeded();
  const { x, y } = await page.locator(".history svg").boundingBox();
  const dot = (await chart(page)).columns[5].dots[6];
  await page.touchscreen.tap(x + dot.x, y + dot.y);
  await expect(runs(page)).toHaveValue(main[5]);
  await file(page).tap();
  expect(await page.evaluate(() => document.activeElement.isContentEditable)).toBe(false);
  await page.close();
});

test("nothing is wider than the screen", async ({ evaluation }) => {
  for (const [width, height] of [[320, 600], [390, 800], [768, 1024], [1000, 700], [1280, 900]]) {
    await evaluation.setViewportSize({ width, height });
    await expect.poll(() => evaluation.evaluate(() => {
      const svg = document.querySelector(".history svg"), inside = svg.parentElement.clientWidth;
      const last = Math.max(...[...svg.querySelectorAll(".dot")].map((dot) => dot.cx.baseVal.value));
      const [card] = document.querySelectorAll(".card"); // wide enough for a finger
      return [document.documentElement.scrollWidth - innerWidth, svg.clientWidth <= inside, last < svg.clientWidth, card.offsetWidth >= 44];
    })).toEqual([0, true, true, true]);
    // No name in the menu is broken into its letters.
    expect(await evaluation.locator("nav a").evaluateAll((all) => all.filter((one) => one.offsetHeight > 40).map((one) => one.textContent))).toEqual([]);
    // The names under the widest chart are whole, and none covers another.
    await runs(evaluation).selectOption("day12/warm");
    await expect.poll(() => evaluation.locator(".history svg").evaluate((svg) => {
      const frame = svg.getBoundingClientRect(), words = [...svg.querySelectorAll(".name, .tick text, .lane")].map((one) => [one.textContent, one.getBoundingClientRect()]);
      const cut = words.filter(([, { left, right }]) => left < frame.left || right > frame.right).map(([text]) => text);
      const covered = words.flatMap(([text, a], i) => words.slice(i + 1)
        .filter(([, b]) => Math.min(a.right, b.right) > Math.max(a.left, b.left) && Math.min(a.bottom, b.bottom) > Math.max(a.top, b.top) + 2)
        .map(([other]) => `${text}×${other}`));
      return [svg.querySelectorAll(".name").length, cut, covered];
    })).toEqual([7, [], []]);
    await runs(evaluation).selectOption("day12/layout");
  }
});

test("every page leads to its source and to the licence", async ({ page }) => {
  const source = "https://github.com/Kwangseok-Won/robo-cleaner";
  for (const name of Object.keys(PAGES)) {
    await page.goto(`/${name}`);
    const links = page.getByRole("contentinfo").getByRole("link");
    expect(await links.evaluateAll((all) => all.map((one) => [one.textContent, one.href])), name)
      .toEqual([["소스 코드", source], ["AGPL-3.0-or-later", `${source}/blob/main/LICENSE`]]);
    await expect(links.first()).toBeVisible();
  }
});

test("the pages lead to each other, and this one loads nothing of the scene", async ({ page }) => {
  await open(page);
  await page.waitForLoadState("networkidle");
  const loaded = await page.evaluate(() => performance.getEntriesByType("resource").map(({ name, decodedBodySize }) => [name, decodedBodySize]));
  expect(loaded.filter(([url]) => url.endsWith(".stl"))).toEqual([]);
  expect(loaded.reduce((sum, [, size]) => sum + size, 0)).toBeLessThan(1_500_000);
  const links = page.getByRole("navigation", { name: "화면" });
  await expect(links.getByRole("link", { name: "평가" })).toHaveAttribute("aria-current", "page");
  await links.getByRole("link", { name: "소개" }).click();
  await expect(page).toHaveURL(/\/index\.html$/);
  await expect(links.getByRole("link", { name: "소개" })).toHaveAttribute("aria-current", "page");
  await links.getByRole("link", { name: "평가" }).click();
  await expect(file(page)).toBeVisible();
});
