# Fallback models for one agent

Open WebUI v0.13.0 cannot run an agent on another base model for one request, and it does not retry a
failed provider call. `fallback_models:` is the way around it: setup makes one hidden copy of the agent
for each listed model. The copy has the same prompt, tools, filters, skills, pinned parts, groups,
terminal and chat length, and the effort in the form of that model's connection; only the base model
differs. Its id is `<agent model id>-fallback-<model id>` (the model id in lower case, with any character
Open WebUI does not take in an id turned into `-`), for example `phone-fallback-gpt-6-sol`; its name is
`<name> (fallback <model id>)`. The copies use the agent's own tool connections, and each fallback model
is hidden and readable by every group like any other base model.

A copy whose model leaves the list is removed at the next run; setup finds the copies by the prefix
`<agent model id>-fallback-`. A model that is blank, the agent's own base model, or gives the same copy
id as another entry (`OpenAI/GPT-5` and `openai:gpt-5`, say) stops the program with a message. The phone reads the same list from `OPENWEBUI_PHONE_FALLBACK_MODELS` (comma
separated, blank means none) and asks the copies in that order after its own model fails.
