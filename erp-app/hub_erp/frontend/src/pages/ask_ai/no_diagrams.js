// License: MIT
// Stands in for `mermaid` in the chat's build (aliases.mjs). CopilotKit's markdown (streamdown-vue) loads mermaid only to draw a
// ```mermaid block as a diagram, but this build is one classic script, so all of mermaid would load with the chat, and with it
// Cytoscape, whose start assigns `move` to an object while Desk has made `Array.prototype.move` read-only: an uncaught error on
// every load. The chat draws no diagram: the block's text is shown as it is.
const ESCAPES = { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" };

export default {
	initialize() {
		// Nothing to set up.
	},
	async render(_id, code) {
		return { svg: `<pre>${String(code).replace(/[&<>"']/g, (char) => ESCAPES[char])}</pre>` };
	},
};
