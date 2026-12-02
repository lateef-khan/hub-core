// License: MIT
// Puts every rule that styles a bare element (`select`, `input`, `html`, `:focus-visible`) under the pages' class, so a page's
// stylesheet, which stays loaded in Desk after the page is left, does not restyle Desk's own controls. The framework's UI kit's Tailwind
// preset writes those rules outside Tailwind's `important` option (the forms plugin, the select arrow, the focus ring, the
// font), and `corePlugins.preflight: false` does not turn them off.
//
// The scope is `:where(.hub-ui)`: it adds no specificity, so every rule keeps the weight it had and the page looks as before.
// Left alone: a rule of custom properties only (`:root`, `[data-theme="dark"]`: the tokens, which nothing reads outside a page),
// a rule that starts with a class (a utility, `.lucide-x`, `.fui-spinner`), and keyframes.
// The class `mountPage` gives each page's element (src/shared/mount.js, which this file cannot import: it loads Vue and CSS).
const WITHIN = ":where(.hub-ui)";

export default function scopeToPage() {
	return {
		postcssPlugin: "hub-erp-scope-to-page",
		Rule(rule) {
			if (rule.parent?.type === "atrule" && rule.parent.name.endsWith("keyframes")) return;
			if (rule.nodes.every((node) => node.type === "decl" && node.prop.startsWith("--"))) return;

			rule.selectors = rule.selectors.map(scope);
		},
	};
}
scopeToPage.postcss = true;

function scope(selector) {
	const text = selector.trim();

	// Already inside the page, or a class (a name the framework's UI kit owns).
	if (text.startsWith(".") || text.includes(WITHIN)) return text;

	// `html` and `body` hold the page's element, so the page's element stands for them.
	const root = text.match(/^(?:html|body)(?![\w-])(.*)$/s);
	if (root) return `${WITHIN}${root[1]}`;

	// The theme is written on `<html>`, above the page: `[data-theme=dark] [type=checkbox]` is the page's checkbox in dark theme.
	const theme = text.match(/^(\[data-theme[^\]]*\])(.*)$/s);
	if (theme) return `${theme[1]} ${WITHIN}${theme[2]}`;

	return `${WITHIN} ${text}`;
}
