// Parts of the pages that are put together while they are built.
import { execFileSync } from "node:child_process";
import { createReadStream, fstatSync, openSync, readdirSync, readFileSync, realpathSync, statSync } from "node:fs";
import { request as ask } from "node:http";
import { dirname, join } from "node:path";
import { pipeline } from "node:stream";
import { json } from "node:stream/consumers";
import { fileURLToPath } from "node:url";
import { csvParse } from "d3";
import { groupsOf } from "./src/eval/tables.js";

const ROOT = new URL("../../", import.meta.url);
export const PAGES = { "index.html": "소개", "eval.html": "평가", "settings.html": "설정 비교", "log.html": "실행 로그" };
// Only the server for development has this one. It moves a robot that listens to this computer alone.
const HERE = { "control.html": "웹 제어" };

// The same icon, name and links above every page. A page says <!-- header --> where they go.
export const header = {
  name: "header",
  transformIndexHtml: {
    order: "pre",
    handler(html, { path, server }) {
      const links = Object.entries({ ...PAGES, ...(server && HERE) }).map(([file, name]) => {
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

// A page of another site cannot read what is here, but it could hold a connection or show a page in a frame that nobody
// sees. The browser says where a request comes from. From elsewhere only a link leads here, to a window of its own.
export const guard = {
  name: "guard",
  configureServer({ middlewares }) {
    middlewares.use(({ headers }, response, next) => {
      const foreign = ["cross-site", "same-site"].includes(headers["sec-fetch-site"]);
      if (foreign && headers["sec-fetch-dest"] !== "document") response.writeHead(403).end(); else next();
    });
  },
};

// Whoever uses these pages over a network may have their source (section 13 of LICENSE). A changed version that others
// can open has to lead to its own.
const SOURCE = "https://github.com/Kwangseok-Won/robo-cleaner";
const terms = `<a href="${SOURCE}">소스 코드</a> · <a href="${SOURCE}/blob/main/LICENSE">AGPL-3.0-or-later</a>`;
export const source = {
  name: "source",
  transformIndexHtml: () => [{ tag: "footer", attrs: { class: "wrap" }, children: terms, injectTo: "body" }],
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
const WRITERS = {
  ...Object.fromEntries(["bin_motion", "multi_bin", "bin_guard", "bin_record", "bin_capture", "pick_place", "pick_poc", "web_control"].map((name) => [`scripts/${name}.py`, ""])),
  "scripts/stack_boxes.py": "check_rest", // the only function that they take from it
  "docker/judge_episode.py": "",
};
const GIVEN = /(?:raise \w+\(|\breason =(?!.*",)|"(?:indeterminate|error|failure)",)\s*f?"([^"]+)"/dg;
// Others have a line as well when its file is unchanged since the commit, and the repository to which the links
// lead has the commit. A fork may have others.
// Pages for others must not have what is not committed, so they are made from the commit.
export function readReasons(root, building) {
  const git = gitOf(root), commit = git("rev-parse", "HEAD")?.trim() ?? null, found = { __proto__: null }; // a reason may be any word
  const linesOf = (text) => (text ?? "").split("\n").filter(Boolean), names = linesOf(git("remote")).sort((a, b) => b.length - a.length);
  const ours = names.filter((name) => OURS.test(git("remote", "get-url", name)?.trim()));
  // A fork may be called origin/fork, and then its branches look like some of origin.
  const pushed = linesOf(commit && git("for-each-ref", "--contains", commit, "--format=%(refname)", "refs/remotes/"))
    .some((ref) => ours.includes(names.find((name) => ref.startsWith(`refs/remotes/${name}/`))));
  for (const [file, only] of Object.entries(WRITERS)) {
    const shared = pushed && (building || git("diff", "--quiet", "HEAD", "--", file) !== undefined);
    let text = "";
    try { text = building ? git("show", `HEAD:${file}`) ?? "" : readFileSync(new URL(file, root), "utf8"); } catch { /* the log is there without it */ }
    const from = only && text.indexOf(`\ndef ${only}(`), end = only && text.indexOf("\ndef ", from + 1);
    for (const { 1: words, index, indices } of text.matchAll(GIVEN)) {
      if (only && (from < 0 || index < from || (end > 0 && index > end))) continue;
      (found[words] ??= []).push({ name: `${file}:${text.slice(0, indices[1][0]).split("\n").length}`, shared });
    }
  }
  return { commit, found };
}
export const reasons = {
  name: "reasons",
  resolveId: (id) => (id === REASONS ? `\0${REASONS}` : undefined),
  load(id) {
    if (id !== `\0${REASONS}`) return;
    for (const file of Object.keys(WRITERS)) this.addWatchFile(fileURLToPath(new URL(file, ROOT))); // the numbers of the lines change
    return `export default ${JSON.stringify(readReasons(ROOT, building))};`;
  },
};

// What came to a file since the last call: its new lines, whether it is another log than before, and whether that is all.
// All that it has read stays here, because another log may begin or end with the same words.
const markOf = ({ ino, size, mtimeMs, ctimeMs } = {}) => [ino, size, mtimeMs, ctimeMs].join(); // another one when a file has changed
const PART = 2 ** 22; // bytes. A long log goes to the page in parts, because no text can be longer than half a gigabyte
const LATER = 2000; // ms. Some file systems tell the time in steps of two seconds, so a later change may have the same
function tail(address) {
  const file = fileURLToPath(address);
  let key, old = Buffer.alloc(0), told = 0, another = true;
  return () => {
    const what = statSync(file, { throwIfNoEntry: false }), now = markOf(what);
    if (what && !what.isFile()) throw new Error("Not a file"); // to read a pipe could stop the server
    // A link could lead to any file of this computer.
    if (what && dirname(realpathSync(file)) !== realpathSync(dirname(file))) throw new Error("A link to another folder");
    if (now !== key) {
      const bytes = what ? readFileSync(file) : Buffer.alloc(0), half = told > 0 && old[told - 1] !== 10; // it was told without its end
      if (half || !bytes.subarray(0, old.length).equals(old)) [another, told] = [true, 0];
      [key, old] = [Date.now() - Math.max(what?.mtimeMs, what?.ctimeMs) > LATER ? now : undefined, bytes]; // not before it could be read
    }
    // A line that is still being written waits for its end. When nobody has written for a while, it has none.
    const end = old.lastIndexOf("\n", told + PART) + 1, next = (end > told ? end : old.indexOf("\n", told + PART) + 1) || (now === key ? old.length : told);
    const news = { start: another, lines: next > told ? old.toString("utf8", told, next).replace(/\n$/, "").split("\n") : [] };
    [told, another] = [next, false];
    return { ...news, whole: told === old.length };
  };
}

// Every run has a folder of its own, with this name.
const ID = "[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}", RUN = RegExp(`^${ID}$`);
// What it leaves there for a page: its photographs, and the parts of a recording when it made one.
const RECORDING = ["frames.jsonl", "model.mjb", "summary.json", "recording.json"];
const LEFT = RegExp(`^/(${ID})(?:/(${RECORDING.join("|").replaceAll(".", "\\.")}|(?:top|settled|rescan_\\d)\\.png))?$`);
const TYPES = { __proto__: null, json: "application/json", jsonl: "text/plain; charset=utf-8", mjb: "application/octet-stream", png: "image/png" };
// The path of a run, or of a file that it left in its folder. A link could lead to any file of this computer.
function leftBy(folder, id, name = "") {
  const path = join(folder, id, name);
  try { return statSync(path).isFile() === Boolean(name) && realpathSync(path) === join(realpathSync(folder), id, name) ? path : undefined; } catch { /* it is not there */ }
}

const TRIES = 5; // another program may hold a file for a moment, but not for a second
const stampOf = (path) => { try { return markOf(statSync(path)); } catch { return ""; } };
const timeOf = (path) => { try { return statSync(path).mtimeMs; } catch { /* it is not there, or nobody may ask */ } };
// What has changed among the runs since the last call, by their names: how a run ended as its record says, that there
// is no record or none that anybody can read, or null when its folder is gone. A run without a record may still go
// on. That follows from the log, and the page knows the log. See episodesOf() in events.js.
const NONE = "No episode.json";
const STATUS = ["PASS", "STOP", "ERROR"]; // as run() in scripts/multi_bin.py writes it
function endings(folder) {
  // What the page knows, and how often a record could not be read, by its stamp. A record that somebody changes has
  // another one.
  const told = new Map(), failed = new Map();
  return () => {
    const ended = {};
    let names = [];
    try { names = readdirSync(folder).filter((name) => RUN.test(name)); } catch ({ code }) { if (code !== "ENOENT") return ended; } // there was no run yet
    const there = new Set(names);
    for (const name of told.keys()) {
      if (there.has(name)) continue;
      told.delete(name);
      ended[name] = null;
    }
    for (const name of names) {
      const stamp = stampOf(join(folder, name, "episode.json")), known = told.get(name);
      if ((known?.stamp === stamp && known.status !== "BROKEN") || !leftBy(folder, name)) continue;
      let what = { status: "NONE", reason: NONE, stamp: "" };
      try {
        const path = leftBy(folder, name, "episode.json");
        if (path) {
          const { episode_id, status, stop_reason } = JSON.parse(readFileSync(path, "utf8")) ?? {}, reason = stop_reason ?? "";
          if (episode_id !== name) throw new Error("Record of another episode");
          if (!STATUS.includes(status)) throw new Error("Record without a result");
          if (typeof reason !== "string") throw new Error("Record with a reason that is no text");
          what = { status, reason, stamp };
        }
      } catch ({ code, message }) {
        failed.set(stamp, (failed.get(stamp) ?? 0) + 1);
        if (failed.get(stamp) < TRIES) continue;
        what = { status: "BROKEN", reason: code ?? message, stamp };
      }
      if (JSON.stringify(what) === JSON.stringify(known)) continue; // it is a link, or still broken
      told.set(name, what);
      ended[name] = what;
    }
    return ended;
  };
}

const WHILE = 10_000; // ms. A run stores its record a second or two behind the end of its log
// While developing, the log page follows the log of a run and shows what the run left behind. It goes one way:
// nothing that a page sends is read, except the name of a file. The built pages have no such address, so a run
// never leaves this computer.
export const follow = (file = new URL("logs/events.jsonl", ROOT), runs = new URL("results/runs/", ROOT)) => ({
  name: "follow",
  // For the 3D view of a run. shapes.js lies beside another page, and MuJoCo has a file of its own beside its script.
  config: () => ({ resolve: { dedupe: ["three"] }, optimizeDeps: { exclude: ["@mujoco/mujoco"] } }),
  configureServer({ middlewares }) {
    const folder = fileURLToPath(runs);
    middlewares.use("/runs", ({ method, url }, response) => {
      const [, id, name] = LEFT.exec(url.split("?", 1)[0]) ?? [], here = (name) => leftBy(folder, id, name), path = name && here(name);
      const begin = (code, type, size) => response.writeHead(code, {
        "content-type": type, "content-length": size, "cache-control": "no-store",
        "x-content-type-options": "nosniff", "cross-origin-resource-policy": "same-origin",
      });
      const answer = (code, type, text) => begin(code, type, Buffer.byteLength(text)).end(text);
      if (method !== "GET" || !id || (name && !path)) return answer(404, "text/plain", "");
      if (!leftBy(folder, id)) return answer(404, "text/plain; charset=utf-8", NONE);
      try {
        if (path) {
          const fd = openSync(path); // its size and what is in it from one file, even if another one takes its place
          begin(200, TYPES[name.split(".")[1]], fstatSync(fd).size);
          return pipeline(createReadStream("", { fd }), response, () => {}); // a page that goes away ends it
        }
        // A run that broke off has no record, but its photographs may lie there. One without a time is gone by now.
        const record = here("episode.json"), files = record ? undefined : readdirSync(join(folder, id))
          .filter((name) => name.endsWith(".png") && LEFT.test(`/${id}/${name}`) && here(name))
          .map((name) => [name.slice(0, -4), timeOf(join(folder, id, name))]).filter(([, saved]) => saved !== undefined);
        // Whether it made a recording, and the first part of that which is not there. Every run has a summary.
        const recorded = RECORDING.some((name) => name !== "summary.json" && here(name));
        answer(200, "application/json", JSON.stringify({
          record: record && readFileSync(record, "utf8"), files, recorded, lost: recorded ? RECORDING.find((name) => !here(name)) : undefined,
        }));
      } catch ({ code, message }) { answer(500, "text/plain; charset=utf-8", code ?? message); }
    });
    middlewares.use("/events", (request, response) => {
      response.writeHead(200, { "content-type": "text/event-stream", "cache-control": "no-store" });
      const news = tail(file), over = endings(folder);
      let failed = 0, cause, ended = {}, still;
      const send = () => {
        let what;
        try {
          Object.assign(ended, over()); // before the log, or the last lines of a run could come behind its end
          const { whole, ...own } = news(), quiet = (whole && Date.now() - timeOf(file) > WHILE) || undefined;
          const again = failed >= TRIES, told = Object.keys(ended).length > 0; // the page still says that the file cannot be read
          [failed, cause] = [0];
          if (!again && !own.start && !own.lines.length && !told && quiet === still) return;
          what = { ...own, quiet: still = quiet };
          if (told) [what.ended, ended] = [ended, {}];
        } catch ({ code, message }) {
          if (++failed < TRIES || cause === (code ?? message)) return;
          what = { error: cause = code ?? message };
        }
        response.write(`data: ${JSON.stringify(what)}\n\n`);
      };
      send();
      const timer = setInterval(send, 200);
      request.on("close", () => clearInterval(timer));
    });
  },
});

// While developing, the control page asks scripts/web_control.py through this server. Nothing is decided here: that
// program looks at the page from which every command comes, and at what it asks for.
// A browser opens six connections to a server at most, and the news of the robot would keep one for every page. So a
// stop could wait for ever. All that a page says and hears goes through the socket that Vite keeps open to it anyway,
// which does not count. Only the scenes come as files.
const PATIENCE = 5000; // ms. The page has given up by then, see ANSWER in robot.js
export const robot = (port = 8768) => ({
  name: "robot",
  configureServer({ middlewares, ws }) {
    const program = { host: "127.0.0.1", port };
    middlewares.use("/robot/model", ({ url, headers }, response) => {
      const asked = ask({ ...program, path: `/model${url}`, headers }, (answer) => {
        response.writeHead(answer.statusCode, answer.headers);
        pipeline(answer, response, () => {}); // a program that breaks off ends the answer for the page as well
      });
      asked.on("error", () => { if (response.headersSent) response.destroy(); else response.writeHead(502).end(); }).end();
      response.on("close", () => asked.destroy());
    });
    // What the browser says of the page that opens a socket. No page can change that.
    const from = new WeakMap(), news = new WeakMap();
    ws.on("connection", (socket, { headers }) => {
      const own = ["host", "origin", "sec-fetch-site"].filter((name) => headers[name]).map((name) => [name, headers[name]]);
      from.set(socket, Object.fromEntries(own));
      socket.on("close", () => leave(socket)); // so the program notices at once when a page has gone
    });
    const leave = (socket) => { const last = news.get(socket); news.delete(socket); last?.destroy(); };
    ws.on("robot:leave", (_, { socket }) => leave(socket));
    ws.on("robot:join", (_, client) => {
      const { socket } = client;
      leave(socket);
      const asked = ask({ ...program, path: "/state", headers: from.get(socket) }, (answer) => {
        let rest = ""; // an empty line ends every view. A program that breaks off may leave half of one
        answer.setEncoding("utf8").on("data", (part) => {
          const all = (rest + part).split("\n\n");
          rest = all.pop();
          for (const one of all) client.send("robot:view", one.slice("data: ".length));
        }).on("error", () => {}).on("close", end);
      });
      const end = () => { if (news.get(socket) === asked) { news.delete(socket); client.send("robot:gone"); } }; // it does not run, or it has just ended
      news.set(socket, asked);
      asked.on("error", end).end();
    });
    ws.on("robot:ask", ({ id, command }, client) => {
      const told = (status, what) => client.send("robot:told", { id, status, what }), text = JSON.stringify(command);
      const headers = { ...from.get(client.socket), "content-type": "application/json", "content-length": Buffer.byteLength(text) };
      const asked = ask({ ...program, path: "/command", method: "POST", headers }, (answer) => json(answer).then((what) => told(answer.statusCode, what), () => told()));
      asked.setTimeout(PATIENCE, () => asked.destroy());
      asked.on("error", ({ code }) => told(code === "ECONNREFUSED" ? 502 : undefined)); // otherwise nobody knows whether it was heard
      asked.end(text);
    });
  },
});
