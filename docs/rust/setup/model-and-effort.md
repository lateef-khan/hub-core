# A model and a reasoning effort for one agent

Every agent is built on the top-level `base_model`, unless it names its own `base_model:`. A company
can run its administrators' agent on a stronger model and leave the others on the cheaper one. Setup
makes the record of every model an agent is built on hidden and readable by every group, the way it
does for the top-level one, and builds each agent's model on its own.

`effort:` is `low`, `medium` or `high`; any other word stops the program with a message that names
the three. It is how much the model reasons before it answers: a phone agent on `low` answers faster.
A provider takes the effort in one form for each API, so setup writes the form of the AI connection
the agent's base model is served by (admin settings, AI connections, the connection's API type):

| The connection's API type | What setup writes in the model's params | What the provider gets |
|---|---|---|
| Chat completions | `reasoning_effort: low` | `"reasoning_effort": "low"` |
| Responses | `custom_params: {reasoning: {effort: low}}` | `"reasoning": {"effort": "low"}` |

The form follows the connection, not the model's name, so two agents on two connections each get
their own. A Responses connection refuses `reasoning_effort` (OpenAI: "In the Responses API, this
parameter has moved to 'reasoning.effort'"), and Open WebUI v0.13.0 puts a model's `custom_params`
into the request as they are (`utils/payload.py`, `apply_model_params_to_body_openai`). Setup reads the
connections and the model list from Open WebUI. If it cannot tell which connection a base model uses,
the agent's effort is left as saved and the item is reported as failed.

Without `effort:` the agent's model carries neither form, so the provider's own default applies, and
an effort that setup set earlier is taken away at the next run. The same run takes away the form
of the other API type, so a model that an older setup gave `reasoning_effort` on a Responses connection
is fixed by running setup again.
Setup owns these two places (`reasoning_effort` and `custom_params.reasoning.effort`); every other
param a person set by hand in Open WebUI stays, and so does the rest of `custom_params`. Both keys are
kept in `agents.yaml`, so a new Open WebUI server gets them at its first `just open-webui setup`.
