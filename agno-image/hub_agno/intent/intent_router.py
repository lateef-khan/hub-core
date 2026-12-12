"""Build a company's intent router from its folder: the one call a company's module makes.

The folder is the module's own package in the company's ERP app (`Path(__file__).parent`), which the ERP's build
copies into the image. The models come from the company's model image, at /srv/agno/models/<name>/.
"""

from pathlib import Path

from agno.workflow import Workflow

from hub_agno.intent.check import problems
from hub_agno.intent.company_agent import CompanyAgent
from hub_agno.intent.erp_methods import TOOL, ErpMethods
from hub_agno.intent.notes import LlmNote
from hub_agno.intent.prefetch import Prefetch
from hub_agno.intent.router import IntentRouter
from hub_agno.intent.types.folder_problems import FolderProblems
from hub_agno.intent.types.router_folder import RouterFolder
from hub_agno.intent.types.router_models import RouterModels
from hub_agno.intent.types.router_parts import RouterParts
from hub_agno.model import company_model
from hub_agno.tools.erp import erp_tools

MODELS = Path("/srv/agno/models")


def intent_router(name: str, folder: Path, models: Path | None = None) -> Workflow:
	"""Return the company's intent router, the workflow `name` of its hub_erp_agents entry. A folder or models that
	fail the check stop the import and name each problem, so the company's build and the AgentOS's start fail, not a
	live call.

	Its ERP calls sign in as the entry `name` (ERPNEXT_AGENT_AUTH_<NAME>) and its LLM is the company's model.
	"""
	try:
		read = RouterFolder.read(folder)
		loaded = RouterModels.load(models or MODELS / name)
		found = problems(read, loaded)
	except FolderProblems as error:
		found = error.problems

	if found:
		raise SystemExit(
			f"The intent router {name!r} ({folder}) does not pass its check:\n- " + "\n- ".join(found)
		)

	model = company_model()
	call = ErpMethods(erp_tools([TOOL]))
	agent = CompanyAgent(read, model, call, None)
	parts = RouterParts(
		config=read.config,
		classify=loaded.intent,
		templates=read.templates,
		facts=read.facts,
		call_method=call,
		agent=agent,
		note=LlmNote(model),
		prefetch=Prefetch(),
		yes_no=loaded.yes_no,
	)
	agent.workflow = IntentRouter(parts).workflow(name)

	return agent.workflow
