# Ask AI: the old chats

How the full page of the [Ask AI panel](index.md) lists and opens a person's old chats with an agent in Agno.

Agno keeps each chat as a session of the person, named by its thread. On the full page, `hub_erp.ask_ai.api.chats`
lists the person's last 30 with the agent, and `hub_erp.ask_ai.api.chat` gives one chat's questions and answers, which
the chat's agent hands CopilotKit as AG-UI's `MESSAGES_SNAPSHOT` when CopilotKit connects to an old thread. Both make the
route's checks above, then sign a person note with no thread and the one scope `sessions:read`, and read Agno through
`AgnoChats` (`external_api/agno/client.py`).

The Hub's AgentOS has Agno's user isolation off, so a note may read any session. The ERP keeps people apart: each read
asks Agno for the person's own sessions with that agent (`user_id`, `component_id`), and `AgnoChats` drops any answer
that names another person or agent. The browser never names the person.

Agno stores each question with the page reference (`<additional context>`, see [the page reference](page-context.md)) added
to its end. `AgnoChats` takes that block out of every chat's title and of every question it hands on, so the person sees the
question as they asked it. The agent still gets the reference.
