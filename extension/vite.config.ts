import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import tailwind from "@tailwindcss/vite";
export default defineConfig({
  plugins: [react(), tailwind()],
  base: "./",
  build: {
    target: "chrome116",
    rollupOptions: {
      input: [
        "popup.html",
        "workspace.html",
        "offscreen.html",
        "src/capture/worker.ts",
      ],
      output: {
        entryFileNames: (chunk) =>
          chunk.name === "worker" ? "worker.js" : "assets/[name]-[hash].js",
      },
    },
  },
});
