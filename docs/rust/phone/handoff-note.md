# The handoff note door

A company's Open WebUI Filter that wants the caller's earlier handoff note in the call asks the
program for it with `POST /phone/handoff-note` on the private port (`http://hub-agents:8801/phone/handoff-note`
from Open WebUI), body `{ "caller_number": "+12015550142" }`. The Filter does not hold a Chatwoot
token: Open WebUI lets any of its administrators run Python and read what the container holds, and
this program already holds the token.

- `200` with `{ "note": "<text>" }`: the newest private note on the caller's conversation in the phone
  inbox (the `phone` inbox of the inbox file) that carries the hidden pair
  `hub_core_note: transfer`. The program puts that pair on every private note a transfer leaves
  (Chatwoot's `content_attributes`, which staff do not see), so the note is found by the pair and
  not by words the model wrote. The text is as Chatwoot holds it; the Filter decides what to keep and
  what to tell the model. Only the newest page of messages is read. Notes left before this pair
  existed are not found.
- `200` with `{ "note": null }`: the caller is not a contact, the contact has no conversation in the
  phone inbox, or the conversation has no handoff note.
- `502` when Chatwoot answers with an error, `504` when it takes more than 3 seconds. The Filter treats
  both as no note.

The door only reads Chatwoot, and the route has no password, like every route on the private port.
The door is on while the phone feature is on.
