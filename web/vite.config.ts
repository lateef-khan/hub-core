/// <reference types="vitest/config" />
import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { readFileSync } from "node:fs";
import { fileURLToPath, URL } from "node:url";
import { defineConfig } from "vite";
import dts from "vite-plugin-dts";

const manifest = JSON.parse(readFileSync(new URL("./package.json", import.meta.url), "utf8")) as {
    dependencies: Record<string, string>;
    peerDependencies: Record<string, string>;
};

// Everything the package depends on stays out of the bundle, so the Implementation's install has
// one copy of React and one of assistant-ui's context, however many packages ask for them.
const external = [...Object.keys(manifest.dependencies), ...Object.keys(manifest.peerDependencies)];

export default defineConfig({
    plugins: [
        react(),
        tailwindcss(),
        dts({
            tsconfigPath: "./tsconfig.app.json",
            entryRoot: "src",
            include: ["src"],
            exclude: ["src/test/**", "src/**/*.test.*"],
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
        setupFiles: ["src/test/setup.ts"],
        // The Launcher's iframes point at made-up hosts; loading them would only print network errors.
        environmentOptions: {
            happyDOM: { settings: { navigation: { disableChildFrameNavigation: true } } },
        },
    },
});
