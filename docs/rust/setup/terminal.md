# The Hub terminal

An agent with `terminal: true` opens the Hub terminal in its chats: Open Terminal in one container
(`terminal-image/README.md`), where the agent runs Python to make Excel files and charts. Setup makes
one connection in Open WebUI's terminal settings, `hub-terminal`, and sets `meta.terminalId` of each
such agent's model to it. The connection is readable by the groups of the agents that have the
terminal and by no one else, so a person outside those groups does not see the terminal in the chat or
reach it through Open WebUI, and the rules for using it live in the terminal (its `AGENTS.md`), not in
the agents' prompts. The recipes for Excel files and charts are Hub Core's skill `excel-and-charts`: the agent
with `terminal: true` lists it under `skills`. With no agent that has `terminal: true`, setup removes the
connection and the agents' terminal; another terminal connection, or a terminal a person chose for a
model by hand, is kept. Start the terminal before setup (`just open-webui up`): Open WebUI reads the
terminal's API description when it saves the connection.
