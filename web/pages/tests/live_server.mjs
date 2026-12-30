// The server for development, following another log than logs/events.jsonl, for the tests of a run.
//   node tests/live_server.mjs <log>
// prints its address. It stops when its input ends, so it never outlives the test that started it.
import { dirname, join } from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";
import react from "@vitejs/plugin-react";
import { createServer } from "vite";
import { follow, header, reasons, settings } from "../plugins.js";

const file = fileURLToPath(import.meta.url);

export async function start(log, port = 0) {
  const server = await createServer({
    configFile: false, root: join(dirname(file), ".."), base: "./", logLevel: "error", cacheDir: join(dirname(log), "vite"),
    plugins: [react(), header, settings, reasons, follow(pathToFileURL(log))],
    server: { host: "127.0.0.1", port, strictPort: Boolean(port), fs: { allow: ["../.."] } },
  });
  await server.listen();
  return server;
}

if (process.argv[1] === file) {
  const server = await start(process.argv[2]);
  console.log(`http://127.0.0.1:${server.httpServer.address().port}/`);
  process.stdin.resume().once("end", async () => {
    await server.close();
    process.exit();
  });
}
