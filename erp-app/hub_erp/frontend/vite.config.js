// License: MIT
// Builds the phone page's Vue app (src/main.js) into one script and one stylesheet that the Desk page `my-visits` loads
// (hub_erp/hub_erp/page/my_visits/my_visits.js). The output goes to hub_erp/public/frontend/my_visits/, which git ignores.
import vue from "@vitejs/plugin-vue";
import frappeui from "frappe-ui/vite";
import { defineConfig } from "vite";

export default defineConfig({
	plugins: [
		// Only what a Desk page needs: no dev proxy, no Jinja boot data, no build config of a standalone frontend.
		frappeui({ frappeProxy: false, jinjaBootData: false, buildConfig: false, codeLanguages: true }),
		vue(),
	],
	define: { "process.env.NODE_ENV": '"production"' },
	build: {
		outDir: "../hub_erp/public/frontend/my_visits",
		emptyOutDir: true,
		// One classic script, so Desk loads it with a script tag and nothing else.
		lib: { entry: "src/main.js", formats: ["iife"], name: "hubErpMyVisits", fileName: () => "my_visits.js", cssFileName: "my_visits" },
	},
});
