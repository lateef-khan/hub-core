"""The company's Agno agents. Hub Core's AgentOS imports this package and serves the agents, teams and
workflows of the lists below. hub/README.md, "Agno", says how to write one.

One agent per file, in plain Agno code (https://docs.agno.com/agents/building-agents), for example
agents/mail_drafter.py:

    from agno.agent import Agent
    from hub_agno import company_model, erp_tools

    mail_drafter = Agent(
        id="mail-drafter",
        name="Mail drafter",
        model=company_model(),
        instructions="Draft a reply to the customer's mail. Read their orders first.",
        tools=[erp_tools(["list_documents", "get_document"])],
    )

Then list it here: `from agents.mail_drafter import mail_drafter` and `AGENTS = [mail_drafter]`.
A tool of the company's own goes in agents/tools/, next to Hub Core's built-in ones in hub_agno.
"""

AGENTS = []
TEAMS = []
WORKFLOWS = []
