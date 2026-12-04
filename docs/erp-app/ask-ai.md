# Ask AI side panel

An **Ask AI** button in the top bar of every Desk page opens a panel on the right with CopilotKit's chat in it. No backend is
connected yet: the chat runs in the browser, sends nothing anywhere, and answers every message "Not connected yet".

## What the user sees

- **The button.** A sparkles icon in each page's top bar, before the framework's own buttons, with the tooltip "Ask AI" and its
  shortcut, Ctrl+Shift+Space (Cmd+Shift+Space on a Mac), registered with `frappe.ui.keys` so it is in the framework's
  Keyboard Shortcuts list. The framework, ERPNext, CRM, Webshop and the common browsers do not use it (Ctrl+J is the
  framework's Jump to field). In the framework version 16 the search and the bell are in the left sidebar, not the top bar.
- **The panel.** It opens on the right, and the page gets narrower by its width (400 pixels, at most 40% of the window), so it
  covers nothing. On a phone (under 768 pixels) it fills the screen. The button, the shortcut and close open and close it. The
  browser remembers whether it was open (`localStorage`, `hub_erp.ask_ai.open`).
- **The header.** The title, the page the user has open, a history button and close. The page is "About: Sales Order SO-0123"
  on a form, "About: New Sales Order" on a record not saved yet, and "About: Sales Order" on a list, report, tree or other view
  of a DocType; on any other page the line is hidden. It is only shown: nothing is sent.
- **History.** The history button is a placeholder: it is disabled and says "Chat history comes later". Nothing is stored.
- **The chat.** CopilotKit's `CopilotChat` says "Not connected yet". A message stays in the browser tab, and the answer says
  nothing was sent. A reload clears it. Its add-a-file button is hidden: files are not taken yet.

## Where the code is

| Where | What |
| --- | --- |
| `hub_erp/public/js/ask_ai.js` (`app_include_js`) | The button, the shortcut, the panel and its header (Desk's own buttons and icons), the page it is about, and what the browser remembers. It loads the chat the first time the panel opens |
| `hub_erp/public/css/ask_ai.css` (`app_include_css`) | The panel's place and width, the narrower page, the phone width |
| `frontend/src/pages/ask_ai/` | The chat, a [UI-kit build](frappe-ui-pages.md) loaded as `/assets/hub_erp/frontend/ask_ai/ask_ai.js`: `main.js` (`hub_erp.ask_ai.mount(host)`), `Chat.vue`, `offline_agent.js`, `theme.css` |

The chat is in a shadow root of its own, with CopilotKit's stylesheet and `theme.css` inside it. CopilotKit's styles are
Tailwind 4 in cascade layers, so any rule of the Desk outside a layer (Bootstrap's `p`, `a`, `button`) would win over them; the
shadow root keeps the Desk's rules out and CopilotKit's in. The styles are read as text (`?raw`), so the build's Tailwind 3 does
not process them.

## CopilotKit

The package is `@copilotkit/vue` (pinned in `frontend/package.json`), its `v2` entry and its `styles.css`. It is MIT.

- **Only the chat.** CopilotKit's Vue `CopilotSidebar`, `CopilotPopup` and `CopilotThreadsDrawer` need a paid license. The panel
  is Hub Core's own, and only `CopilotKitProvider` and `CopilotChat` are used. In version 1.91.0 the provider works out the
  license from what a runtime reports. With no runtime there is no license status, every feature is on, and no license banner or
  warning shows. The unit test checks that no warning shows.
- **No backend.** The provider does not start without a runtime address, a CopilotKit key or an agent, so it gets
  `OfflineAgent` (`offline_agent.js`), which runs in the browser and answers "Not connected yet". There is no runtime address and
  no key, so CopilotKit calls no server. A backend replaces `OfflineAgent` with a real agent.
- **No telemetry.** The part of CopilotKit in the browser that sends usage data is its inspector (`@copilotkit/web-inspector`).
  It loads only when the build is a development build and `enableInspector` is not `false`. The build is a production build, and
  `Chat.vue` passes `:enable-inspector="false"` as well. CopilotKit's other telemetry is in its runtime (a server), which Hub
  Core does not run; it is turned off with `COPILOTKIT_TELEMETRY_DISABLED=true` or `DO_NOT_TRACK=1` in the runtime's
  environment.

## Theme

`frontend/src/pages/ask_ai/theme.css` is the one mapping of the Desk's theme to CopilotKit's color slots. Each slot reads a Desk
token, so the chat follows light and dark (the framework flips its tokens on `<html data-theme>`) and the
[Brand Color](brand.md#theme) (the Hub Core theme sets `--btn-primary`); no color is written in it.

| CopilotKit slot | Desk token |
| --- | --- |
| `--background`, `--card`, `--popover` | `--fg-color`, `--card-bg`, `--popover-bg` |
| `--foreground` and every `-foreground` but the primary's | `--text-color` |
| `--primary`, `--primary-foreground` | `--btn-primary`, `--hub-brand-on` (else `--neutral`) |
| `--secondary`, `--muted`, `--accent` | `--control-bg`, `--subtle-fg`, `--fg-hover-color` |
| `--muted-foreground` | `--text-muted` |
| `--border`, `--input`, `--ring` | `--border-color`, `--border-color`, `--outline-gray-3` |
| `--radius` | `--border-radius-md` |
| the font (`--cpk-default-font-family`) | `--font-stack`, the Desk's own font |

CopilotKit and the framework both name a variable `--primary`, so the Desk's values are read on the shadow root's host under
names of their own (`--hub-ask-ai-primary`). CopilotKit paints the message box and the send button with fixed grays, so
`theme.css` gives them the slots too (found by CopilotKit's `data-testid` names). For its other fixed grays, `main.js` puts
CopilotKit's `dark` class on the chat while the Desk is dark.

## Tests

- `hub_erp/public/js/__tests__/ask_ai.test.js`: the button on each page, open and close, a new try after the chat failed to
  load, the shortcut, what is remembered, the history placeholder and the "About" line.
- `frontend/src/pages/ask_ai/main.test.js`: the chat says "Not connected yet", answers in the browser with no `fetch` or
  `XMLHttpRequest`, shows no license warning, and follows the dark theme.
- `browser-check/ask_ai.check.mjs` (`npm run check:ask-ai`): the built chat in Chrome, in light, dark and with a Brand Color:
  the chat's colors are the Desk's tokens, the font is the Desk's, no request leaves the page, the Desk's elements keep their
  look, the page gets narrower, and a phone gets the full width.
