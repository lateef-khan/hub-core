/// <reference types="vitest/config" />
import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { readFileSync } from "node:fs";
import { fileURLToPath, URL } from "node:url";
import { defineConfig, type Plugin } from "vite";
import dts from "vite-plugin-dts";

const manifest = JSON.parse(readFileSync(new URL("./package.json", import.meta.url), "utf8")) as {
  dependencies: Record<string, string>;
  peerDependencies: Record<string, string>;
};

// Dependencies and peers stay out of the bundle. Peers are what share a React context with the
// Implementation (React, react-query, assistant-ui), so the host's single copy is the one used.
const external = [...Object.keys(manifest.dependencies), ...Object.keys(manifest.peerDependencies)];

// The tokens ship as their own file so an Implementation with its own Tailwind build can import
// them without taking the whole stylesheet.
const shipTheme: Plugin = {
  name: "ship-theme",
  generateBundle() {
    this.emitFile({
      type: "asset",
      fileName: "theme.css",
      source: readFileSync(new URL("./src/theme.css", import.meta.url), "utf8"),
    });
  },
};

export default defineConfig({
  plugins: [
    react(),
    shipTheme,
    tailwindcss(),
    dts({
      tsconfigPath: "./tsconfig.app.json",
      entryRoot: "src",
      include: ["src"],
      exclude: ["src/shared/test/**", "src/**/*.test.*"],
    }),
  ],
  // The vendored components under src/components are assistant-ui's own and import through this
  // alias. It is not a style preference: rewriting their imports would make every future
  // `shadcn add` a merge instead of an overwrite.
  resolve: {
    alias: {
      "@": fileURLToPath(new URL("./src", import.meta.url)),
    },
  },
  build: {
    lib: {
      entry: "src/index.ts",
      formats: ["es"],
      fileName: "index",
      cssFileName: "style",
    },
    rollupOptions: {
      external: (id) => external.some((name) => id === name || id.startsWith(`${name}/`)),
    },
  },
  // Vitest reads this block, so the runner needs no config file of its own.
  test: {
    environment: "happy-dom",
    include: ["src/**/*.test.{ts,tsx}"],
    setupFiles: ["src/shared/test/setup.ts"],
    // The Launcher's iframes point at made-up hosts; loading them would only print network errors.
    environmentOptions: {
      happyDOM: { settings: { navigation: { disableChildFrameNavigation: true } } },
    },
  },
});
