// Parts of the pages that are put together while they are built.
import { execFileSync } from "node:child_process";
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { csvParse } from "d3";
import { groupsOf } from "./src/eval/tables.js";

const ROOT = new URL("../../", import.meta.url);
export const PAGES = { "index.html": "소개", "eval.html": "평가", "settings.html": "설정 비교" };

// The same icon, name and links above every page. A page says <!-- header --> where they go.
export const header = {
  name: "header",
  transformIndexHtml: {
    order: "pre",
    handler(html, { path }) {
      const links = Object.entries(PAGES).map(([file, name]) => {
        const here = path.endsWith(file) ? ' aria-current="page"' : "";
        return `<a href="./${file}"${here}>${name}</a>`;
      });
      return html.replace("<!-- header -->", `<header>
    <div class="wrap">
      <svg class="logo" viewBox="0 0 36 36" aria-hidden="true">
        <rect width="36" height="36" rx="10" fill="#14324a"/>
        <path d="M8 26h12m-6 0-3-11 11-6 5 9m-4 4 4-4 3 4" stroke="white" stroke-width="2.4"/>
        <circle cx="11" cy="15" r="3.6" fill="#42e0bc"/>
        <circle cx="22" cy="9" r="2.8" fill="#42e0bc"/>
      </svg>
      <strong>Robo Cleaner</strong>
      <nav aria-label="화면">${links.join("")}</nav>
    </div>
  </header>
  <script>
    // A page that misses one of its scripts never starts, so it cannot say so itself.
    addEventListener("error", ({ target }) => {
      const wait = target.localName === "script" && document.querySelector("main .wait");
      if (!wait) return;
      wait.setAttribute("role", "alert");
      wait.textContent = "화면을 불러오지 못했습니다. 새로 고침을 눌러 다시 시도해 주세요.";
    }, true);
  </script>`);
    },
  },
};

const NAME = "virtual:settings", FILE = "config/robo_cleaner.toml";

// The tables of the evaluations that the pages show.
export function tablesOf(root) {
  const errors = JSON.parse(readFileSync(new URL("docs/demo/day14/figure.json", root), "utf8"));
  return Object.values(groupsOf(errors)).flat().map(([file]) => `docs/demo/${file}.csv`);
}

// Their commits. The pages cannot start with a table that has none. All its episodes must have
// run the same code, because the page shows one settings file for all of them.
function commits(root, tables) {
  const codes = new Set();
  for (const table of tables) {
    const rows = csvParse(readFileSync(new URL(table, root), "utf8")), [first] = rows;
    if (first?.code === undefined) throw new Error(`${table} has no episode with a code`);
    const other = rows.find(({ code }) => code !== first.code);
    if (other) throw new Error(`${table}: seed ${other.seed} ran ${other.code}, and seed ${first.seed} ran ${first.code}`);
    // The sign behind it tells that something was not committed.
    if (!/^[0-9a-f]{7,40}\+?$/.test(first.code)) throw new Error(`${table}: the code "${first.code}" is no commit`);
    codes.add(first.code);
  }
  return codes;
}

// config/robo_cleaner.toml as it was at every commit of the evaluations, and as it is now.
// A clone without the old commits only has the present one. What helps then depends on the history.
export function readSettings(root, building, tables = tablesOf(root)) {
  const ask = (...words) => {
    try {
      return execFileSync("git", words, { cwd: root, encoding: "utf8", stdio: ["ignore", "pipe", "ignore"] });
    } catch { /* no Git, no repository or no such commit */ }
  };
  // A copy without a history may lie in the repository of something else.
  const git = ask("rev-parse", "--show-prefix")?.trim() === "" ? ask : () => undefined;
  // The text in a commit. No other clone has it when there is a folder or a link in its place, or nothing.
  const show = (commit) => {
    const entry = git("ls-tree", commit, "--", FILE);
    if (entry !== undefined && !/^100\d+ blob /.test(entry)) throw new Error(`${commit} has no file ${FILE}`);
    return git("show", `${commit}:${FILE}`);
  };
  // The commits that begin with these signs. A tag, a file or a folder in Git may be called the same.
  const find = (start) => (git("rev-parse", `--disambiguate=${start}`) ?? "").split("\n").filter((id) => id && git("cat-file", "-t", id) === "commit\n");
  const history = { true: "shallow clone", false: "whole clone" }[git("rev-parse", "--is-shallow-repository")?.trim()] ?? "no repository";
  const texts = [], at = {}, ids = {};
  for (const code of commits(root, tables)) {
    const [id, twin] = find(code.replace("+", "")); // with all signs, to tell it from others
    if (twin) throw new Error(`${code} may be ${id} or ${twin}`);
    if (!id) continue; // not in this clone
    const text = show(id);
    if (text === undefined) continue; // some clones fetch the files later
    if (!texts.includes(text)) texts.push(text);
    at[code] = texts.indexOf(text);
    ids[code] = id;
  }
  // Pages for others must not have what is not committed, so without Git they have nothing.
  // The server for development shows the file itself.
  return { texts, at, ids, now: building ? show("HEAD") ?? null : readFileSync(new URL(FILE, root), "utf8"), history };
}

let building = false;
export const settings = {
  name: "settings",
  // They stay in a file of their own, so a test can put others in their place.
  config: () => ({ build: { rolldownOptions: { output: { codeSplitting: { groups: [{ name: "settings_data", test: NAME }] } } } } }),
  configResolved({ command }) { building = command === "build"; },
  resolveId: (id) => (id === NAME ? `\0${NAME}` : undefined),
  load(id) {
    if (id !== `\0${NAME}`) return;
    this.addWatchFile(fileURLToPath(new URL(FILE, ROOT))); // a change shows at once while developing
    return `export default ${JSON.stringify(readSettings(ROOT, building))};`;
  },
};
