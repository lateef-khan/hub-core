# Ask AI: the page the agent is told

How the [Ask AI panel](index.md) tells the agent which page the person has open, so "this" and "this record" mean
something.

## What goes

Each question carries one entry of AG-UI's `context`: the description "The ERP page the person has open" and a value that
is only a reference, never a field value.

| The page | The value |
| --- | --- |
| A record's form | The DocType and the record name: `Sales Order SO-0123` |
| A record not saved yet | `new` and the DocType: `new Sales Order` |
| A list, report, tree or other view of a DocType | The DocType and the view: `Sales Order List`, `Sales Order Report` |
| Any other page, or the website | No entry |

These are the rules of the panel's "About" line ([What the user sees](panel.md)). The DocType is its real name, not its
translation, because the agent's tools take the real name. When the person moves to another page with the panel open,
the next question carries the new page.

## The way there

1. `hub_erp/public/js/ask_ai.js` works out the page for the "About" line and for the chat. It gives the chat the page when
   it mounts, and again with `setPage` when the route or the form changes.
2. `PageContext` (`frontend/src/pages/ask_ai/page_context.js`) is a part with no look, inside CopilotKit's provider. It
   calls `useAgentContext` with the page, so CopilotKit adds the entry to the `context` of every run of every agent, and
   takes it away when the page is empty.
3. The browser posts the run with its `context` to Agno through the ERP's nginx, as it came ([One run](one-run.md)).
4. Agno's AG-UI interface (`agno.os.interfaces.agui`, 3.3.0) turns the `context` list into the run's `dependencies`: a dict
   with each entry's `description` as the key and its `value` as the value. It also sets `add_dependencies_to_context`, so
   Agno adds the page to the person's question. The agent sees it with no code of the company's.

## What the agent does with it

It reads the record with its ERP tools, which answer with the person's rights, when the person says "this" or "this
record". The agent scaffold of `just agents new` and the example in the ops kit README carry a line that says so. An agent
a company wrote before keeps its own instructions, so it needs that line.
