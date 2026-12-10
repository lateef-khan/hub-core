# Ask AI panel

An **Ask AI** button on every Desk page, on the apps screen and in the website's top bar opens CopilotKit's chat with the
company's agents in Agno. The same panel serves all three: a side panel on the right, or a full page. The agent reads
only what the person may read ([The agent in Agno](agno.md)). On a site with no Agno, the chat runs in the browser, sends
nothing anywhere, and answers every message "Not connected yet".

## Who sees it

The button shows only to a person with at least one agent: an Agno agent (not a workflow), Listed, Enabled and with Runs On `Agno`, that has one
of the person's roles among its Ask AI roles ([Who may ask](roles.md)). These roles live only on the
AI Agent records. A website user (no Desk) has none unless an admin adds their role to a record. Each page asks
`hub_erp.ask_ai.api.agents` once, through `hub_erp.data`: the website can cache a page for many people, so the list is
not in the page.

## Where the code is

| Where | What |
| --- | --- |
| `hub_erp/public/js/ask_ai.js` (`app_include_js` and `web_include_js`, at an address with the app's version: `/assets/hub_erp/js/ask_ai.js?v=<version>`, so a browser fetches the new file after an upgrade) | The button in each place, the shortcut, the panel and its header, the side panel or full page, the page it is about, and what the browser remembers. It loads the chat the first time the panel opens: with `frappe.require` on the Desk, and with a script tag on the website, which has no `frappe.require` |
| `hub_erp/public/css/ask_ai.css` (`app_include_css` and `web_include_css`) | The panel's place and width, the full page, the narrower page (`--hub-page-right`), the hidden button |
| `frontend/src/pages/ask_ai/` | The chat, a [UI-kit build](../frappe-ui-pages/index.md) loaded as `/assets/hub_erp/frontend/ask_ai/ask_ai.js`: `main.js` (`hub_erp.ask_ai.mount(host, {agents, connected, full, page})`, which returns `setFull`, `setPage` and `destroy`), `AskAiChat.vue` (the picker and the chat), `page_context.js` (the page as AG-UI context), `OldChats.vue`, `ask_ai_agent.js`, `offline_agent.js`, `panel.css`, `theme.css`, `aliases.mjs`, `no_diagrams.js` |
| `hub_erp/ask_ai/` | The routes (`api.py`: the agents, the start of a run, the old chats) and the site setup step (`setup.py`) |

## More

- [What the user sees](panel.md): the button, the side panel, the full page, the agent picker and the old chats
- [The agent in Agno](agno.md): how to turn it on, the old chats, and limits
- [One run](one-run.md): the ERP checks and signs, the browser posts the run to Agno through nginx, Agno checks it
  against the note; and what the chat shows when it fails
- [Who may ask](roles.md): the Ask AI roles of each AI Agent record, and the check on each call
- [The page the agent is told](page-context.md): the DocType and record name that go with each question, and how the agent
  reads them
- [The old chats](old-chats.md): how the full page lists and opens a person's chats, and keeps people apart
- [The stream and the server](stream.md): what each open chat costs the ERP's server, as a test site measured it
- [CopilotKit](copilotkit.md): the package, the license, the agents, no telemetry, the shadow root and the build's stand-in
  for mermaid
- [Theme](theme.md): the one mapping of the Desk's theme to CopilotKit's color slots

## Tests

- `hub_erp/public/js/__tests__/ask_ai.test.js`: the button on each Desk page, on the apps screen and on the website, and
  none for a person with no agent; open and close, a new try after the chat failed to load, the shortcut, what is
  remembered; the full page when expanded, on a small screen and without the Desk; the "About" line; the page the chat is
  given and how it follows the person.
- `frontend/src/pages/ask_ai/main.test.js`: the chat says "Not connected yet", answers in the browser with no `fetch` or
  `XMLHttpRequest`, shows no license warning, and follows the dark theme; on a connected site it calls the route for the
  picked agent and shows the streamed answer; the page that goes with each run; the picker; the old chats on the full page. The routes' own tests are in
  [The agent in Agno](agno.md#tests).
- `browser-check/ask_ai.check.mjs`: the built chat in Chrome on the framework's own Desk stylesheet and layout, in light,
  dark and with a theme: the page ends where the panel starts, the button is hidden while it is open, no error where
  `Array.prototype.move` is read-only, the chat's colors and font are the Desk's, no request leaves the page, the Desk's
  elements keep their look, the expanded panel and a phone get the whole window. Run it with the framework's built
  Desk stylesheet of the version the ERP image pins, and Google Chrome (or `CHROME_PATH`):

  ```sh
  docker run --rm --entrypoint sh <erp-image> -c 'cat apps/frappe/frappe/public/dist/css/desk.bundle.*.css' > /tmp/desk.bundle.css
  npm --prefix frontend run build -- ask_ai
  DESK_CSS=/tmp/desk.bundle.css npm run check:ask-ai
  ```
