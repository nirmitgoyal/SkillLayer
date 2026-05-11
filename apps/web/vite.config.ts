import react from "@vitejs/plugin-react";
import { resolve } from "node:path";
import { defineConfig } from "vite";

export default defineConfig({
  plugins: [react()],
  root: resolve(__dirname),
  build: {
    outDir: "../../dist/web",
    emptyOutDir: true
  },
  server: {
    host: "127.0.0.1",
    port: 5173,
    strictPort: false
  },
  resolve: {
    alias: {
      "@skilllayer/contracts": resolve(__dirname, "../../packages/contracts/src")
    }
  }
});
