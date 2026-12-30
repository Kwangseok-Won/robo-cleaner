// Parts of the pages that are put together while they are built.
import { execFileSync } from "node:child_process";
import { closeSync, openSync, readFileSync, readSync, statSync } from "node:fs";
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

// Where the code writes a reason, so that a line of the log leads to a line of code. The programs that
// write logs/events.jsonl, and the ways in which they give a reason.
const REASONS = "virtual:reasons";
const WRITERS = [...["bin_motion", "multi_bin", "bin_guard", "bin_record", "pick_place", "pick_poc"].map((name) => `scripts/${name}.py`), "docker/judge_episode.py"];
const GIVEN = /(?:raise \w+\(|\breason =(?!.*",)|"(?:indeterminate|error|failure)",)\s*f?"([^"]+)"/dg;
export function readReasons(root) {
  const found = {};
  for (const file of WRITERS) {
    const text = readFileSync(new URL(file, root), "utf8");
    for (const { 1: words, indices } of text.matchAll(GIVEN)) (found[words] ??= []).push(`${file}:${text.slice(0, indices[1][0]).split("\n").length}`);
  }
  return found;
}
export const reasons = {
  name: "reasons",
  resolveId: (id) => (id === REASONS ? `\0${REASONS}` : undefined),
  load(id) {
    if (id !== `\0${REASONS}`) return;
    for (const file of WRITERS) this.addWatchFile(fileURLToPath(new URL(file, ROOT))); // the numbers of the lines change
    return `export default ${JSON.stringify(readReasons(ROOT))};`;
  },
};

// What came to a file since the last call: its new lines, and whether it is another file than before.
function tail(file) {
  const nothing = Buffer.alloc(0);
  let time, id, at = 0, last = nothing, rest = nothing;
  return () => {
    const { ino, size, mtimeMs } = statSync(file, { throwIfNoEntry: false }) ?? { ino: 0, size: 0, mtimeMs: 0 };
    if (mtimeMs === time && ino === id && size === at) return { start: false, lines: [] };
    time = mtimeMs;
    // Another file may be in the same place and longer. Then what was read last is not there any more.
    let from = at - last.length, bytes = size > from && ino === id ? read(from, size) : nothing;
    const start = ino !== id || size < at || !bytes.subarray(0, last.length).equals(last);
    if (start) {
      [id, from, last, rest] = [ino, 0, nothing, nothing];
      bytes = size ? read(0, size) : nothing;
    }
    const news = bytes.subarray(last.length);
    at = from + bytes.length;
    last = bytes.subarray(-200);
    // A line that is still being written waits for its end.
    const whole = Buffer.concat([rest, news]), end = whole.lastIndexOf("\n") + 1;
    rest = whole.subarray(end);
    return { start, lines: whole.toString("utf8", 0, end).split("\n").slice(0, -1) };
  };
  function read(from, to) {
    const open = openSync(file), bytes = Buffer.alloc(to - from);
    try { return bytes.subarray(0, readSync(open, bytes, 0, bytes.length, from)); } finally { closeSync(open); }
  }
}

// While developing, the log page follows the log of a run. It goes one way: nothing that a page sends
// is read. The built pages have no such address, so a log never leaves this computer.
export const follow = (file = new URL("logs/events.jsonl", ROOT)) => ({
  name: "follow",
  configureServer({ middlewares }) {
    middlewares.use("/events", (request, response) => {
      response.writeHead(200, { "content-type": "text/event-stream", "cache-control": "no-store" });
      const news = tail(file);
      const send = () => {
        let what;
        try { what = news(); } catch { return; } // the program has just taken the file away
        if (what.start || what.lines.length) response.write(`data: ${JSON.stringify(what)}\n\n`);
      };
      send();
      const timer = setInterval(send, 200);
      request.on("close", () => clearInterval(timer));
    });
  },
});
