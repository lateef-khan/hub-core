// License: MIT
// The modules the chat's build replaces (build.mjs reads this file as Vite's `resolve.alias`): mermaid, with Cytoscape under it,
// becomes a stand-in that draws no diagram (no_diagrams.js says why).
import { fileURLToPath } from "node:url";

export default { mermaid: fileURLToPath(new URL("./no_diagrams.js", import.meta.url)) };
