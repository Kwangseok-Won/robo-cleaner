import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

const address = { host: "127.0.0.1", strictPort: true };

export default defineConfig({
  base: "./", // the built pages also work from a folder of another site
  plugins: [react()],
  server: { ...address, port: 8766, fs: { allow: ["../.."] } }, // the meshes are in models/
  preview: { ...address, port: 8767 }, // for the tests, beside a server for development
  build: {
    rolldownOptions: { input: ["index.html"] },
    license: { fileName: "licenses.md" }, // of the npm packages that are in the scripts
    chunkSizeWarningLimit: 4000, // in kB. Rapier carries its WebAssembly inside the script
  },
});
