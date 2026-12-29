import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

const address = { host: "127.0.0.1", port: 8766, strictPort: true };

export default defineConfig({
  base: "./", // the built pages also work from a folder of another site
  plugins: [react()],
  server: { ...address, fs: { allow: ["../.."] } }, // the meshes of the arm are in models/
  preview: address,
  build: {
    rolldownOptions: { input: ["index.html"] },
    chunkSizeWarningLimit: 4000, // in kB. Rapier carries its WebAssembly inside the script
  },
});
