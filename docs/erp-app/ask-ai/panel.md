# Ask AI: what the user sees

The button, the side panel, the full page, the agent picker and the old chats of the [Ask AI panel](index.md).

- **The button.** A sparkles icon with the tooltip "Ask AI": before the framework's buttons in each Desk page's top bar,
  before the bell on the apps screen (the framework's `desktop_screen` event), and as "Ask AI" first on the right of the
  website's top bar. On the Desk, Ctrl+Shift+Space (Cmd+Shift+Space on a Mac) opens and closes it too, registered with
  `frappe.ui.keys` so it is in the framework's Keyboard Shortcuts list. While the panel is open the button is hidden.
- **The side panel.** It opens on the right, and the page gets narrower by its width (400 pixels, at most 40% of the
  window), so it covers nothing: the framework's body is a flex row with `padding: 0 !important`, so `ask_ai.css` gives
  `.main-section` a right margin. A part of a page fixed to the right edge of the window, like the Traces page's drawer,
  sets `right: var(--hub-page-right, 0px)`, which `ask_ai.css` makes the panel's width while it is open.
- **The full page.** The panel covers the window, the Desk's sidebar and its icon rail too (it is above the sidebar's layer), and the page under it does not scroll. The expand button in the header
  turns the side panel into the full page and back. It is the only way the chat opens on a small screen (under 768
  pixels) and for a person without the Desk; there the expand button is hidden. The browser remembers whether the panel
  was open and whether it was expanded (`localStorage`, `hub_erp.ask_ai.open` and `hub_erp.ask_ai.full`).
- **The header.** The title, on the Desk the page the user has open, expand and close. The page is "About: Sales Order
  SO-0123" on a form, "About: New Sales Order" on a record not saved yet, and "About: Sales Order" on a list, report,
  tree or other view of a DocType; elsewhere the line is hidden.
- **The page the agent is told.** The same page goes with each question, as a reference and never a field value:
  [The page the agent is told](page-context.md).
- **The agent picker.** A person with two or more agents gets a dropdown above the chat. The site's own Ask AI agent
  comes first, then the others by title. Picking another agent starts a new chat with it. CopilotKit's Vue package has
  no agent picker, so this one is Hub Core's.
- **The old chats.** On the full page only, a list on the left: "New chat" and the person's last 30 chats with the
  picked agent, the last one used first, named by their first question. Opening one shows its questions and answers,
  and the next question goes on in it. "New chat" reads the list again.
- **The chat.** CopilotKit's `CopilotChat` says "Ask the assistant" and shows the answer as it comes. On a site with no
  Agno it says "Not connected yet": a message stays in the browser tab, and the answer says nothing was sent. The
  add-a-file button is hidden. A diagram (a mermaid block) is shown as its text.
