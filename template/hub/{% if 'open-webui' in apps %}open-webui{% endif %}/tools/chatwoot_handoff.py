"""
title: Chatwoot handoff
description: The web chat agent's handoff tools. They post back to the web chat program (glue).
"""
import aiohttp
from pydantic import BaseModel, Field


class Tools:
    class Valves(BaseModel):
        url: str = Field(
            default="",
            description="Where the web chat program answers tool calls, such as http://glue:8787/tool",
        )

    def __init__(self):
        self.valves = self.Valves()

    async def _post(self, name: str, chat_id: str, args: dict):
        if not self.valves.url:
            return "The web chat program's address is not set in this tool's valves."
        async with aiohttp.ClientSession() as session:
            async with session.post(self.valves.url, json={"chat_id": chat_id, "name": name, "args": args}) as response:
                return (await response.json())["result"]

    async def business_hours(self, __chat_id__: str = "") -> dict:
        """
        Whether the office is open now, today's hours, and when it next opens, in the office's own time zone.
        """
        return await self._post("business_hours", __chat_id__, {})

    async def list_teams(self, __chat_id__: str = "") -> list:
        """
        The support teams, each with its id and the description you pick a team by.
        """
        return await self._post("list_teams", __chat_id__, {})

    async def list_contact_fields(self, __chat_id__: str = "") -> list:
        """
        The fields a contact record can carry, such as a serial number or an order number, each with its key, type, and description.
        """
        return await self._post("list_contact_fields", __chat_id__, {})

    async def request_human(self, summary: str, team_id: int = 0, contact_fields: dict = {}, __chat_id__: str = "") -> str:
        """
        Hand this chat to a person on the team, who takes it over and replies in this chat. Nobody calls back. Load the `handoff` skill first; it says what to pass. Call it once. It answers one sentence to tell the person.
        :param summary: The summary staff read before they reply.
        :param team_id: The id of the team that fits, from list_teams; 0 for none.
        :param contact_fields: Contact field values the chat already gave, by key from list_contact_fields.
        """
        return await self._post(
            "request_human",
            __chat_id__,
            {"summary": summary, "team_id": team_id, "contact_fields": contact_fields},
        )
