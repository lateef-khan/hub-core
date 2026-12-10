"""Hub Core's kit for a company's Agno agents: the company's model, a fake of it for tests, and Hub Core's built-in
tools in tools/.

Everything else in an agent file is plain Agno (https://docs.agno.com/). An agent file never names an address or a
key, so a key can only go to its own service. An import reads no key. Read agno-image/README.md.
"""

from hub_agno.agent_key_tools import RUN_NOTE, RUN_NOTE_HEADER, AgentKeyTools
from hub_agno.fake_model import fake_model
from hub_agno.mcp_call import call_tool, mcp_client
from hub_agno.model import company_model, required_setting
from hub_agno.tools.erp import ERP_KEY_NAME, ERP_MCP_URL, erp_tools
from hub_agno.tools.outlook_mail import (
	MAIL_KEY_NAME,
	MAIL_MCP_URL,
	Mail,
	Mailbox,
	find_folder,
	folder_id,
	get_categories,
	move_message,
	outlook_mail_tools,
	set_categories,
)
from hub_agno.types.call_error import CallError
from hub_agno.types.graph_item import GraphItem

__all__ = [
	"ERP_KEY_NAME",
	"ERP_MCP_URL",
	"MAIL_KEY_NAME",
	"MAIL_MCP_URL",
	"RUN_NOTE",
	"RUN_NOTE_HEADER",
	"AgentKeyTools",
	"CallError",
	"GraphItem",
	"Mail",
	"Mailbox",
	"call_tool",
	"company_model",
	"erp_tools",
	"fake_model",
	"find_folder",
	"folder_id",
	"get_categories",
	"mcp_client",
	"move_message",
	"outlook_mail_tools",
	"required_setting",
	"set_categories",
]
