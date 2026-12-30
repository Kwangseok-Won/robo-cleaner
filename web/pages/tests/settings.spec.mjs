import { readdirSync, readFileSync } from "node:fs";
import { devices, expect, test as base } from "@playwright/test";
import { csvParse } from "d3";
import { contrast } from "./contrast.mjs";
import { diff, git, root } from "./git.mjs";
import { serve } from "./served.mjs";

const FILE = "config/robo_cleaner.toml";

// The commits of the evaluations with different settings, oldest first. docs/fixes.md
const names = { "0ff44ad": "v0.9", "9e3e8f7": "D-01", "815e1b9": "D-06, D-02", "75519c0": "D-03, v1.0", "2d62c28": "v1.0에 오차를 넣음", now: "지금의 설정" };
const ids = Object.keys(names);
// The present settings of these tests are those of an old commit, so a later change of the file breaks none of them.
const commit = (id) => (id === "now" ? "cf2d726" : id);
const text = (id) => git("show", `${commit(id)}:${FILE}`);

// Every code in the tables of the evaluations, as the page writes it: the first seven signs of the commit,
// and another one when something was not committed.
const short = (code) => code.slice(0, 7) + (code.endsWith("+") ? "+" : "");
const codes = [...new Set(["day12", "day13", "day14"].flatMap((day) => {
  const folder = new URL(`docs/demo/${day}/`, root);
  return readdirSync(folder).filter((name) => name.endsWith(".csv")).map((name) => short(csvParse(readFileSync(new URL(name, folder), "utf8"))[0].code));
}))];
const signed = (id) => codes.filter((code) => id !== "now" && code.endsWith("+") && text(code.slice(0, -1)) === text(id));
const option = (id) => (id === "now" ? names[id] : `${names[id]} · ${id}${signed(id).includes(`${id}+`) ? "+" : ""}`);

// What Git says about two of them: the lines that only one side has, and the number of places.
function difference(before, after) {
  const hunks = diff(commit(before), commit(after), FILE).match(/^@@ .*$/gm) ?? [];
  const only = (id, sign) => hunks.flatMap((hunk) => {
    const [, start, count = 1] = hunk.match(new RegExp(`\\${sign}(\\d+)(?:,(\\d+))?`)).map((part) => part && (Number(part) || part));
    return text(id).split("\n").slice(start - 1, start - 1 + Number(count)).map((line, i) => [start + i, line]);
  });
  return { places: hunks.length, before: only(before, "-"), after: only(after, "+") };
}

const choice = (page, name) => page.getByRole("combobox", { name });
const press = (page, name) => page.getByRole("button", { name, exact: true }).click();
const said = (page) => page.getByRole("status");
const side = (page, name) => page.getByRole("textbox", { name });
const phone = { ...devices["iPhone 13"], defaultBrowserType: undefined };

// What a person sees on one side: every row with its height in the whole text, its number and
// whether it is marked. A long line has several rows, and only the first of them has the number.
const rows = (page, which) => page.locator(`.diff .editor.${which}`).evaluate((editor) => {
  const { top } = editor.querySelector(".view-lines").getBoundingClientRect();
  const at = (one) => Math.round(one.getBoundingClientRect().top - top);
  const find = (what) => [...editor.querySelectorAll(what)];
  const numbers = new Map(find(".line-numbers").map((one) => [at(one), Number(one.textContent)]));
  const marked = new Set(find(":is(.line-insert, .line-delete)").map(at));
  return find(".view-line").map((row) => [at(row), { number: numbers.get(at(row)), text: row.textContent.replaceAll("\u00a0", " "), marked: marked.has(at(row)) }]);
});
function linesOf(rows) {
  const lines = [];
  for (const [, row] of [...rows].sort(([a], [b]) => a - b)) {
    if (row.number) lines.push({ ...row });
    else if (lines.length) lines.at(-1).text += row.text;
  }
  return lines;
}
const read = async (page, which) => linesOf(await rows(page, which));
// The editor draws only what is in sight, so somebody goes through the text.
async function readAll(page, which) {
  const seen = new Map();
  await page.locator(`.diff .editor.${which}`).getByRole("textbox").focus();
  await page.keyboard.press("ControlOrMeta+Home");
  for (let before = -1; seen.size > before; await page.keyboard.press("PageDown")) {
    before = seen.size;
    await page.evaluate(() => new Promise((done) => { requestAnimationFrame(() => requestAnimationFrame(done)); }));
    for (const [at, row] of await rows(page, which)) seen.set(at, row);
  }
  return linesOf(seen);
}
const marks = async (page) => {
  const [before, after] = await Promise.all(["original", "modified"].map((which) => read(page, which)));
  const only = (lines) => lines.filter(({ marked }) => marked).map(({ number, text }) => [number, text]);
  return { before: only(before), after: only(after) };
};

// The page with the settings of a test, with fewer commits, with one that brings the settings of
// another one back, or in a clone with another history.
const change = (page, { texts = {}, keep = () => true, back = {}, ids = {}, history } = {}) => serve(page, (built) => {
  const codes = Object.keys(built.at), indexOf = (id) => built.at[codes.find((code) => code.startsWith(id))];
  const others = Object.entries(texts).map(([id, words]) => [indexOf(id), words]);
  const at = codes.map((code) => [code, code.slice(0, 7)]).filter(([, id]) => keep(id)).map(([code, id]) => [code, indexOf(back[id] ?? id)]);
  return {
    texts: built.texts.map((words, i) => others.find(([index]) => index === i)?.[1] ?? words),
    at: Object.fromEntries(at), ids: Object.fromEntries(at.map(([code]) => [code, ids[code.slice(0, 7)] ?? built.ids[code]])), now: texts.now ?? text("now"), history: history ?? built.history,
  };
});
async function open(page, pair = "") {
  await page.goto("about:blank");
  await page.goto(`/settings.html${pair && `#${pair}`}`);
  await expect(said(page)).toHaveText(/곳입니다|같습니다/);
}

const test = base.extend({
  settings: async ({ page }, use) => {
    const problems = [];
    page.on("pageerror", (error) => problems.push(error.message));
    page.on("console", (message) => { if (["error", "warning"].includes(message.type())) problems.push(message.text()); });
    await page.setViewportSize({ width: 1280, height: 1500 });
    await change(page);
    await open(page);
    await use(page);
    expect(problems).toEqual([]);
  },
});

const counted = ({ places, before, after }, more = 0) => `달라진 곳은 ${places + more}곳입니다. 앞 설정에만 있는 줄은 ${before.length + more}개, 뒤 설정에만 있는 줄은 ${after.length + more}개입니다.`;

test("the present settings are those of the last commit", async ({ page }) => {
  const committed = git("show", `HEAD:${FILE}`).replace(/^\ufeff/, "").split(/\r?\n/);
  if (committed.at(-1)) committed.push(""); // the editor always has a row behind the last line
  // Monaco draws a tab as blanks up to the next stop, and every other blank as one.
  const drawn = (line) => new RegExp(`^${line.split("\t").map((part) => part.replaceAll("\u00a0", " ").replace(/[\\^$.*+?()[\]{}|]/g, "\\$&")).join(" +")}$`);
  await page.setViewportSize({ width: 1280, height: 900 });
  await open(page, "now/now"); // as it was built. Beside a longer text its last row would be far below
  await page.getByLabel("같은 부분 접기").uncheck();
  await expect.poll(async () => {
    const lines = await readAll(page, "modified");
    return [lines.length, ...committed.flatMap((line, i) => (drawn(line).test(lines[i]?.text) ? [] : [[i + 1, line, lines[i]?.text]]))];
  }).toEqual([committed.length]);
});

test("it opens with what the fixes changed, and offers every version", async ({ settings }) => {
  await expect(choice(settings, "앞 설정")).toHaveValue("0ff44ad");
  await expect(choice(settings, "뒤 설정")).toHaveValue("75519c0");
  for (const name of ["앞 설정", "뒤 설정"]) {
    expect(await choice(settings, name).locator("option").allTextContents()).toEqual(ids.map(option));
  }
});

test("the parts of a line have their colours, and all of them can be read", async ({ settings }) => {
  // The same lines are new on the right, and gone on the left when the two change places.
  for (const [pair, which, mark] of [["0ff44ad/75519c0", "modified", "line-insert"], ["75519c0/0ff44ad", "original", "line-delete"]]) {
    await open(settings, pair);
    const editor = settings.locator(`.diff .editor.${which}`);
    const colour = (words) => editor.locator(".view-line span span", { hasText: words }).first().evaluate((one) => getComputedStyle(one).color);
    const seen = {
      name: await colour(/^carry_offset_m$/), number: await colour(/^-0\.002$/), comment: await colour(/^#\sAim/),
      line: await editor.locator(".line-numbers").first().evaluate((one) => getComputedStyle(one).color),
    };
    expect(seen).toMatchObject({ name: "rgb(21, 92, 179)", number: "rgb(138, 59, 18)", comment: "rgb(74, 96, 114)" });
    // Monaco paints the background of a changed line behind the text, so its colour comes from a picture.
    const picture = await settings.locator(".diff").screenshot();
    const paper = await settings.evaluate(async ([bytes, which, mark]) => {
      const image = await createImageBitmap(await (await fetch(`data:image/png;base64,${bytes}`)).blob());
      const canvas = new OffscreenCanvas(image.width, image.height).getContext("2d", { willReadFrequently: true });
      canvas.drawImage(image, 0, 0);
      const box = document.querySelector(".diff").getBoundingClientRect();
      const at = (one) => { const { right, top, height } = one.getBoundingClientRect(); return `rgb(${[...canvas.getImageData(right - box.left - 40, top - box.top + height / 2, 1, 1).data].slice(0, 3)})`; };
      return { plain: at(document.querySelector(`.editor.${which} .view-line`)), marked: at(document.querySelector(`.editor.${which} .${mark}`)) };
    }, [picture.toString("base64"), which, mark]);
    expect(paper.marked).not.toBe(paper.plain);
    for (const [where, back] of Object.entries(paper)) {
      for (const [what, front] of Object.entries(seen)) {
        expect(contrast(front, back), `${what} on a ${where} line of the ${which} text`).toBeGreaterThan(4.5);
      }
    }
  }
});

test("both sides mark the lines that Git finds, for every pair", async ({ settings }) => {
  for (const before of ids) {
    for (const after of ids) {
      await choice(settings, "앞 설정").selectOption(before);
      await choice(settings, "뒤 설정").selectOption(after);
      const wanted = difference(before, after);
      await expect(said(settings)).toHaveText(wanted.places ? counted(wanted) : "두 설정이 같습니다.");
      await expect.poll(() => marks(settings), `${before} ${after}`).toEqual({ before: wanted.before, after: wanted.after });
      expect(new URL(settings.url()).hash).toBe(`#${before}/${after}`);
      const note = await settings.locator(".note", { hasText: "커밋하지 않은 변경" }).allTextContents();
      expect(note.flatMap((words) => words.match(/[0-9a-f]{7,40}\+/g)).sort(), `${before} ${after}`).toEqual([...new Set([before, after].flatMap(signed))].sort());
      for (const name of ["이전 달라진 곳", "다음 달라진 곳"]) {
        await expect(settings.getByRole("button", { name })).toBeEnabled({ enabled: wanted.places > 0 });
      }
    }
  }
});

test("the two can change places, and a link opens the same pair", async ({ settings }) => {
  await choice(settings, "뒤 설정").selectOption("now");
  await press(settings, "서로 바꾸기");
  await expect(choice(settings, "앞 설정")).toHaveValue("now");
  await expect(choice(settings, "뒤 설정")).toHaveValue("0ff44ad");
  await open(settings, new URL(settings.url()).hash.slice(1));
  await expect(choice(settings, "앞 설정")).toHaveValue("now");
  await settings.evaluate(() => { location.hash = "9e3e8f7/2d62c28"; });
  await expect(choice(settings, "앞 설정")).toHaveValue("9e3e8f7");
  await settings.evaluate((id) => { location.hash = `${id}/now`; }, git("rev-parse", "815e1b9").trim()); // with all 40 signs
  await expect(choice(settings, "앞 설정")).toHaveValue("815e1b9");
  // A clone without 75519c0 calls the same text b600e58.
  const lost = settings.locator("p", { hasText: "주소에 적힌 설정" });
  await open(settings, "b600e58/now");
  await expect(choice(settings, "앞 설정")).toHaveValue("75519c0");
  await expect(choice(settings, "뒤 설정")).toHaveValue("now");
  await expect(lost).toHaveCount(0);
  // What is not here is told, and the address stays for a clone that has it.
  await open(settings, "abcdef0/now");
  await expect(lost).toHaveText("주소에 적힌 설정 abcdef0는 여기에 없습니다. 대신 처음의 두 설정을 보여 줍니다.");
  await expect(choice(settings, "앞 설정")).toHaveValue("0ff44ad");
  await expect(choice(settings, "뒤 설정")).toHaveValue("75519c0");
  expect(new URL(settings.url()).hash).toBe("#abcdef0/now");
  await choice(settings, "뒤 설정").selectOption("now");
  await expect(lost).toHaveCount(0);
  expect(new URL(settings.url()).hash).toBe("#0ff44ad/now");
  // So is what looks like one of them.
  const wholeOf = (id) => git("rev-parse", id).trim(), beside = (id) => id.slice(0, 7) + (id[7] === "a" ? "b" : "a");
  const whole = wholeOf("0ff44ad"), near = beside(whole); // another commit that begins alike
  for (const wrong of ["n+ow", "0ff44a", "now+", "constructor", near]) {
    await open(settings, `${wrong}/now`);
    await expect(lost).toContainText(`설정 ${wrong}는 여기에 없습니다.`);
    expect(new URL(settings.url()).hash).toBe(`#${wrong}/now`);
  }
  // An address that does not name two of them is no choice either.
  for (const wrong of ["now/", "/now", "now", "0ff44ad/now/75519c0", "/"]) {
    await open(settings, wrong);
    await expect(settings.locator("p[role=alert]")).toHaveText("주소에는 비교할 설정 두 개를 적어야 합니다. 대신 처음의 두 설정을 보여 줍니다.");
    await expect(choice(settings, "앞 설정")).toHaveValue("0ff44ad");
    await expect(choice(settings, "뒤 설정")).toHaveValue("75519c0");
    expect(new URL(settings.url()).hash).toBe(`#${wrong}`);
  }
  // When it is here as well, both have longer names, and what they share is the name of none.
  await change(settings, { ids: { "9e3e8f7": near.padEnd(40, "0") } });
  await open(settings, `${near}/${whole}`);
  await expect(choice(settings, "앞 설정")).toHaveValue(near);
  await expect(choice(settings, "뒤 설정")).toHaveValue(whole.slice(0, 8));
  await open(settings, "0ff44ad/now");
  const shared = settings.locator("p[role=alert]");
  await expect(shared).toHaveText("주소에 적힌 0ff44ad로 시작하는 커밋이 둘 이상이라 더 긴 번호가 필요합니다. 대신 처음의 두 설정을 보여 줍니다.");
  // So it is when both have the same text.
  await change(settings, { ids: { b600e58: beside(wholeOf("75519c0")).padEnd(40, "0") } });
  await open(settings, "75519c0/now");
  await expect(shared).toHaveText("주소에 적힌 75519c0로 시작하는 커밋이 둘 이상이라 더 긴 번호가 필요합니다. 대신 처음의 두 설정을 보여 줍니다.");
  // And when the tables name another one that is not here.
  await change(settings, { keep: (code) => code !== "9e3e8f7" });
  await settings.route(/\/assets\/(?!settings_data).*\.js$/, async (route) => {
    const answer = await route.fetch();
    await route.fulfill({ response: answer, body: (await answer.text()).replaceAll("9e3e8f7", near) });
  });
  await open(settings, "0ff44ad/abcdef0");
  await expect(shared).toHaveText("주소에 적힌 설정 abcdef0는 여기에 없습니다. 주소에 적힌 0ff44ad로 시작하는 커밋이 둘 이상이라 더 긴 번호가 필요합니다. 대신 처음의 두 설정을 보여 줍니다.");
  expect(new URL(settings.url()).hash).toBe("#0ff44ad/abcdef0");
  await open(settings, `${near}/${whole}`);
  await expect(shared).toHaveText(`주소에 적힌 설정 ${near}는 여기에 없습니다. 대신 처음의 두 설정을 보여 줍니다.`);
});

test("nothing is said about the pair before", async ({ settings }) => {
  await open(settings, "0ff44ad/0ff44ad");
  // What the page says at the very moment of another choice, before the editor has compared the texts.
  const choose = (name, id) => choice(settings, name).evaluate((list, id) => {
    list.value = id;
    list.dispatchEvent(new Event("change", { bubbles: true }));
    return document.querySelector("[role=status]").textContent;
  }, id);
  for (const [name, id, ...pair] of [["뒤 설정", "75519c0", "0ff44ad", "75519c0"], ["앞 설정", "2d62c28", "2d62c28", "75519c0"], ["뒤 설정", "now", "2d62c28", "now"]]) {
    expect(await choose(name, id), pair.join(" ")).toBe("비교하는 중입니다.");
    await expect(said(settings)).toHaveText(counted(difference(...pair)));
  }
});

test("a line with other spaces is another line, like for Git", async ({ settings }) => {
  await change(settings, { texts: { now: text("now").replace("control_period_s", "  control_period_s") } });
  await open(settings, "2d62c28/now");
  await expect(said(settings)).toHaveText(counted(difference("2d62c28", "now"), 1));
});

test("what the editor leaves out of its lines is told as well", async ({ settings }) => {
  const mark = (words) => `\ufeff${words}`, same = text("75519c0"), [head, ...rest] = same.split("\n");
  const present = async (now, words, more) => {
    await change(settings, { texts: { now, ...more } });
    await open(settings, "75519c0/now");
    await expect(said(settings)).toHaveText(words);
  };
  await present(mark(same), "줄의 내용은 같습니다. 파일 맨 앞의 BOM은 뒤 설정에만 있습니다.");
  await press(settings, "서로 바꾸기");
  await expect(said(settings)).toHaveText("줄의 내용은 같습니다. 파일 맨 앞의 BOM은 앞 설정에만 있습니다.");
  await choice(settings, "뒤 설정").selectOption("now");
  await expect(said(settings)).toHaveText("두 설정이 같습니다.");
  await present(same.replaceAll("\n", "\r\n"), "줄의 내용은 같습니다. 줄바꿈 문자는 앞 설정이 LF, 뒤 설정이 CRLF입니다.");
  await present(mark(same.replace("\n", "\r\n")), "줄의 내용은 같습니다. 파일 맨 앞의 BOM은 뒤 설정에만 있습니다. 줄바꿈 문자는 앞 설정이 LF, 뒤 설정이 CRLF와 LF입니다.");
  // Both have both kinds, but in other places.
  await present(`${head}\r\n${rest.join("\n")}`, "줄의 내용은 같습니다. 줄바꿈 문자가 서로 다른 줄이 있습니다.", { "75519c0": `${head}\n${rest.join("\r\n")}` });
  // Git would call the last line another one.
  await present(same.replace(/\n$/, ""), "줄의 내용은 같습니다. 파일 끝의 줄바꿈은 앞 설정에만 있습니다.");
  await press(settings, "서로 바꾸기");
  await expect(said(settings)).toHaveText("줄의 내용은 같습니다. 파일 끝의 줄바꿈은 뒤 설정에만 있습니다.");
  // An empty file has no line and misses no end of one.
  await present("", counted({ places: 1, before: same.trimEnd().split("\n"), after: [] }));
  await present("", counted({ places: 1, before: [1], after: [] }), { "75519c0": "a = 1" });
  // Beside other lines.
  await present(mark(text("now")), `${counted(difference("75519c0", "now"))} 파일 맨 앞의 BOM은 뒤 설정에만 있습니다.`);
  const one = (before, after) => counted({ places: 1, before: Array(before), after: Array(after) }), other = " 줄바꿈 문자가 서로 다른 줄이 있습니다.";
  await present("a\nb\r\nc = 2\n", one(1, 1) + other, { "75519c0": "a\r\nb\nc = 1\n" });
  await present("c = 2\na\nb\r\n", one(1, 1) + other, { "75519c0": "c = 1\na\r\nb\n" });
  await present("a\nx = 1\r\nb\n", one(0, 1) + other, { "75519c0": "a\r\nb\n" });
  // The lines that belong together have the same ends here, although others stand at their place.
  await present("a\r\nx = 1\nb\nc\n", one(0, 1), { "75519c0": "a\r\nb\nc\n" });
  await present("a\r\nb\nc\n", one(1, 0), { "75519c0": "a\r\nx = 1\nb\nc\n" });
  await present("x = 1\na\r\nb\n", one(0, 1), { "75519c0": "a\r\nb\n" });
  await present("a\r\nb\n", one(1, 0), { "75519c0": "x = 1\na\r\nb\n" });
  await present("a\nb\nc\n", `${one(0, 1)} 파일 끝의 줄바꿈은 뒤 설정에만 있습니다.`, { "75519c0": "a\nb" });
});

test("equal lines are folded, and all of them can be seen", async ({ settings }) => {
  const folded = settings.locator(".diff .editor.modified").getByText(/같은 줄 \d+개를 접음/);
  await expect(folded).toHaveCount(2);
  const hidden = (await folded.allTextContents()).reduce((sum, words) => sum + Number(words.match(/\d+/)[0]), 0);
  const lines = await read(settings, "modified"), shown = lines.map(({ number }) => number);
  expect(hidden + lines.length).toBe(text("75519c0").split("\n").length);
  const changed = lines.filter(({ marked }) => marked).map(({ number }) => number);
  for (const near of [-3, -2, -1, 1, 2, 3]) expect(shown).toEqual(expect.arrayContaining(changed.map((number) => number + near)));
  await expect(settings.locator(".diff")).not.toContainText(/hidden|lines/);
  await settings.getByLabel("같은 부분 접기").uncheck();
  await expect(folded).toHaveCount(0);
  await side(settings, "뒤 설정").focus();
  await settings.keyboard.press("ControlOrMeta+Home");
  await expect.poll(async () => (await read(settings, "modified"))[0]).toEqual({ number: 1, text: text("75519c0").split("\n")[0], marked: false });
});

test("the buttons go from place to place", async ({ settings }) => {
  await settings.setViewportSize({ width: 1280, height: 700 });
  await choice(settings, "앞 설정").selectOption("0ff44ad");
  await choice(settings, "뒤 설정").selectOption("now");
  await settings.getByLabel("같은 부분 접기").uncheck();
  const starts = diff("0ff44ad", commit("now"), FILE).match(/^@@ .*$/gm).map((hunk) => Number(hunk.match(/\+(\d+)/)[1]));
  expect(starts.length).toBeGreaterThan(2);
  // The marked line that is nearest to the middle of the editor, and the place it belongs to.
  const place = async () => {
    const line = await settings.locator(".diff .editor.modified").evaluate((editor) => {
      const at = (what) => [...editor.querySelectorAll(what)].map((one) => [one.getBoundingClientRect().top, Number(one.textContent)]);
      const { top, height } = editor.getBoundingClientRect(), away = ([y]) => Math.abs(y - top - height / 2);
      const [near] = at(".line-insert").sort((a, b) => away(a) - away(b));
      return at(".line-numbers").filter(([y, number]) => number && y < near[0] + 1).sort(([a], [b]) => b - a)[0][1];
    });
    return starts.findLast((start) => start <= line);
  };
  const [first, second, ...rest] = starts;
  for (const [way, start] of [["다음", first], ["다음", second], ["이전", first], ["이전", rest.at(-1)], ["다음", first]]) {
    await press(settings, `${way} 달라진 곳`);
    await expect.poll(place, `${way} ${start}`).toBe(start);
  }
  // In a low window the page goes along.
  await settings.setViewportSize({ width: 900, height: 395 });
  await settings.evaluate(() => scrollTo(0, 0));
  for (let i = 0; i < starts.length; i++) {
    await press(settings, "다음 달라진 곳");
    await expect.poll(() => settings.locator(".diff .editor.modified .line-insert").evaluateAll((all) => all.some((one) => {
      const { top, bottom } = one.getBoundingClientRect();
      return top >= 0 && bottom <= innerHeight;
    })), `${i}`).toBe(true);
    await settings.evaluate(() => scrollTo(0, 0));
  }
});

test("nobody can change a text or start a command, but everybody can search", async ({ settings }) => {
  const before = [await read(settings, "original"), await read(settings, "modified")];
  for (const name of ["앞 설정", "뒤 설정"]) {
    await side(settings, name).focus();
    await settings.keyboard.type("x = 1");
    await settings.keyboard.press("Backspace");
    await settings.keyboard.press("F1");
  }
  await settings.waitForTimeout(300);
  expect([await read(settings, "original"), await read(settings, "modified")]).toEqual(before);
  await expect(settings.locator(".quick-input-widget:visible")).toHaveCount(0);
  await settings.keyboard.press("ControlOrMeta+f");
  await settings.keyboard.type("tilt_max_deg");
  await expect(settings.locator(".diff .editor.modified .findMatch, .diff .editor.modified .currentFindMatch").first()).toBeVisible();
  await expect(settings.locator(".find-widget.visible")).toContainText("1의 1");
  await expect(settings.locator(".find-widget.visible input, .find-widget.visible textarea").first()).toHaveAttribute("aria-label", "찾기");
  await settings.keyboard.press("Escape");
  await expect(settings.locator(".find-widget.visible")).toHaveCount(0);
});

test("the keyboard goes in and out of the editor", async ({ settings }) => {
  await settings.getByLabel("같은 부분 접기").focus();
  const inside = () => settings.evaluate(() => Boolean(document.activeElement.closest(".diff")));
  const seen = [];
  for (let i = 0; i < 12; i++) {
    await settings.keyboard.press("Tab");
    seen.push(await inside());
  }
  expect(seen[0]).toBe(true);
  expect(seen.at(-1)).toBe(false);
});

test("a phone, a tablet and a narrow window get an explanation and load no editor", async ({ browser }) => {
  const tablet = { ...devices["iPad Pro 11 landscape"], defaultBrowserType: undefined }; // wide enough, but without a mouse
  for (const options of [phone, tablet, { viewport: { width: 880, height: 800 } }]) {
    const page = await browser.newPage(options);
    const loaded = [], problems = [];
    page.on("pageerror", (error) => problems.push(error.message));
    page.on("request", (request) => loaded.push(new URL(request.url()).pathname));
    await page.goto("/settings.html");
    await expect(page.getByText("PC에서 여는 화면입니다.")).toBeVisible();
    await page.waitForLoadState("networkidle");
    expect(loaded.filter((path) => /diff-|worker|codicon/.test(path))).toEqual([]);
    expect(await page.evaluate(() => document.documentElement.scrollWidth - innerWidth)).toBe(0);
    if (!options.isMobile) {
      await page.setViewportSize({ width: 1000, height: 800 });
      await expect(said(page)).toHaveText(/곳입니다/);
      await page.setViewportSize({ width: 880, height: 800 });
      await expect(page.locator(".diff")).toHaveCount(0);
    }
    await page.getByRole("link", { name: "평가 화면" }).click();
    await expect(page).toHaveURL(/eval\.html/);
    expect(problems).toEqual([]);
    await page.close();
  }
});

// A pen that works only by touching is exact but cannot hover. Some touch screens say that they can hover.
for (const [who, what] of [["a pen that cannot hover", "any-hover"], ["a finger that says it can hover", "any-pointer"]]) {
  test(`${who} is no mouse, for the page and for the link to it`, async ({ page }) => {
    await page.setViewportSize({ width: 1280, height: 900 });
    let changed = 0;
    await page.route(/\.(?:js|css)$/, async (route) => { // the browser of the tests always has a mouse
      const answer = await route.fetch();
      const body = (await answer.text()).replace(new RegExp(`\\(${what}: ?\\w+\\)`, "g"), () => { changed++; return "(max-width: 0px)"; });
      await route.fulfill({ response: answer, body });
    });
    await page.goto("/settings.html");
    await expect(page.getByText("PC에서 여는 화면입니다.")).toBeVisible();
    await expect(page.locator(".diff")).toHaveCount(0);
    await page.goto("/eval.html#day13/fix2_layout/107");
    await expect(page.getByRole("heading", { name: "시드 107" })).toBeVisible();
    await expect(page.getByText("앞 설정과 나란히 비교")).toBeHidden();
    expect(changed).toBeGreaterThan(1);
  });
}

test("the evaluation page leads to the pair of its settings", async ({ page, browser }) => {
  await page.setViewportSize({ width: 1280, height: 900 });
  const link = (where) => where.getByRole("link", { name: "앞 설정과 나란히 비교" });
  const pairs = { "day13/fix2_layout/107": "9e3e8f7/815e1b9", "day13/v10_new_layout/200": "815e1b9/75519c0", "day14/none/200": "75519c0/2d62c28" };
  for (const [episode, pair] of Object.entries(pairs)) {
    await page.goto("about:blank");
    await page.goto(`/eval.html#${episode}`);
    await link(page).click();
    await expect(page).toHaveURL(new RegExp(`/settings\\.html#${pair}$`));
    await expect(said(page)).toHaveText(/곳입니다/);
  }
  await page.goto("/eval.html#day12/layout/107"); // the oldest has nothing before it
  await expect(page.getByRole("heading", { name: "시드 107" })).toBeVisible();
  await expect(page.getByText("앞 설정과 나란히 비교")).toHaveCount(0);
  const small = await browser.newPage(phone);
  await small.goto("/eval.html#day13/fix2_layout/107");
  await expect(small.getByRole("heading", { name: "시드 107" })).toBeVisible();
  await expect(link(small)).toBeHidden();
  await small.close();
});

test("the evaluation page compares with the settings just before and says so when they are not here", async ({ settings: page }) => {
  const lead = page.locator("section", { hasText: "이 평가에 쓴 설정 파일" }).locator(".lead"), link = page.getByRole("link", { name: "나란히 비교" });
  const visit = async (options, episode = "day13/fix2_layout/107", code = "815e1b9") => {
    await change(page, options);
    await page.goto("about:blank");
    await page.goto(`/eval.html#${episode}`);
    await expect(lead).toContainText(`커밋 ${code}`);
  };
  await visit({ keep: (code) => code !== "9e3e8f7", history: "shallow clone" });
  const older = `앞 버전 D-01(9e3e8f7)은 여기에 없어 v0.9(0ff44ad)의 설정과 비교했습니다. 거기에 없던 줄 ${difference("0ff44ad", "815e1b9").after.length}개를 칠했습니다. git fetch --unshallow`;
  await expect(lead).toContainText(older);
  await expect(link).toHaveText("v0.9의 설정과 나란히 비교");
  await expect(link).toHaveAttribute("href", "./settings.html#0ff44ad/815e1b9");
  // D-06 comes between the two, but it has the same settings as D-02.
  await visit({ keep: (code) => code !== "9e3e8f7", history: "shallow clone" }, "day13/fix3_layout/107", "19b7022");
  await expect(lead).toContainText(older);
  await visit({ keep: (code) => code !== "0ff44ad" }, "day13/fix1_layout/107", "9e3e8f7"); // v0.9 is here as c8b57ef
  await expect(lead).toContainText(`앞 설정에 없던 줄 ${difference("0ff44ad", "9e3e8f7").after.length}개를 칠했습니다.`);
  await expect(link).toHaveAttribute("href", "./settings.html#c8b57ef/9e3e8f7");
  await visit({ keep: (code) => code === "815e1b9" });
  await expect(lead).toContainText("앞 버전 D-01(9e3e8f7)은 여기에 없어 비교하지 않았습니다.");
  await expect(link).toHaveCount(0);
  // An empty file is here, and every line is new.
  await visit({ texts: { "9e3e8f7": "" } });
  await expect(lead).toContainText(`앞 설정에 없던 줄 ${text("815e1b9").trimEnd().split("\n").length}개를 칠했습니다.`);
  await expect(link).toHaveAttribute("href", "./settings.html#9e3e8f7/815e1b9");
  await page.getByRole("textbox", { name: "설정 파일 내용" }).press("ControlOrMeta+Home");
  await expect(page.locator(".cm-line").first()).toBeInViewport();
  expect(await page.locator(".cm-line:not(.changed)").count()).toBe(0);
  // The last evaluation has the settings of the second one again. Those before it are still the newer ones.
  await visit({ back: { "2d62c28": "9e3e8f7" } }, "day14/none/200", "2d62c28");
  await expect(lead).toContainText("앞 설정에 없던 줄은 없고 빠진 줄만 있습니다.");
  await expect(link).toHaveAttribute("href", "./settings.html#75519c0/9e3e8f7");
});

test("a clone without the commits of some evaluations says how many", async ({ settings }) => {
  const note = settings.locator(".note", { hasText: "평가 때의 커밋" });
  const offered = () => choice(settings, "앞 설정").locator("option").evaluateAll((all) => all.map(({ value }) => value));
  const clone = async (keep, history = "shallow clone") => { await change(settings, { keep, history }); await open(settings); };
  await clone(() => true);
  expect(await offered()).toEqual(ids);
  await expect(note).toHaveCount(0);

  await clone((code) => code !== "9e3e8f7");
  expect(await offered()).toEqual(ids.filter((id) => id !== "9e3e8f7"));
  await expect(note).toContainText("평가 때의 커밋 1개가 없어");

  // Without the fixes it opens with the present settings on the right, never with the same ones twice.
  for (const few of [["2d62c28"], ["b600e58"], ["0ff44ad", "2d62c28"]]) {
    await clone((code) => few.includes(code));
    expect(await offered()).toEqual([...few, "now"]);
    await expect(choice(settings, "앞 설정")).toHaveValue(few[0]);
    await expect(choice(settings, "뒤 설정")).toHaveValue("now");
  }

  // Nor when the present ones are the oldest ones again.
  await change(settings, { keep: (code) => ["0ff44ad", "2d62c28"].includes(code), texts: { now: text("0ff44ad") } });
  await open(settings);
  await expect(choice(settings, "앞 설정")).toHaveValue("0ff44ad");
  await expect(choice(settings, "뒤 설정")).toHaveValue("2d62c28");

  // v0.9 is here as c8b57ef, which ran later. It is still the oldest version.
  await clone((code) => code !== "0ff44ad");
  expect(await offered()).toEqual(["c8b57ef", ...ids.slice(1)]);
  await expect(choice(settings, "앞 설정")).toHaveValue("c8b57ef");
  await expect(choice(settings, "뒤 설정")).toHaveValue("75519c0");

  // A code in a table that is no commit is missing as well, also one that every object knows.
  await settings.route(/\/assets\/(?!settings_data).*\.js$/, async (route) => {
    const answer = await route.fetch();
    await route.fulfill({ response: answer, body: (await answer.text()).replaceAll("0ff44ad", "constructor") });
  });
  await open(settings);
  expect(await offered()).toEqual(["c8b57ef", ...ids.slice(1)]);
  await settings.goto("/eval.html#day13/fix1_layout/107");
  await expect(settings.getByText(`앞 설정에 없던 줄 ${difference("c8b57ef", "9e3e8f7").after.length}개를 칠했습니다.`)).toBeVisible();

  // What helps depends on what is here.
  for (const [history, ways] of Object.entries({ "shallow clone": ["git fetch --unshallow"], "whole clone": ["git fetch 원격이름 main", "git remote"], "no repository": ["git clone"] })) {
    await clone(() => false, history);
    expect(await offered()).toEqual(["now"]);
    await expect(said(settings)).toHaveText("두 설정이 같습니다.");
    await expect(note).toContainText(`평가 때의 커밋 ${new Set(codes.map((code) => code.replace("+", ""))).size}개가 없어`);
    expect(await note.locator("code").allTextContents()).toEqual(ways);
  }
});

test("an editor that cannot be loaded leaves a message", async ({ page }) => {
  await page.setViewportSize({ width: 1280, height: 900 });
  await page.route("**/diff-*.js", (route) => route.abort());
  await page.goto("/settings.html");
  await expect(page.getByRole("alert")).toContainText("비교 화면을 불러오지 못했습니다.");
});

test("the comparison fits in the window, also with all lines", async ({ settings }) => {
  for (const [width, height, fold] of [[900, 700, true], [1024, 768, true], [1280, 860, true], [1920, 1080, true], [1280, 860, false]]) {
    await settings.setViewportSize({ width, height });
    await settings.getByLabel("같은 부분 접기").setChecked(fold);
    await expect.poll(() => settings.evaluate(() => {
      const [box, left, right] = [".diff", ".diff .editor.original", ".diff .editor.modified"].map((one) => document.querySelector(one).getBoundingClientRect());
      const words = [...document.querySelectorAll(".diff .view-line > span")].map((one) => [one, one.closest(".editor")].map((it) => it.getBoundingClientRect()));
      return [
        document.documentElement.scrollWidth - innerWidth, box.height < innerHeight,
        left.width > 0.4 * box.width, right.width > 0.4 * box.width, Math.abs(right.right - box.right) < 3,
        words.every(([line, editor]) => line.right <= editor.right), // no long line is cut
        box.bottom - Math.max(...words.map(([line]) => line.bottom)) < 60, // and nothing is empty below
      ];
    })).toEqual([0, true, true, true, true, true, true]);
  }
  // At the end of the text the wheel moves the page, so nobody is caught in the editor.
  await side(settings, "뒤 설정").focus();
  await settings.keyboard.press("ControlOrMeta+End");
  await settings.evaluate(() => scrollTo(0, 0));
  const { x, y } = await settings.locator(".diff").boundingBox();
  await settings.mouse.move(x + 900, y + 200);
  await expect.poll(async () => {
    await settings.mouse.wheel(0, 300);
    return settings.evaluate(() => scrollY);
  }).toBeGreaterThan(20);
});
