# The warm-up

While the greeting plays, the phone program warms the backend up. It is always on and has no setting.
It opens the call's chat in Open WebUI (titled `call:<key>`, the chat the caller's first question
then uses) and sends the agent one message: `Warm-up: the call has started.` The caller's number, in
E.164 (`+12015550142`), goes with it as the hidden Open WebUI chat variable `caller_number`
(`chat_variables` in the completion request). Open WebUI keeps chat variables out of the model's
messages and hands them to the model's filters as `__metadata__["chat_variables"]`, in this
request and in the later ones of the chat. So the model never sees the number, and a company's
Filter can use it, for example to look the caller up and add a hint to the message.
A caller whose own number does not come through arrives as `OPENWEBUI_PHONE_FALLBACK_NUMBER`.

Hub Core does nothing with the number itself. What a call knows about its caller is the company's
Open WebUI Filter, in the company's `open-webui/filters/` folder (see `filters:` under setup).

- The warm-up never makes the caller wait. It runs on its own, outside the turn that holds the
  caller's questions to one at a time, so the first question is sent at once, even while the warm-up is
  still being answered.
- The reply goes to the voice's plan, never to its words. Only a last line that starts with `PLAN:` is
  used, as a plan from the plan tool is; every other word of the reply is dropped. A reply with no
  plan line tells the voice nothing.
- A plan that arrives after the voice has handed over the first question is dropped.
- The warm-up has 15 seconds. The greeting and the caller's first sentence take a few seconds, so a
  plan that comes much later helps nobody, and a short limit keeps the warm-up from running beside
  the first question for long. A warm-up that fails or runs out of time is logged and changes nothing
  in the call.

The phone program no longer looks up the caller's earlier handoff note in Chatwoot. A company that
wants it in the call adds it in its Filter. The note is still written to Chatwoot.
