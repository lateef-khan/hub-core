"""
title: Clock
description: Whether a team is open now. The model gives a weekly schedule, and the clock of the hub program (hub-agents) answers from the real time.
"""
import asyncio

import aiohttp
from pydantic import BaseModel, Field


class Tools:
    class Valves(BaseModel):
        url: str = Field(
            default="http://hub-agents:8801/clock/open_now",
            description="Where the clock feature answers (the hub program's private port)",
        )

    def __init__(self):
        self.valves = self.Valves()

    async def open_now(self, time_zone: str, week: dict, closed: list, special: list = []) -> dict | str:
        """
        Whether an office or team is open right now, from its schedule. Call it with the schedule you read in your documents; never work out the time or the day yourself. It answers whether it is open now, the day and time now in that time zone, today's hours (or closed, with the holiday's name), when it opens next, and how many minutes that is when it is later today. If it answers an error, fix the schedule it names and call it again.
        :param time_zone: The IANA time zone name, such as America/Chicago. It follows daylight time by itself.
        :param week: The hours of each weekday that is open, by the keys mon, tue, wed, thu, fri, sat, sun, as "09:00-17:00" in 24 hours. Leave out a weekday that is closed.
        :param closed: Days closed all day, such as holidays: each is a date "2026-11-26" or {"date": "2026-11-26", "name": "Thanksgiving"}. Always give it: copy every holiday your documents list, or [] when they list none.
        :param special: Days with their own hours: each is {"date": "2026-12-31", "hours": "09:00-12:00", "name": "New Year's Eve"}; the name is optional.
        """
        if not self.valves.url:
            return "The clock program's address is not set in this tool's valves."
        body = {"time_zone": time_zone, "week": week, "closed": closed, "special": special}
        # A failed call answers a short text, so the model can say so instead of the chat stopping.
        try:
            async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=30)) as session:
                async with session.post(self.valves.url, json=body) as response:
                    if response.status == 422:
                        return f"The schedule is not valid: {(await response.json())['error']}"
                    if response.status != 200:
                        return f"The clock could not answer (HTTP {response.status})."
                    return await response.json()
        except (aiohttp.ClientError, asyncio.TimeoutError, ValueError, KeyError, TypeError) as error:
            return f"The clock could not answer ({type(error).__name__})."
