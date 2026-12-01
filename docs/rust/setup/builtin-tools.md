# Open WebUI's built-in tools

Open WebUI v0.13.0 gives every model its own tools unless the model's `meta.builtinTools` switches
them off (a switch it does not find is on). One of them, `ask_user`, asks the person in the browser a
multiple-choice question and waits up to 120 seconds for a click. A phone call and a chat the program
asks have no browser, so a turn that reached it stalled until the wait ran out.

An agent that sets `builtin_tools` in `agents.yaml` keeps on only the tools it lists, and setup
switches every other one off. An agent without the key keeps Open WebUI's defaults, untouched. Set the
key on an agent nobody sits at a screen for (the phone and guest agents):

```yaml
agents:
  phone:
    builtin_tools: []                   # none: `user_input` and the rest are off
  staff:
    builtin_tools: [time, web_search]   # only these two are on
```

The names are `automations`, `calendar`, `channels`, `chats`, `code_interpreter`, `image_generation`,
`knowledge`, `memory`, `notes`, `notifications`, `subagents`, `tasks`, `time`, `tools` (Tool
Creation), `user_input` and `web_search`; any other name makes `agents.yaml` refuse. The skills tool follows `skills` ([above](skills.md)). The
tools that read uploaded files are left as they are, because setup turns uploads on for every agent. A
switch of an agent that sets the key and was changed by hand in Open WebUI is put back at the next run;
an agent without the key is never changed.
