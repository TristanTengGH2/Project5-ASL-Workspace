import { defineConfig } from "vite";

// GitHub Pages serves the site from /<repository>/, so CI passes that path in PAGES_BASE.
export default defineConfig({
  base: process.env.PAGES_BASE ?? "/",
  build: {
    rollupOptions: {
      // Dev-only pages (model smoke test, worker spike, recorder, replay) are not shipped.
      input: { app: "index.html" },
    },
  },
});
