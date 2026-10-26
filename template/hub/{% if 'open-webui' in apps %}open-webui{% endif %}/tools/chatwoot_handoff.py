"""
title: Chatwoot handoff
description: The web chat agent's handoff tools. They post back to the web chat feature of the hub program (hub-agents).
"""
import asyncio

import aiohttp
from pydantic import BaseModel, Field


class Tools:
    class Valves(BaseModel):
        url: str = Field(
            default="http://hub-agents:8801/webchat/tool",
            description="Where the web chat feature answers tool calls (the hub program's private port)",
        )

    def __init__(self):
        self.valves = self.Valves()

    async def _post(self, name: str, chat_id: str, args: dict):
        if not self.valves.url:
            return "The web chat program's address is not set in this tool's valves."
        # A failed call answers a short text, so the model can tell the visitor instead of the chat stopping.
        try:
            async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=30)) as session:
                async with session.post(
                    self.valves.url, json={"chat_id": chat_id, "name": name, "args": args}
                ) as response:
                    if response.status != 200:
                        return f"The web chat program could not run {name} (HTTP {response.status})."
                    return (await response.json())["result"]
        except (aiohttp.ClientError, asyncio.TimeoutError, ValueError, KeyError, TypeError) as error:
            return f"The web chat program could not run {name} ({type(error).__name__})."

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
