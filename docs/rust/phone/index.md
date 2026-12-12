# phone

The phone feature of the `hub-agents` program: it answers a company's callers with the voice, writes each call
into Chatwoot, and puts a call through to staff. It is off without an inbox that the company's inbox file says
`phone` for. Each page holds one topic. Open only the one you need.

| Page | What it holds |
|---|---|
| [settings](settings.md) | The settings, the inbox the calls are written in, and which routes face the internet |
| [transfer](transfer.md) | `voice/phone.yaml`, the `transfer_to_staff` tool, and the `goto` and `sip-refer` modes |
| [warm-up](warm-up.md) | What the program sends while the greeting plays, and what comes back |
| [call-ends](call-ends.md) | How a call ends when nobody speaks, how the voice is helped, and the spans of a call |
| [test-caller](test-caller.md) | The dev tool that plays recorded lines into the call code |
| [handoff-note](handoff-note.md) | `POST /phone/handoff-note`, the route a Filter asks for a caller's earlier handoff note |
| [clock](clock.md) | The clock tool: whether a team is open now |
