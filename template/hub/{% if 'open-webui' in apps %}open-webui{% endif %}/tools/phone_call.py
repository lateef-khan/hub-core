"""
title: Phone call
description: The phone agent's call tools. They post back to the phone feature of the hub program (hub-agents).
"""
import asyncio

import aiohttp
from pydantic import BaseModel, Field


class Tools:
    class Valves(BaseModel):
        url: str = Field(
            default="http://hub-agents:8801/phone/tool",
            description="Where the phone feature answers tool calls (the hub program's private port)",
        )

    def __init__(self):
        self.valves = self.Valves()

    async def _post(self, name: str, chat_id: str, args: dict) -> str:
        if not self.valves.url:
            return "The phone program's address is not set in this tool's valves."
        # A failed call answers a short text, so the model can tell the caller instead of the call stopping.
        try:
            async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=30)) as session:
                async with session.post(
                    self.valves.url, json={"chat_id": chat_id, "name": name, "args": args}
                ) as response:
                    if response.status != 200:
                        return f"The phone program could not run {name} (HTTP {response.status})."
                    return (await response.json())["result"]
        except (aiohttp.ClientError, asyncio.TimeoutError, ValueError, KeyError, TypeError) as error:
            return f"The phone program could not run {name} ({type(error).__name__})."

    async def business_hours(self, __chat_id__: str = "") -> str:
        """
        Whether the office is open now, today's hours, and when it next opens, in the office's own time zone.
        """
        return await self._post("business_hours", __chat_id__, {})

    async def transfer_to_staff(self, extension: str, summary: str, __chat_id__: str = "") -> str:
        """
        Put the caller through to a person on the team, on this phone call. Call it when the caller asks for a person, or when two tries have not helped. Check the clock first and put the caller through only when the team is open. The extension is the internal extension of the department, exactly as your documents write it; an outside phone number is refused. The call is put through right after your answer. It answers one sentence: say it.
        :param extension: The internal extension to put the caller through to, such as 1101.
        :param summary: A summary of the call for the person who picks up.
        """
        return await self._post("transfer_to_staff", __chat_id__, {"extension": extension, "summary": summary})

    async def end_call(self, __chat_id__: str = "") -> str:
        """
        End the phone call. Call it when the caller says goodbye or asks to hang up, and when the call is done. The line drops right after the caller hears your answer, so make your answer one short goodbye.
        """
        return await self._post("end_call", __chat_id__, {})
