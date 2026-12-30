// What goes into the built pages.
import { execFileSync } from "node:child_process";
import { appendFileSync, cpSync, mkdirSync, mkdtempSync, readFileSync, readdirSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";
import { expect, test as base } from "@playwright/test";
import { PAGES, readReasons, readSettings, settings, tablesOf } from "../plugins.js";
import { root } from "./git.mjs";
import { files } from "./tables.mjs";

const TABLES = ["one", "two", "old"].map((name) => `docs/demo/evaluations/${name}.csv`);
const read = (root, building, more = []) => readSettings(root, building, [...TABLES, ...more]);

// A small repository with three versions of the settings. The last one is not committed.
const test = base.extend({
  repository: async ({}, use) => {
    const folder = mkdtempSync(join(tmpdir(), "settings-"));
    const own = ["user.name=test", "user.email=test@example.invalid", "commit.gpgSign=false", "core.autocrlf=false", "core.hooksPath=none"].flatMap((setting) => ["-c", setting]);
    const git = (...words) => execFileSync("git", [...own, ...words], { cwd: folder, encoding: "utf8" }).trim();
    const write = (name, text) => writeFileSync(join(folder, name), text);
    for (const name of ["config", "docs/demo/evaluations"]) mkdirSync(join(folder, name), { recursive: true });
    git("init", "-q", "--object-format=sha1"); // some names below are alike only there
    const [first, second] = ["a = 1\n", "a = 2\n"].map((text) => {
      write("config/robo_cleaner.toml", text);
      git("add", "-A");
      git("commit", "-q", "-m", text);
      return git("rev-parse", "--short=7", "HEAD");
    });
    write("config/robo_cleaner.toml", "a = 3  # my note\n");
    write(TABLES[0], `seed,code\n100,${first}\n101,${first}\n`);
    write(TABLES[1], `"seed","reason","code"\r\n"100","Missing marker IDs: [7, 8]","${second}+"\r\n`); // as other programs write it
    write(TABLES[2], "seed,code\n100,0000000\n");
    await use({ folder, first, second, git, root: pathToFileURL(`${folder}/`) });
    rmSync(folder, { recursive: true });
  },
});

test("a build has the settings of the commits and nothing that is not committed", ({ repository: { git, root, first, second } }) => {
  const built = read(root, true);
  const ids = { [first]: git("rev-parse", first), [`${second}+`]: git("rev-parse", second) };
  expect(built).toEqual({ texts: ["a = 1\n", "a = 2\n"], at: { [first]: 0, [`${second}+`]: 1 }, ids, now: "a = 2\n", history: "whole clone" });
  expect(read(root, false)).toEqual({ ...built, now: "a = 3  # my note\n" }); // while developing
});

test("a clone with only the newest commit says that it is not whole", ({ repository: { folder, git, root, second } }) => {
  const clone = join(folder, "clone");
  execFileSync("git", ["clone", "-q", "--depth", "1", root.href, clone]);
  cpSync(join(folder, "docs"), join(clone, "docs"), { recursive: true }); // the tables name the commits
  expect(read(pathToFileURL(`${clone}/`), true)).toEqual({ texts: ["a = 2\n"], at: { [`${second}+`]: 0 }, ids: { [`${second}+`]: git("rev-parse", second) }, now: "a = 2\n", history: "shallow clone" });
});

test("a tag that is called like a commit is no commit", ({ repository: { git, root, first, second } }) => {
  const id = git("rev-parse", first);
  git("tag", first, second); // Git would take the tag
  const { at, ids, texts } = read(root, true);
  expect([ids[first], texts[at[first]]]).toEqual([id, "a = 1\n"]);
});

test("only another commit that begins like a commit stops the build", ({ repository: { folder, git, root } }) => {
  const put = (type, text) => execFileSync("git", ["hash-object", "-w", "-t", type, "--stdin"], { cwd: folder, input: text, encoding: "utf8" }).trim();
  const who = "test <test@example.invalid> 0 +0000";
  const commit = (title) => put("commit", `tree ${git("rev-parse", "HEAD~:")}\nauthor ${who}\ncommitter ${who}\n\n${title}\n`);
  const id = commit("7845"), code = id.slice(0, 7);
  expect(put("blob", "3274\n").slice(0, 7)).toBe(code);
  writeFileSync(join(folder, "twin.csv"), `seed,code\n100,${code}\n`);
  const { at, ids, texts } = read(root, true, ["twin.csv"]);
  expect([ids[code], texts[at[code]]]).toEqual([id, "a = 1\n"]);

  const twins = ["5140", "13135"].map(commit).sort(), both = twins[0].slice(0, 7);
  writeFileSync(join(folder, "twin.csv"), `seed,code\n100,${both}+\n`);
  expect(() => read(root, true, ["twin.csv"])).toThrow(`${both}+ may be ${twins.join(" or ")}`);
});

test("every reason of the runbook leads to the code that gives it", () => {
  const { found } = readReasons(root);
  for (const [words, places] of Object.entries(found)) {
    for (const [file, line] of places.map(({ name }) => name.split(":"))) expect(readFileSync(new URL(file, root), "utf8").split("\n")[line - 1]).toContain(`"${words}"`);
  }
  // The rows of the tables that begin with the reason. The other words in it name a stage.
  const tables = readFileSync(new URL("docs/runbook.md", root), "utf8").match(/^\| `reason` .*\n(?:\|.*\n)+/gm);
  const reasons = tables.flatMap((table) => table.split("\n").slice(2, -1)).flatMap((row) => row.split("|")[1].split(" · ")[0].match(/(?<=`)[^`,]+(?=`)/g));
  expect(reasons.length).toBeGreaterThan(12);
  for (const reason of reasons) {
    const start = reason.split(/ \[| …| \d/)[0];
    expect(Object.keys(found).some((words) => words.startsWith(start)), reason).toBe(true);
  }
  // The log has more: what the recorder gives, and the judge beside its outcome.
  expect(Object.keys(found)).toEqual(expect.arrayContaining(["request_refused", "missing_samples", "judge_unavailable"]));
  for (const outcome of ["failure", "indeterminate"]) expect(Object.keys(found)).not.toContain(outcome);
  // They take one function from the stacking experiment. Its other reasons would lead to code that never ran.
  const filesOf = (words) => found[words]?.map(({ name }) => name.split(":")[0]);
  expect([filesOf("{name} is still moving"), filesOf("Invalid support or gripper contact on {name}"), filesOf("Invalid capture data")]).toEqual([["scripts/stack_boxes.py"], ["scripts/stack_boxes.py"], ["scripts/bin_capture.py"]]);
  expect(filesOf("Box fell off the desk")).not.toContain("scripts/stack_boxes.py");
  expect(readFileSync(new URL("scripts/stack_boxes.py", root), "utf8")).toContain('"Box fell off the desk"'); // it is there
});

test("a link to the code is there only when others have the same lines", ({ repository: { folder, git, root: own } }) => {
  // The files whose lines others have, and those whose lines they do not have.
  const filesOf = (found, wanted) => [...new Set(Object.values(found).flat().filter(({ shared }) => shared === wanted).map(({ name }) => name.split(":")[0]))].sort();
  const reasons = () => { const { commit, found } = readReasons(own); return [commit, filesOf(found, true), filesOf(found, false)]; };
  const files = Object.values(readReasons(root).found).flat().map(({ name }) => name.split(":")[0]).sort().filter((file, i, all) => file !== all[i - 1]);
  for (const file of files) cpSync(new URL(file, root), join(folder, file));
  git("add", "-A");
  git("commit", "-q", "-m", "code");
  const head = git("rev-parse", "HEAD");
  expect(reasons()).toEqual([head, [], files]); // only this computer has the commit
  // The links lead to one repository. That a fork or a branch of another name has the commit does not help them.
  git("remote", "add", "fork", "https://github.com/somebody/robo-cleaner.git");
  git("remote", "add", "origin", "https://example.invalid/Kwangseok-Won/robo-cleaner");
  for (const ref of ["remotes/fork/main", "remotes/pull/97/merge", "remotes/original/main", "tags/v1"]) git("update-ref", `refs/${ref}`, "HEAD");
  expect(reasons()).toEqual([head, [], files]);
  git("update-ref", "refs/remotes/origin/main", "HEAD"); // as after a push
  expect(reasons()).toEqual([head, [], files]); // to a place of the same name
  // A fork that was copied to a folder, and other hosts
  const ours = "Kwangseok-Won/robo-cleaner", others = [`${folder}/github.com`, "../github.com", "github.com", "C:/work/github.com", "file:///work/github.com", "https://example.invalid/github.com", "https://example.invalid/@github.com", "https://github.com.example.invalid", "https://github.com:443@example.invalid", "https://notgithub.com"];
  for (const url of [...others.map((place) => `${place}/${ours}`), `git@example.invalid:github.com/${ours}`, `/work/git@github.com:${ours}`, `https://github.com/somebody/${ours}`, `https://github.com/${ours}-2`]) {
    git("remote", "set-url", "origin", url);
    expect(reasons(), url).toEqual([head, [], files]);
  }
  for (const url of [`git@github.com:${ours}.git`, `github.com:/${ours}`, `ssh://git@ssh.github.com:443/${ours.toLowerCase()}`, `https://somebody:token@github.com/${ours}.git`, `https://www.github.com/${ours}`, `https://github.com/${ours}/`]) {
    git("remote", "set-url", "origin", url);
    expect(reasons(), url).toEqual([head, files, []]);
  }
  // The name of a fork may begin like that of the repository.
  git("config", "remote.origin/fork.url", "https://github.com/somebody/robo-cleaner.git");
  git("update-ref", "-d", "refs/remotes/origin/main");
  git("update-ref", "refs/remotes/origin/fork/main", "HEAD");
  expect(reasons()).toEqual([head, [], files]);
  git("update-ref", "refs/remotes/origin/main", "HEAD");
  expect(reasons()).toEqual([head, files, []]);
  const [{ name }] = readReasons(own).found["No empty bin"], [file, line] = name.split(":");
  writeFileSync(join(folder, file), `# a new line\n${readFileSync(join(folder, file), "utf8")}`);
  expect(reasons()).toEqual([head, files.filter((one) => one !== file), [file]]);
  expect(readReasons(own).found["No empty bin"]).toEqual([{ name: `${file}:${Number(line) + 1}`, shared: false }]); // the code that is there now
  // Pages for others are made from the commit. What is not in it stays here, whatever word it is.
  appendFileSync(join(folder, file), 'raise ValueError("constructor")\nraise ValueError("a secret")\n');
  expect(readReasons(own).found).toMatchObject({ constructor: [{ shared: false }], "a secret": [{ shared: false }] });
  const built = readReasons(own, true).found;
  expect(built["No empty bin"]).toEqual([{ name, shared: true }]);
  for (const reason of ["constructor", "a secret"]) expect(built[reason]).toBeUndefined();
  git("commit", "-q", "-a", "-m", "more");
  expect(reasons()).toEqual([git("rev-parse", "HEAD"), [], files]); // the numbers fit, but nobody else has them
  expect(readReasons(own, true).found["a secret"]).toEqual([{ name: expect.stringContaining(file), shared: false }]);
  // Somebody has taken one of the programs away. The page still knows the reasons of the others.
  rmSync(join(folder, "scripts/multi_bin.py"));
  expect(reasons()).toEqual([git("rev-parse", "HEAD"), [], files.filter((one) => one !== "scripts/multi_bin.py")]);
  git("checkout", "-q", "--", ".");
  rmSync(join(folder, ".git"), { recursive: true });
  expect(reasons()).toEqual([null, [], files]); // a copy without a history
  expect(readReasons(own, true)).toEqual({ commit: null, found: {} }); // nobody knows what is committed
});

test("the server for development watches the settings file", () => {
  const watched = [];
  const code = settings.load.call({ addWatchFile: (path) => watched.push(path) }, "\0virtual:settings");
  expect(watched).toEqual([fileURLToPath(new URL("../../../config/robo_cleaner.toml", import.meta.url))]);
  expect(code).toContain(JSON.stringify(readFileSync(watched[0], "utf8")));
});

test("a build without Git has no settings, because nobody knows what is committed", ({ repository: { folder, root } }) => {
  rmSync(join(folder, ".git"), { recursive: true });
  expect(read(root, true)).toEqual({ texts: [], at: {}, ids: {}, now: null, history: "no repository" });
  expect(read(root, false)).toEqual({ texts: [], at: {}, ids: {}, now: "a = 3  # my note\n", history: "no repository" });
});

test("a copy without a history says so, also in the repository of something else", ({ repository: { folder } }) => {
  const copy = join(folder, "copy"); // the repository around it has other files with the same names
  for (const name of ["config", "docs"]) cpSync(join(folder, name), join(copy, name), { recursive: true });
  expect(read(pathToFileURL(`${copy}/`), true)).toEqual({ texts: [], at: {}, ids: {}, now: null, history: "no repository" });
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
  await page.goto("http://pages.test/log.html#bin8/120e231c"); // nobody knows which commit has the code
  await expect(page.locator(".trouble p").last()).toHaveText("Lost grip at carry 그 줄 보기 할 일");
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
    expect(() => read(root, true), what).toThrow("HEAD has no file config/robo_cleaner.toml");
    git("reset", "-q", "HEAD~");
    writeFileSync(join(folder, TABLES[2]), `seed,code\n100,${id.slice(0, 7)}\n`);
    expect(() => read(root, true), what).toThrow(`${id} has no file config/robo_cleaner.toml`);
    writeFileSync(join(folder, TABLES[2]), "seed,code\n100,0000000\n");
  }
});

test("a table that names no commit stops the build, because fetching would not help", ({ repository: { folder, root, first } }) => {
  for (const code of ["unknown", "abcXYZ9", "HEAD", first.slice(1), `${first}++`, ` ${first}`, `${first} `, ""]) { // Git knows some of them
    writeFileSync(join(folder, TABLES[2]), `seed,code\n100,${code}\n`);
    expect(() => read(root, true), code).toThrow(`${TABLES[2]}: the code "${code}" is no commit`);
  }
});

test("a table with two versions of the code stops the build", ({ repository: { folder, root, first, second } }) => {
  appendFileSync(join(folder, TABLES[0]), `102,${second}\n`);
  expect(() => read(root, true)).toThrow(`${TABLES[0]}: seed 102 ran ${second}, and seed 100 ran ${first}`);
});

test("a table without an episode or without its commits stops the build, because the pages could not start", ({ repository: { folder, root } }) => {
  for (const text of ["", "seed,code\n", "seed\n100\n", "name,size\nbox,40\n"]) {
    writeFileSync(join(folder, TABLES[2]), text);
    expect(() => read(root, true), text).toThrow(`${TABLES[2]} has no episode with a code`);
  }
  rmSync(join(folder, TABLES[2]));
  expect(() => read(root, true)).toThrow(/ENOENT.*old\.csv/);
});

test("the build looks at the tables that the pages show, whatever lies beside them", ({ repository: { folder, root: small, first } }) => {
  expect(tablesOf(root).sort()).toEqual(files.map((file) => `docs/demo/${file}.csv`).sort());
  for (const [i, file] of tablesOf(root).entries()) {
    mkdirSync(join(folder, file, ".."), { recursive: true });
    writeFileSync(join(folder, file), `seed,code\n100,${i ? first : "0000000"}\n`);
  }
  cpSync(fileURLToPath(new URL("docs/demo/day14/figure.json", root)), join(folder, "docs/demo/day14/figure.json"));
  writeFileSync(join(folder, "docs/demo/day14/sizes.csv"), "name,size\nbox,40\n");
  writeFileSync(join(folder, "docs/demo/day14/started.csv"), "seed,code\n");
  expect(Object.keys(readSettings(small, true).at)).toEqual([first]);
});
