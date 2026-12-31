// A folder with the log of a run, and the server for development that follows it.
import { mkdirSync, mkdtempSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join } from "node:path";
import { test as base } from "@playwright/test";
import { start } from "./live_server.mjs";

export const test = base.extend({
  folder: async ({}, use) => { // logs, with results beside it
    const folder = join(mkdtempSync(join(tmpdir(), "run-")), "logs");
    mkdirSync(folder);
    await use(folder);
    rmSync(dirname(folder), { recursive: true, maxRetries: 10 }); // Vite may still write there for a moment
  },
  serve: async ({ folder }, use) => {
    let server;
    const serve = async (port, file = join(folder, "events.jsonl")) => {
      await server?.close();
      server = await start(file, port, join(folder, "vite"));
      return server.httpServer.address().port;
    };
    serve.stop = () => server.close(); // and when it is there again, Vite loads the page anew
    serve.cut = () => server.httpServer.closeAllConnections(); // the page stays, and connects again
    await use(serve);
    await server?.close();
  },
});

// What the server sends to a page, until that is enough, or all of it in some milliseconds.
export async function heard(port, enough) {
  const quit = new AbortController(), told = [], { body } = await fetch(`http://127.0.0.1:${port}/events`, { signal: quit.signal });
  let rest = "";
  if (typeof enough === "number") {
    setTimeout(() => quit.abort(), enough);
    try { for await (const part of body.pipeThrough(new TextDecoderStream())) rest += part; } catch { /* the time is over */ }
    return rest.split("\n\n").filter(Boolean).map((text) => JSON.parse(text.slice("data: ".length)));
  }
  for await (const part of body.pipeThrough(new TextDecoderStream())) {
    const all = (rest + part).split("\n\n");
    rest = all.pop();
    for (const text of all) {
      told.push(JSON.parse(text.slice("data: ".length)));
      if (enough(told)) { quit.abort(); return told; }
    }
  }
}
export const event = (episode, sim_time_s, stage, name = "started", more = {}) => ({ episode_id: episode.repeat(8), seq: 1, sim_time_s, stage, event: name, bin_id: 8, attempt: 1, reason: "", ...more });
export const line = (...all) => `${JSON.stringify(event(...all))}\n`;
export const many = (episode, count) => Array.from({ length: count }, (_, i) => line(episode, i, "carry")).join("");
export const words = (page) => page.locator(".xterm-rows > div").evaluateAll((all) => all.map((one) => one.textContent.replace(/[\s\u00a0]+/g, " ").trim()).filter(Boolean));
