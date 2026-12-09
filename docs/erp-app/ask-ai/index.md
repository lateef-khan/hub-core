# Ask AI side panel

An **Ask AI** button in the top bar of every Desk page opens a panel on the right with CopilotKit's chat in it. On a site
connected to the company's agent in Agno, the chat streams the agent's answer, and the agent reads only what the person may
read ([The agent in Agno](agno.md)). On any other site the chat runs in the browser, sends nothing anywhere, and answers every
message "Not connected yet".

## What the user sees

- **The button.** A sparkles icon in each page's top bar, before the framework's own buttons, with the tooltip "Ask AI" and its
  shortcut, Ctrl+Shift+Space (Cmd+Shift+Space on a Mac), registered with `frappe.ui.keys` so it is in the framework's
  Keyboard Shortcuts list. The framework, the ERP, CRM, Webshop and the common browsers do not use it (Ctrl+J is the
  framework's Jump to field). In the framework version 16 the search and the bell are in the left sidebar, not the top bar.
- **The panel.** It opens on the right, and the page gets narrower by its width (400 pixels, at most 40% of the window), so it
  covers nothing: the framework's body is a flex row with `padding: 0 !important`, so `ask_ai.css` gives `.main-section` a right
  margin. A part of a page fixed to the right edge of the window, like the Traces page's drawer, ends where the page ends:
  it sets `right: var(--hub-page-right, 0px)`, which `ask_ai.css` makes the panel's width while it is open. On a phone
  (under 768 pixels) the panel fills the screen. The button and the shortcut open it; the panel's close button and the
  shortcut close it. While the panel is open the button is hidden, and it comes back when the panel closes. The browser
  remembers whether it was open (`localStorage`, `hub_erp.ask_ai.open`).
- **The header.** The title, the page the user has open, a history button and close. The page is "About: Sales Order SO-0123"
  on a form, "About: New Sales Order" on a record not saved yet, and "About: Sales Order" on a list, report, tree or other view
  of a DocType; on any other page the line is hidden. It is only shown: nothing is sent.
- **History.** A disabled placeholder that says "Chat history comes later". Nothing is stored.
- **The chat.** On a connected site, CopilotKit's `CopilotChat` says "Ask the assistant" and shows the answer as it comes.
  On any other site it says "Not connected yet": a message stays in the browser tab, and the answer says nothing was sent.
  A reload clears the chat. The add-a-file button is hidden. A diagram (a mermaid block) is shown as its text.

## Where the code is

| Where | What |
| --- | --- |
| `hub_erp/public/js/ask_ai.js` (`app_include_js`) | The button, the shortcut, the panel and its header (Desk's own buttons and icons), the page it is about, and what the browser remembers. It loads the chat the first time the panel opens |
| `hub_erp/public/css/ask_ai.css` (`app_include_css`) | The panel's place and width, the narrower page (`--hub-page-right`), the hidden button, the phone width |
| `frontend/src/pages/ask_ai/` | The chat, a [UI-kit build](../frappe-ui-pages/index.md) loaded as `/assets/hub_erp/frontend/ask_ai/ask_ai.js`: `main.js` (`hub_erp.ask_ai.mount(host)`), `Chat.vue`, `ask_ai_agent.js`, `offline_agent.js`, `theme.css`, `aliases.mjs`, `no_diagrams.js` |
| `hub_erp/ask_ai/` | The Ask AI route to Agno (`api.py`), the body it takes (`types/run_input.py`) and the site setup step (`setup.py`) |

## More

- [The agent in Agno](agno.md): how to turn it on, one run from the browser to Agno and the ERP, failures, and limits
- [CopilotKit](copilotkit.md): the package, the license, the agents, no telemetry, the shadow root and the build's stand-in
  for mermaid
- [Theme](theme.md): the one mapping of the Desk's theme to CopilotKit's color slots

## Tests

- `hub_erp/public/js/__tests__/ask_ai.test.js`: the button on each page and hidden while the panel is open, open and close, a
  new try after the chat failed to load, the shortcut, what is remembered, the history placeholder and the "About" line.
- `frontend/src/pages/ask_ai/main.test.js`: the chat says "Not connected yet", answers in the browser with no `fetch` or
  `XMLHttpRequest`, shows no license warning, and follows the dark theme; on a connected site it calls the route and shows
  the streamed answer. The route's own tests are in [The agent in Agno](agno.md#tests).
- `browser-check/ask_ai.check.mjs` (`DESK_CSS=<desk.bundle.css> npm run check:ask-ai`, the file's head says where to get it):
  the built chat in Chrome on the framework's own Desk stylesheet and layout, in light, dark and with a theme: the page
  ends where the panel starts, the button is hidden while it is open, no error where `Array.prototype.move` is read-only, the chat's colors and font are the Desk's, no
  request leaves the page, the Desk's elements keep their look, and a phone gets the full width.
