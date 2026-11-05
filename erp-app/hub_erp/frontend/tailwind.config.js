// License: MIT
// Shared by every page of src/pages/. frappe-ui's own preset (its colors, type and radii are Frappe's Espresso tokens). Desk has
// Bootstrap's styles, so the pages do not use Tailwind's reset: `src/shared/style.css` resets what a frappe-ui component needs
// inside `.hub-ui` (the class `mountPage` gives each page's element), and every utility is written under that class. The element
// rules of frappe-ui's preset (`select`, `input`) are put under it by `scope-to-page.js`, so nothing here reaches the rest of Desk.
import frappeUIPreset from "frappe-ui/tailwind";

// Tailwind writes only the classes it finds in `content`. frappe-ui writes its classes in its own source, so that is scanned
// too: all of its components, since a component's class can sit in a helper that another one shares (TabButtons has its
// sliding indicator's `-z-10` in its own file, and misses it when only the folders of the components in use are listed).
const FRAPPE_UI = "./node_modules/frappe-ui/src";

export default {
	presets: [frappeUIPreset],
	content: [
		"./src/**/*.{vue,js}",
		`${FRAPPE_UI}/{components,composables}/**/*.{vue,js,ts}`,
	],
	// `container` and `prose` are class names Desk's own styles may use, and Tailwind does not put them under `.hub-ui`.
	corePlugins: { preflight: false, container: false },
	blocklist: ["prose", "prose-v3"],
	important: ".hub-ui",
};
