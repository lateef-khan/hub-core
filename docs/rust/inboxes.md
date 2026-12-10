# The company's inboxes

The company lists its Chatwoot inboxes in one file, `chatwoot/inboxes.tsv` in its repo. `just chatwoot
setup` makes or updates them from it, and the program reads the same file (`OPENWEBUI_HUB_INBOX_FILE`,
which compose sets to `/config/inboxes.tsv`) and finds each inbox in Chatwoot by its name. No inbox id goes
into any setting. The starter file lists none, and a file that lists none gets none.

One inbox per line, the columns separated by tabs. A line that starts with `#` and a blank line are skipped.

| Column | Meaning |
|---|---|
| name | The inbox's name in Chatwoot. Each name once in the file, and once in Chatwoot |
| channel | `api`, `website` or `existing` (below) |
| who answers it | `staff`, `phone`, `chat <model>` or `chat agno:<agent>` (below) |
| site address | For a `website` inbox only: the address of the site that shows the widget |

```
Phone	api	phone
Website	website	chat guest	https://www.example.com
Shop	website	chat shop-guest	https://shop.example.com
WhatsApp	existing	chat guest
Email	existing	staff
```

## Channels

Setup makes only the channels that Chatwoot's API makes from plain fields:

- `api`: an API inbox. The phone's calls go in one. Setup turns its auto-assignment off.
- `website`: a Website inbox, Chatwoot's chat widget. Setup sets the site address, the brand colour
  (`BRAND_COLOR`, when the brand has one), an empty out-of-office message, and auto-assignment off.
  `just chatwoot widget-snippet <env> '<name>'` prints the code the site pastes.
- `existing`: any other channel, such as WhatsApp, Facebook, Instagram or an email inbox. These need a
  sign-in with the outside service, which only a person can give, so the company connects each one once
  by hand in Chatwoot (Settings > Inboxes), with the name the file gives it. Setup only checks that it is
  there, and says so when it is not. Setup leaves its settings as the company made them.

An inbox setup makes gets the staff of the other listed inboxes once, so the staff who signed in before
can take its conversations. After that, who is in it is the company's to decide.

## Who answers it

- `staff`: only staff. No feature of the program writes there.
- `phone`: the phone writes its calls there, and the call log copies the calls there. One inbox at most.
- `chat <model>`: the [chat](chat.md) feature answers there with that Open WebUI model, until it hands the
  conversation to staff. `chat agno:<agent>` answers with that agent of the Hub's AgentOS instead
  ([agno-switch](agno-switch.md)). The channel does not matter: the feature answers any incoming message in a
  pending conversation of the inbox.

Setup connects the agent bot to the `phone` inbox when the phone or the call log is on, and to each `chat`
inbox when the chats are on (`OPENWEBUI_CHAT_BOT_URL` is set). It never takes the bot out of an inbox: to stop
the AI in one, take the bot out in Chatwoot (the inbox's Bot Configuration).

## How the program uses it

Each feature reads the file when it starts and asks Chatwoot for its inboxes by name:

| Feature | Inboxes |
|---|---|
| chat | each `chat <model>` inbox, with its model |
| phone, calls | the `phone` inbox |
| desk | every listed inbox: new staff are put in each one |

The program looks the names up when it starts, not setup: so the file is the only place the company
writes an inbox, and nothing setup writes can go stale when the file or Chatwoot changes. After a change to
the file, run `just chatwoot setup`, then restart the program so it reads the file again:
`docker restart <STACK_NAME>-open-webui-hub-agents-1` (on a server,
`docker restart <STACK_NAME>-open-webui-prod-hub-agents-1`). `just open-webui up` is not enough: it starts a
container again only when its settings changed, and the file is not one of them.

A feature runs with the listed inboxes Chatwoot has. One that Chatwoot does not have yet is named in the
log and in `/health`, and is used from the next start. When Chatwoot has none of a feature's inboxes, or
cannot be asked, the start fails and the program tries again later, so an inbox made later is found then.
The chats are off when the file lists no `chat` inbox, and the phone and the call log are off when it lists no
`phone` inbox. Two Chatwoot inboxes with one listed name stop the feature: rename all but one in Chatwoot.

The desk is the one exception: sign-in and the sweep do not need an inbox, so the inbox lookup never
stops the desk. It puts new staff only in the inboxes it could match to exactly one Chatwoot inbox, and
names each inbox Chatwoot does not have, or has more than once, in the log and in `/health`. When
Chatwoot cannot be asked, the desk starts with no inbox and `/health` names the error. The desk looks
the inboxes up again at each sweep, so an inbox made later, or a Chatwoot that answers again, is used
from then on, and the `/health` note changes to match.
