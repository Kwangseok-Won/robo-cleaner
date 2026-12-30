// What goes into the built pages. These tests need no browser.
import { execFileSync } from "node:child_process";
import { appendFileSync, mkdirSync, mkdtempSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { pathToFileURL } from "node:url";
import { expect, test as base } from "@playwright/test";
import { readSettings } from "../plugins.js";

// A small repository with three versions of the settings. The last one is not committed.
const test = base.extend({
  repository: async ({}, use) => {
    const folder = mkdtempSync(join(tmpdir(), "settings-"));
    const git = (...words) => execFileSync("git", ["-c", "user.name=test", "-c", "user.email=test@example.invalid", ...words], { cwd: folder, encoding: "utf8" }).trim();
    const write = (name, text) => writeFileSync(join(folder, name), text);
    for (const name of ["config", "docs/demo/day12", "docs/demo/day13", "docs/demo/day14"]) mkdirSync(join(folder, name), { recursive: true });
    git("init", "-q");
    const [first, second] = ["a = 1\n", "a = 2\n"].map((text) => {
      write("config/robo_cleaner.toml", text);
      git("add", "-A");
      git("commit", "-q", "-m", text);
      return git("rev-parse", "--short=7", "HEAD");
    });
    write("config/robo_cleaner.toml", "a = 3  # my note\n");
    write("docs/demo/day12/one.csv", `seed,code\n100,${first}\n101,${first}\n`);
    write("docs/demo/day13/two.csv", `seed,code\n100,${second}+\n`);
    write("docs/demo/day14/old.csv", "seed,code\n100,0000000\n");
    await use({ folder, first, second, root: pathToFileURL(`${folder}/`) });
    rmSync(folder, { recursive: true });
  },
});

test("a build has the settings of the commits and nothing that is not committed", ({ repository: { root, first, second } }) => {
  const built = readSettings(root, true);
  expect(built).toEqual({ texts: ["a = 1\n", "a = 2\n"], at: { [first]: 0, [`${second}+`]: 1 }, now: "a = 2\n" });
  expect(readSettings(root, false)).toEqual({ ...built, now: "a = 3  # my note\n" }); // while developing
});

test("a copy without Git has the present file only", ({ repository: { folder, root } }) => {
  rmSync(join(folder, ".git"), { recursive: true });
  expect(readSettings(root, true)).toEqual({ texts: [], at: {}, now: "a = 3  # my note\n" });
});

test("a table with two versions of the code stops the build", ({ repository: { folder, root, first, second } }) => {
  appendFileSync(join(folder, "docs/demo/day12/one.csv"), `102,${second}\n`);
  expect(() => readSettings(root, true)).toThrow(`docs/demo/day12/one.csv: seed 102 ran ${second}, and seed 100 ran ${first}`);
});
