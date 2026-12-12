# When something fails

- A feature whose required setting is missing or blank is **off**; the others run. The log and
  `/health` name the variable.
- A feature that cannot start now (the phone's department check could not reach GoTo) is tried again
  after 1 second, then twice as long each time, up to 5 minutes. Until it starts, its routes answer 503
  on the private port and 404 on the public one.
- A job that panics, or returns when it should not, is started again after the same growing wait. A
  new copy starts only after the old one has ended, so the call log never runs twice. A job that has
  run for 10 minutes starts its waits again from 1 second.
- A panic in a request is a `500` for that request; a panic in one answer or one phone call ends only
  that one, and a phone call that panics is hung up. A panic in a phone call's ask to the backend is a
  failed ask: no more agents are asked, and the caller is put through or told sorry as when every ask
  fails (`docs/rust/phone/settings.md`).
- `/health` always answers 200 while the program runs, so one feature that is off does not make the
  container unhealthy. The body says what each feature and each job is doing and `status` is `ok` or
  `degraded`.
- On SIGTERM (what `docker stop` sends) or SIGINT the program waits up to
  `OPENWEBUI_HUB_DRAIN_SECONDS` for live calls and answers. Both ports keep answering during the
  drain, so a live call still reaches its tools, but a new phone call is refused with 503 and OpenAI
  sends it again. Compose gives it `stop_grace_period: 60s`.

What still stops everything: the process is killed (out of memory, an image update, a server reboot,
a change of any setting, which makes the container again); an abort inside the process (a panic during
a panic, a stack overflow, a failed memory allocation); a leak in one feature using all the memory; a
feature that blocks the async worker threads; a port that cannot be bound at start (exit code 1). If
the `hub` key is removed, the chats and phone both fail, while the rest runs. Do updates outside
office hours.

Do not run two programs with `OPENWEBUI_CALLS_ENABLED=true` (a laptop and the server).
