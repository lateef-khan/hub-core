// License: MIT
// `npm test` runs the plain-JavaScript tests of hub_erp/public/js. The frappe-ui pages in frontend/ have their own
// packages and their own `npm test` (frontend/vitest.config.js).
import { configDefaults, defineConfig } from "vitest/config";

export default defineConfig({ test: { exclude: [...configDefaults.exclude, "frontend/**"] } });
