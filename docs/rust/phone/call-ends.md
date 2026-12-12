# How a call ends

How a call ends when nobody speaks, and how the voice is helped when it does not hand a question over:

- A transfer the phone side does not take, or (GoTo API mode only) that leaves the call up for 20
  seconds, is told to the caller as "I couldn't reach the team just now". In sip-refer mode the phone side taking the transfer
  ends the hub's part: the session is hung up at once and nothing is spoken. In both modes, the end note of
  a call whose transfer went through says the call was handed to the phone system and the hub cannot see
  if anyone answered.
- When the caller spoke last and neither side has said anything for 4 seconds, or the voice's last line was
  a bare "okay", a promised look-up or a promised transfer and nothing has been said for 3 seconds, and
  the caller's words were never handed over, the program sends the caller's last turn to the model
  itself (not words the voice already answered).
- A line nobody speaks on is asked "Are you still there?" after 30 seconds. After 30 more it hears a short
  goodbye and is hung up. A call whose voice said goodbye and then went quiet for 6 seconds is hung up
  too, and its end note says "the AI ended the call": the voice often says goodbye without handing it
  to the model, so no `end_call` comes.
- The model may end its reply with one line `PLAN: ...`. Only the reply's last non-empty line counts, and only
  when it starts with the plain capital label `PLAN:` (not `Plan:`, not inside markdown); a `Plan:` line
  anywhere else is spoken. The program cuts that one line off before the voice reads the reply and gives it to the voice as the plan (a thinking note, spoken after the answer). The `plan` tool of
  the Python tool `phone_call` is gone; a plan from an older copy of it still works.
- The voice gets a thinking note the moment it hands a question over, and one for each tool the model
  starts.
- Each call is one `phone.call` span (call key, `end_reason`, `duration_ms`) and each question to the
  model a `phone.turn` span under it (`wait_ms`, `tools`, `rounds`, `outcome` of `answered`, `timed_out`,
  `failed` or `caller_left`). The request to Open WebUI carries the turn's `traceparent`, so Open WebUI's
  trace of the answer (model calls, tool calls) is a child of the turn in Tempo. Debug logs name the type
  of every event of the voice session, never what it holds.
