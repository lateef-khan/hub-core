// License: MIT
import vue from "@vitejs/plugin-vue";
import frappeui from "frappe-ui/vite";
import { defineConfig } from "vitest/config";

export default defineConfig({
	// The tests of src/desk mount Desk bundles and the shared list from ../hub_erp/public/js, whose TanStack Vue packages are
	// in ../node_modules, which has no Vue: the bundles and those packages use this package's Vue, and the shared list its
	// TanStack Virtual (as the build does, see build.mjs).
	resolve: { dedupe: ["vue", "@tanstack/vue-virtual"] },
	plugins: [frappeui({ frappeProxy: false, jinjaBootData: false, buildConfig: false, codeLanguages: true }), vue()],
	test: {
		environment: "jsdom",
		include: ["src/**/*.test.js"],
		setupFiles: ["./src/shared/test-setup.js"],
		// The framework's UI kit is raw TypeScript and Vue source: Vite compiles it, as it does in the build.
		server: { deps: { inline: ["frappe-ui", /@tanstack\/vue-/, "vue-demi"] } },
	},
});
