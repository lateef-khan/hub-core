# phone transfers

`voice/phone.yaml` names who puts a call through to staff, and which extensions the model may put a call through to:

```yaml
transfer:
  mode: goto       # goto: the program transfers the bridge's GoTo web call; sip-refer: OpenAI refers it
  test_target: ""  # optional; while set, every transfer goes to this extension
  extension_pattern: "[0-9]{3,5}"  # optional; the extensions the model may use (this is the default)
  failure_extension: "1107"        # optional; where a call goes when the model cannot answer
departments:       # optional; name: extension. Checked at GoTo at start; `operator` is where a failed call goes
  sales: "1101"
  operator: "1107"
call_chat_idle_minutes: 60   # optional
```

`transfer_to_staff(extension, note, team)` takes the internal extension the model read in its documents, the
whole private note, and optionally a team name. The
program puts the call through only when `transfer.extension_pattern` matches all of the extension (three
to five digits when not set), so a phone number outside the office is refused whatever the model says,
and the model is told so. The model writes the whole note, from a template in its documents, and the
program posts it as the private note of the call's conversation just as it is: no wording is added.
A blank note is refused like a wrong extension: nobody is put through, nothing is posted, and the model is
told to write the note and ask again. The chats' `request_human` posts its note the same way (the `staff-note` crate).
When `team` is given and Chatwoot has a team of that name (the case does not matter), the program sets it on
the conversation; with no team or no such team the conversation has none, and the call goes on. The note
carries the hidden pair `hub_core_note: transfer`, which `POST /phone/handoff-note` finds it by, so the
template needs no fixed first word. When the model cannot answer, no model writes the note, and the
program writes a short `Handoff — phone` note of its own that says why and what the caller said, with
the same hidden pair. With
`test_target` set every transfer still goes there, and the pattern still applies to what the model gave.
The program does not check the office hours: the model asks the clock tool first and decides.

In mode `goto` the feature checks at start that every listed department's extension, and
`failure_extension`, exists at GoTo, and does not start, naming it, when one does not: GoTo answers a
transfer to a missing extension with success, and the caller is lost. For the same reason each
extension the model gives is checked against GoTo's extension list (read again after a minute) before
the transfer, and the model is told when GoTo has no such extension. It is tried again, as any start that fails, while
the other features run. The phone also needs
`OPENWEBUI_HUB_URL`, `OPENWEBUI_HUB_TOKEN` and `OPENWEBUI_HUB_PASSWORD`.

In mode `sip-refer` OpenAI refers the call to `sip:<extension>@<host>`: Asterisk answers 400 to a
`Refer-To` that is not a `sip:` or `sips:` URI, and its dialplan reads only the user part. The host is
the host of the incoming call's `From` address, which is the phone bridge. The log names the target URI and whether the refer was taken (`asking the voice to refer the
call`, `the voice took the refer`, `the voice refused the refer`).
