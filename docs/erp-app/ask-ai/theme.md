# Ask AI: theme

The colors and font of the [Ask AI side panel](index.md)'s chat.

`frontend/src/pages/ask_ai/theme.css` is the one mapping of the Desk's theme to CopilotKit's color slots. Each slot reads a Desk
token, so the chat follows light and dark (the framework flips its tokens on `<html data-theme>`) and the
[Brand Color](../brand.md#theme) (the Hub Core theme sets `--btn-primary`); no color is written in it.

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
