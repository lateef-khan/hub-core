"""The company's ERP methods, called through the ERP's MCP tool `call_method`, as an agent calls them.

The router signs in as its own entry of agents.json: the `erp_tools` toolkit its import made sends the entry's key, and
the run note of the request the call serves. Each method needs a right of the entry's ERP user, so the router reads
only what its methods give. The tool takes `method` and `args` (docs/erp-app/tracking/agents.md), and the framework
puts the method's return in `message`.
"""

import json
from typing import Any

from hub_agno.agent_key_tools import AgentKeyTools
from hub_agno.intent.types.method_error import MethodError
from hub_agno.mcp_call import call_tool, mcp_client
from hub_agno.types.call_error import CallError

TOOL = "call_method"
SECONDS = 8.0
ERROR_CHARACTERS = 200


class ErpMethods:
	def __init__(self, erp: AgentKeyTools, seconds: float = SECONDS) -> None:
		self.erp = erp
		self.seconds = seconds

	async def __call__(self, method: str, args: dict[str, Any]) -> dict[str, Any]:
		"""Return the method's answer, a JSON object; raise MethodError for anything else."""
		try:
			async with mcp_client(self.erp.url, self.erp.authorization(), self.seconds) as client:
				text = await call_tool(client, TOOL, {"method": method, "args": args})
		except CallError as error:
			raise MethodError(f"{method}: {str(error)[:ERROR_CHARACTERS]}") from None
		except Exception as error:
			raise MethodError(f"{method}: the ERP could not be reached ({type(error).__name__})") from None

		try:
			answer = json.loads(text)
		except ValueError:
			raise MethodError(f"{method} did not answer JSON") from None

		answer = answer.get("message", answer) if isinstance(answer, dict) else answer

		if not isinstance(answer, dict):
			raise MethodError(f"{method} did not answer a JSON object")

		return answer
