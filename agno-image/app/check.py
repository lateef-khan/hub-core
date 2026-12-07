"""`python -m app.check`: import the company's agents and build the AgentOS app, with no database, no ERP key and
no network. A bad import, a bad argument or a broken Hub Core rule fails it, so `just agno check` finds it before a
deploy, also after an Agno bump.
"""

from app.company_agents import AGENTS_DIR, build_agent_os, load

company = load(AGENTS_DIR)
build_agent_os(company, db=None).get_app()
print(
	f"The AgentOS builds with {len(company.agents)} agents, {len(company.teams)} teams, {len(company.workflows)} workflows."
)
