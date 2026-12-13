/// <reference types="vitest/config" />
import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

// Fejlesztéshez: a Vite (5173) az /api és /launch kéréseket a futó CMDDeck-szerverre
// továbbítja. A cél portját a CMDDECK_API környezeti változó adja (a szerver kiírja).
// changeOrigin: a Host fejléc a célé lesz, így a szerver Host-ellenőrzése átengedi.
const api = process.env.CMDDECK_API ?? "http://127.0.0.1:8765";

export default defineConfig({
  plugins: [react()],
  base: "./",
  // assetsInlineLimit: 0 – a kis betűfájlokat se ágyazza be data: URL-ként, mert a
  // szerver szigorú CSP-je (font-src 'self') azt tiltja; így minden asset saját fájl.
  build: { outDir: "dist", emptyOutDir: true, sourcemap: false, assetsInlineLimit: 0 },
  server: {
    proxy: {
      "/api": { target: api, changeOrigin: true },
      "/launch": { target: api, changeOrigin: true },
    },
  },
  test: {
    environment: "jsdom",
    globals: true,
    setupFiles: ["./src/test/setup.ts"],
    css: false,
  },
});
