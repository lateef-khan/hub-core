// License: MIT
// `npm test` runs the plain-JavaScript tests of hub_erp/public/js. The frappe-ui pages in frontend/ have their own
// packages and their own `npm test` (frontend/vitest.config.js).
// .frappe-source/ holds links to the Frappe and ERPNext source that the CI name check reads; it has tests of its own.
import { configDefaults, defineConfig } from "vitest/config";

export default defineConfig({ test: { exclude: [...configDefaults.exclude, "frontend/**", ".frappe-source/**"] } });
