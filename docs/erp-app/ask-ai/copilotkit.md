# Ask AI: CopilotKit

How the [Ask AI side panel](index.md) uses CopilotKit.

The package is `@copilotkit/vue` (pinned in `frontend/package.json`), its `v2` entry and its `styles.css`. It is MIT.

- **Only the chat.** CopilotKit's Vue `CopilotSidebar`, `CopilotPopup` and `CopilotThreadsDrawer` need a paid license, so the
  panel is Hub Core's own and only `CopilotKitProvider` and `CopilotChat` are used. In 1.91.0 the license comes from what a
  runtime reports; with no runtime every feature is on and no license banner or warning shows.
- **No runtime.** The provider needs a runtime address, a CopilotKit key or an agent, so it gets an agent and nothing else:
  with no address and no key, CopilotKit calls no server of its own. On a connected site the agent is `AskAiAgent`
  (`ask_ai_agent.js`), AG-UI's `HttpAgent` to the ERP's Ask AI route ([The agent in Agno](agno.md)); on any other site it is
  `OfflineAgent` (`offline_agent.js`), which answers in the browser.
- **No telemetry.** In the browser, only CopilotKit's inspector (`@copilotkit/web-inspector`) sends usage data. It loads only in a
  development build with `enableInspector` not `false`; the build is a production build, and `Chat.vue` passes
  `:enable-inspector="false"` as well. CopilotKit's other telemetry is in its runtime (a server), which Hub
  Core does not run; it is turned off with `COPILOTKIT_TELEMETRY_DISABLED=true` or `DO_NOT_TRACK=1` in the runtime's
  environment.

## The shadow root and the build

The chat is in a shadow root of its own, with CopilotKit's stylesheet and `theme.css` inside it. CopilotKit's styles are
Tailwind 4 in cascade layers, so any rule of the Desk outside a layer (Bootstrap's `p`, `a`, `button`) would win over them; the
shadow root keeps the Desk's rules out and CopilotKit's in. The styles are read as text (`?raw`), so the build's Tailwind 3 does
not process them.

The build replaces `mermaid` with `no_diagrams.js` (`aliases.mjs`). The build is one script, so all of mermaid would load with
the chat, and Cytoscape under it assigns `move` where the Desk made `Array.prototype.move` read-only: an error on every load. The
script is 4.7 MB (1.1 MB gzip), loaded the first time the panel opens.
