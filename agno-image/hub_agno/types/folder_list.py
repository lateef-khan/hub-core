from pydantic import BaseModel

from hub_agno.types.folder import Folder


class FolderList(BaseModel):
	"""The mail server's answer to `list-shared-mailbox-folders`."""

	value: list[Folder]
