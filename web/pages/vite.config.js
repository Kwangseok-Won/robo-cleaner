import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";
import { follow, guard, header, PAGES, reasons, robot, settings, source } from "./plugins.js";

const address = { host: "127.0.0.1", strictPort: true };

export default defineConfig({
  base: "./", // the built pages also work from a folder of another site
  plugins: [guard, react(), header, source, settings, reasons, follow(), robot()],
  server: {
    ...address,
    port: 8766,
    cors: false,
    forwardConsole: true, // errors of the page also appear in the terminal
    fs: { allow: ["../.."] }, // models/ and docs/demo/, and for no other page
  },
  preview: { ...address, port: 8767 }, // for the tests, beside a server for development
  build: {
    rolldownOptions: { input: Object.keys(PAGES) },
    license: { fileName: "licenses.md" }, // of the npm packages that are in the scripts
    chunkSizeWarningLimit: 4000, // in kB. Rapier carries its WebAssembly inside the script
  },
});
