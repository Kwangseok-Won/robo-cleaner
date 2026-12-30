// Parts of the pages that are put together while they are built.
import { execFileSync } from "node:child_process";
import { readFileSync, readdirSync } from "node:fs";

const ROOT = new URL("../../", import.meta.url);
export const PAGES = { "index.html": "소개", "eval.html": "평가" };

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
  </header>`);
    },
  },
};

// config/robo_cleaner.toml as it was at every commit in the column "code" of the evaluations.
// A clone without the old commits only has the present file.
const NAME = "virtual:settings", FILE = "config/robo_cleaner.toml";

export const settings = {
  name: "settings",
  resolveId: (id) => (id === NAME ? `\0${NAME}` : undefined),
  load(id) {
    if (id !== `\0${NAME}`) return;
    const codes = new Set();
    for (const day of ["day12", "day13", "day14"]) {
      const folder = new URL(`docs/demo/${day}/`, ROOT);
      for (const name of readdirSync(folder)) {
        if (!name.endsWith(".csv")) continue;
        const [head, first] = readFileSync(new URL(name, folder), "utf8").split("\n").map((line) => line.split(","));
        codes.add(first[head.indexOf("code")]);
      }
    }
    const texts = [], at = {};
    for (const code of codes) {
      const commit = code.replace("+", ""); // the sign tells that something was not committed
      if (!/^[0-9a-f]{7,40}$/.test(commit)) continue;
      try {
        const text = execFileSync("git", ["show", `${commit}:${FILE}`], { cwd: ROOT, encoding: "utf8", stdio: ["ignore", "pipe", "ignore"] });
        if (!texts.includes(text)) texts.push(text);
        at[code] = texts.indexOf(text);
      } catch { /* not in this clone */ }
    }
    const now = readFileSync(new URL(FILE, ROOT), "utf8");
    return `export const texts = ${JSON.stringify(texts)}, at = ${JSON.stringify(at)}, now = ${JSON.stringify(now)};`;
  },
};
