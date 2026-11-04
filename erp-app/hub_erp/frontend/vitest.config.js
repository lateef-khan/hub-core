// License: MIT
import vue from "@vitejs/plugin-vue";
import frappeui from "frappe-ui/vite";
import { defineConfig } from "vitest/config";

export default defineConfig({
	// The Item Explorer grid's test (src/desk) mounts a Desk bundle from ../hub_erp/public/js, whose TanStack Vue packages are
	// in ../node_modules, which has no Vue: the bundle and those packages use this package's Vue.
	resolve: { dedupe: ["vue"] },
	plugins: [frappeui({ frappeProxy: false, jinjaBootData: false, buildConfig: false, codeLanguages: true }), vue()],
	test: {
		environment: "jsdom",
		include: ["src/**/*.test.js"],
		setupFiles: ["./src/shared/test-setup.js"],
		// frappe-ui is raw TypeScript and Vue source: Vite compiles it, as it does in the build.
		server: { deps: { inline: ["frappe-ui", /@tanstack\/vue-/, "vue-demi"] } },
	},
});
