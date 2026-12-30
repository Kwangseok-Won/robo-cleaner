// What goes into the built pages.
import { execFileSync } from "node:child_process";
import { appendFileSync, cpSync, mkdirSync, mkdtempSync, readFileSync, readdirSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";
import { expect, test as base } from "@playwright/test";
import { PAGES, readSettings, settings } from "../plugins.js";

// A small repository with three versions of the settings. The last one is not committed.
const test = base.extend({
  repository: async ({}, use) => {
    const folder = mkdtempSync(join(tmpdir(), "settings-"));
    const own = ["user.name=test", "user.email=test@example.invalid", "commit.gpgSign=false", "core.autocrlf=false", "core.hooksPath=none"].flatMap((setting) => ["-c", setting]);
    const git = (...words) => execFileSync("git", [...own, ...words], { cwd: folder, encoding: "utf8" }).trim();
    const write = (name, text) => writeFileSync(join(folder, name), text);
    for (const name of ["config", "docs/demo/day12", "docs/demo/day13", "docs/demo/day14"]) mkdirSync(join(folder, name), { recursive: true });
    git("init", "-q", "--object-format=sha1"); // some names below are alike only there
    const [first, second] = ["a = 1\n", "a = 2\n"].map((text) => {
      write("config/robo_cleaner.toml", text);
      git("add", "-A");
      git("commit", "-q", "-m", text);
      return git("rev-parse", "--short=7", "HEAD");
    });
    write("config/robo_cleaner.toml", "a = 3  # my note\n");
    write("docs/demo/day12/one.csv", `seed,code\n100,${first}\n101,${first}\n`);
    write("docs/demo/day13/two.csv", `"seed","reason","code"\r\n"100","Missing marker IDs: [7, 8]","${second}+"\r\n`); // as other programs write it
    write("docs/demo/day14/old.csv", "seed,code\n100,0000000\n");
    write("docs/demo/day14/none.csv", "seed,code\n");
    write("docs/demo/day14/sizes.csv", "name,size\nbox,40\n"); // no evaluation
    await use({ folder, first, second, git, root: pathToFileURL(`${folder}/`) });
    rmSync(folder, { recursive: true });
  },
});

test("a build has the settings of the commits and nothing that is not committed", ({ repository: { git, root, first, second } }) => {
  const built = readSettings(root, true);
  const ids = { [first]: git("rev-parse", first), [`${second}+`]: git("rev-parse", second) };
  expect(built).toEqual({ texts: ["a = 1\n", "a = 2\n"], at: { [first]: 0, [`${second}+`]: 1 }, ids, now: "a = 2\n", history: "whole clone" });
  expect(readSettings(root, false)).toEqual({ ...built, now: "a = 3  # my note\n" }); // while developing
});

test("a clone with only the newest commit says that it is not whole", ({ repository: { folder, git, root, second } }) => {
  const clone = join(folder, "clone");
  execFileSync("git", ["clone", "-q", "--depth", "1", root.href, clone]);
  cpSync(join(folder, "docs"), join(clone, "docs"), { recursive: true }); // the tables name the commits
  expect(readSettings(pathToFileURL(`${clone}/`), true)).toEqual({ texts: ["a = 2\n"], at: { [`${second}+`]: 0 }, ids: { [`${second}+`]: git("rev-parse", second) }, now: "a = 2\n", history: "shallow clone" });
});

test("a tag that is called like a commit is no commit", ({ repository: { git, root, first, second } }) => {
  const id = git("rev-parse", first);
  git("tag", first, second); // Git would take the tag
  const { at, ids, texts } = readSettings(root, true);
  expect([ids[first], texts[at[first]]]).toEqual([id, "a = 1\n"]);
});

test("only another commit that begins like a commit stops the build", ({ repository: { folder, git, root } }) => {
  const put = (type, text) => execFileSync("git", ["hash-object", "-w", "-t", type, "--stdin"], { cwd: folder, input: text, encoding: "utf8" }).trim();
  const who = "test <test@example.invalid> 0 +0000";
  const commit = (title) => put("commit", `tree ${git("rev-parse", "HEAD~:")}\nauthor ${who}\ncommitter ${who}\n\n${title}\n`);
  const id = commit("7845"), code = id.slice(0, 7);
  expect(put("blob", "3274\n").slice(0, 7)).toBe(code);
  writeFileSync(join(folder, "docs/demo/day14/twin.csv"), `seed,code\n100,${code}\n`);
  const { at, ids, texts } = readSettings(root, true);
  expect([ids[code], texts[at[code]]]).toEqual([id, "a = 1\n"]);

  const twins = ["5140", "13135"].map(commit).sort(), both = twins[0].slice(0, 7);
  writeFileSync(join(folder, "docs/demo/day14/twin.csv"), `seed,code\n100,${both}+\n`);
  expect(() => readSettings(root, true)).toThrow(`${both}+ may be ${twins.join(" or ")}`);
});

test("the server for development watches the settings file", () => {
  const watched = [];
  const code = settings.load.call({ addWatchFile: (path) => watched.push(path) }, "\0virtual:settings");
  expect(watched).toEqual([fileURLToPath(new URL("../../../config/robo_cleaner.toml", import.meta.url))]);
  expect(code).toContain(JSON.stringify(readFileSync(watched[0], "utf8")));
});

test("a build without Git has no settings, because nobody knows what is committed", ({ repository: { folder, root } }) => {
  rmSync(join(folder, ".git"), { recursive: true });
  expect(readSettings(root, true)).toEqual({ texts: [], at: {}, ids: {}, now: null, history: "no repository" });
  expect(readSettings(root, false)).toEqual({ texts: [], at: {}, ids: {}, now: "a = 3  # my note\n", history: "no repository" });
});

test("a copy without a history says so, also in the repository of something else", ({ repository: { folder } }) => {
  const copy = join(folder, "copy"); // the repository around it has other files with the same names
  for (const name of ["config", "docs"]) cpSync(join(folder, name), join(copy, name), { recursive: true });
  expect(readSettings(pathToFileURL(`${copy}/`), true)).toEqual({ texts: [], at: {}, ids: {}, now: null, history: "no repository" });
});

test("a page that misses one of its scripts says so", async ({ page }) => {
  for (const name of Object.keys(PAGES)) {
    await page.unrouteAll();
    // All of them but the first one. The page never starts then.
    await page.route("**/assets/*.js", (route) => (route.request().url().includes(`/${name.split(".")[0]}-`) ? route.continue() : route.abort()));
    await page.goto(`/${name}`);
    await expect(page.getByRole("alert"), name).toHaveText("화면을 불러오지 못했습니다. 새로 고침을 눌러 다시 시도해 주세요.");
  }
});

test("pages that were built without Git say so", async ({ page }) => {
  const pages = fileURLToPath(new URL("..", import.meta.url)), folder = mkdtempSync(join(tmpdir(), "pages-"));
  execFileSync(process.execPath, [join(pages, "node_modules/vite/bin/vite.js"), "build", "--outDir", folder, "--emptyOutDir", "--logLevel", "error"], {
    cwd: pages, env: { ...process.env, GIT_DIR: join(folder, "nothing") },
  });
  const files = readdirSync(join(folder, "assets"));
  expect(files.filter((name) => name.endsWith(".js") && readFileSync(join(folder, "assets", name), "utf8").includes("carry_offset_m"))).toEqual([]);
  await page.route("http://pages.test/**", (route) => route.fulfill({ path: join(folder, new URL(route.request().url()).pathname) }));
  await page.goto("http://pages.test/eval.html");
  await expect(page.getByText("Git 기록을 읽지 못해 설정을 넣지 않았습니다.")).toBeVisible();
  await expect(page.locator(".cm-editor")).toHaveCount(0);
  await expect(page.getByRole("status")).toContainText("30회 가운데 23회");
  for (const width of [1280, 880]) { // the page of the evaluations could not help a narrow window either
    await page.setViewportSize({ width, height: 800 });
    await page.goto("http://pages.test/settings.html");
    await expect(page.getByText("Git 기록을 읽지 못해 설정을 넣지 않았습니다.")).toBeVisible();
    await expect(page.getByText("PC에서 여는 화면입니다.")).toHaveCount(0);
    await expect(page.getByRole("combobox")).toHaveCount(0);
  }
  rmSync(folder, { recursive: true });
});

test("a commit without the settings file stops the build, because fetching would not help", ({ repository: { folder, root, git } }) => {
  const text = git("rev-parse", "HEAD:config/robo_cleaner.toml");
  const instead = { nothing: null, "a folder": [`100644,${text},config/robo_cleaner.toml/part.toml`], "a link": [`120000,${text},config/robo_cleaner.toml`] };
  for (const [what, entry] of Object.entries(instead)) {
    git("rm", "-q", "-r", "--cached", "config");
    if (entry) git("update-index", "--add", "--cacheinfo", ...entry);
    git("commit", "-q", "-m", what);
    const id = git("rev-parse", "HEAD");
    expect(() => readSettings(root, true), what).toThrow("HEAD has no file config/robo_cleaner.toml");
    git("reset", "-q", "HEAD~");
    writeFileSync(join(folder, "docs/demo/day14/old.csv"), `seed,code\n100,${id.slice(0, 7)}\n`);
    expect(() => readSettings(root, true), what).toThrow(`${id} has no file config/robo_cleaner.toml`);
    writeFileSync(join(folder, "docs/demo/day14/old.csv"), "seed,code\n100,0000000\n");
  }
});

test("a table that names no commit stops the build, because fetching would not help", ({ repository: { folder, root, first } }) => {
  for (const code of ["unknown", "abcXYZ9", "HEAD", first.slice(1), `${first}++`, ` ${first}`, `${first} `, ""]) { // Git knows some of them
    writeFileSync(join(folder, "docs/demo/day14/old.csv"), `seed,code\n100,${code}\n`);
    expect(() => readSettings(root, true), code).toThrow(`docs/demo/day14/old.csv: the code "${code}" is no commit`);
  }
});

test("a table with two versions of the code stops the build", ({ repository: { folder, root, first, second } }) => {
  appendFileSync(join(folder, "docs/demo/day12/one.csv"), `102,${second}\n`);
  expect(() => readSettings(root, true)).toThrow(`docs/demo/day12/one.csv: seed 102 ran ${second}, and seed 100 ran ${first}`);
});
