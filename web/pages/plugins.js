// Parts of the pages that are put together while they are built.
import { execFileSync } from "node:child_process";
import { readFileSync, statSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { csvParse } from "d3";
import { groupsOf } from "./src/eval/tables.js";

const ROOT = new URL("../../", import.meta.url);
export const PAGES = { "index.html": "소개", "eval.html": "평가", "settings.html": "설정 비교", "log.html": "실행 로그" };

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

// Git for the repository of this folder. What it cannot answer is undefined.
function gitOf(root) {
  const ask = (...words) => {
    try {
      return execFileSync("git", words, { cwd: root, encoding: "utf8", stdio: ["ignore", "pipe", "ignore"] });
    } catch { /* no Git, no repository or no such commit */ }
  };
  // A copy without a history may lie in the repository of something else.
  return ask("rev-parse", "--show-prefix")?.trim() === "" ? ask : () => undefined;
}

// config/robo_cleaner.toml as it was at every commit of the evaluations, and as it is now.
// A clone without the old commits only has the present one. What helps then depends on the history.
export function readSettings(root, building, tables = tablesOf(root)) {
  const git = gitOf(root);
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

// The address of the repository to which the links lead, as Git may write it. A folder of that name is another one.
const OURS = /^(?:(?:https?|ssh|git):\/\/(?:[^/@]*@)?(?:www\.|ssh\.)?github\.com(?::\d+)?\/|(?:[^/@:]*@)?(?:ssh\.)?github\.com:\/?)kwangseok-won\/robo-cleaner(?:\.git)?\/?$/i;
// Where the code writes a reason, so that a line of the log leads to a line of code. The programs that
// write logs/events.jsonl, and the ways in which they give a reason.
const REASONS = "virtual:reasons";
const WRITERS = [...["bin_motion", "multi_bin", "bin_guard", "bin_record", "pick_place", "pick_poc"].map((name) => `scripts/${name}.py`), "docker/judge_episode.py"];
const GIVEN = /(?:raise \w+\(|\breason =(?!.*",)|"(?:indeterminate|error|failure)",)\s*f?"([^"]+)"/dg;
// Others have a line as well when its file is unchanged since the commit, and the repository to which the links
// lead has the commit. A fork may have others.
// Pages for others must not have what is not committed, so they are made from the commit.
export function readReasons(root, building) {
  const git = gitOf(root), commit = git("rev-parse", "HEAD")?.trim() ?? null, found = { __proto__: null }; // a reason may be any word
  const names = (git("remote") ?? "").split("\n").filter((name) => name && OURS.test(git("remote", "get-url", name)?.trim()));
  const pushed = names.some((name) => commit && git("for-each-ref", "--count=1", "--contains", commit, `refs/remotes/${name}/`)?.trim());
  for (const file of WRITERS) {
    const shared = pushed && (building || git("diff", "--quiet", "HEAD", "--", file) !== undefined);
    let text = "";
    try { text = building ? git("show", `HEAD:${file}`) ?? "" : readFileSync(new URL(file, root), "utf8"); } catch { /* the log is there without it */ }
    for (const { 1: words, indices } of text.matchAll(GIVEN)) (found[words] ??= []).push({ name: `${file}:${text.slice(0, indices[1][0]).split("\n").length}`, shared });
  }
  return { commit, found };
}
export const reasons = {
  name: "reasons",
  resolveId: (id) => (id === REASONS ? `\0${REASONS}` : undefined),
  load(id) {
    if (id !== `\0${REASONS}`) return;
    for (const file of WRITERS) this.addWatchFile(fileURLToPath(new URL(file, ROOT))); // the numbers of the lines change
    return `export default ${JSON.stringify(readReasons(ROOT, building))};`;
  },
};

// What came to a file since the last call: its new lines, and whether it is another log than before.
// All that it has read stays here, because another log may begin or end with the same words.
function tail(file) {
  let key, old, told;
  return () => {
    const what = statSync(file, { throwIfNoEntry: false }), { ino, size, mtimeMs, ctimeMs } = what ?? {};
    if (what && !what.isFile()) throw new Error("파일이 아님"); // to read a pipe could stop the server
    const now = [ino, size, mtimeMs, ctimeMs].join();
    if (now === key) return { start: false, lines: [] };
    const bytes = ino === undefined ? Buffer.alloc(0) : readFileSync(file);
    const start = !old || !bytes.subarray(0, old.length).equals(old);
    [key, old] = [now, bytes]; // not before it could be read
    if (start) told = 0;
    // A line that is still being written waits for its end.
    const end = bytes.lastIndexOf("\n") + 1, lines = bytes.toString("utf8", told, end).split("\n").slice(0, -1);
    told = end;
    return { start, lines };
  };
}

// While developing, the log page follows the log of a run. It goes one way: nothing that a page sends
// is read. The built pages have no such address, so a log never leaves this computer.
const TRIES = 5; // another program may hold the file for a moment, but not for a second
export const follow = (file = new URL("logs/events.jsonl", ROOT)) => ({
  name: "follow",
  configureServer({ middlewares }) {
    middlewares.use("/events", (request, response) => {
      response.writeHead(200, { "content-type": "text/event-stream", "cache-control": "no-store" });
      const news = tail(file);
      let failed = 0;
      const send = () => {
        let what;
        try {
          what = news();
          const again = failed >= TRIES; // the page still says that the file cannot be read
          failed = 0;
          if (!again && !what.start && !what.lines.length) return;
        } catch ({ code, message }) {
          if (++failed !== TRIES) return;
          what = { error: code ?? message };
        }
        response.write(`data: ${JSON.stringify(what)}\n\n`);
      };
      send();
      const timer = setInterval(send, 200);
      request.on("close", () => clearInterval(timer));
    });
  },
});
