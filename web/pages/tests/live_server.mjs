// The server for development, following another log than logs/events.jsonl, for the tests of a run. What the run
// leaves behind is in results/runs beside the folder of that log, as here.
//   node tests/live_server.mjs <log>
// prints its address. It stops when its input ends, so it never outlives the test that started it.
import { dirname, join } from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";
import react from "@vitejs/plugin-react";
import { createServer } from "vite";
import { follow, guard, header, reasons, robot, settings, source } from "../plugins.js";
import config from "../vite.config.js";

const file = fileURLToPath(import.meta.url);

// arm: the port of the program that moves the robot, for the page that controls it.
export async function start(log, port = 0, cacheDir = join(dirname(log), "vite"), arm = undefined) {
  const server = await createServer({
    configFile: false, root: join(dirname(file), ".."), base: "./", logLevel: "error", cacheDir,
    plugins: [guard, react(), header, source, settings, reasons, follow(pathToFileURL(log), pathToFileURL(join(dirname(log), "../results/runs/"))), ...(arm ? [robot(arm)] : [])],
    server: { ...config.server, port, strictPort: Boolean(port) },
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
