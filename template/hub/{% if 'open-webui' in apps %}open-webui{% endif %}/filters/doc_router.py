"""
title: Doc router
description: Picks the docs a message needs before the model starts, and has Open WebUI load them (skill_ids). One Decisions call on a user turn of an agent that has `serves:` in agents.yaml, with one yes-or-no question per doc whose tools the agent has and that the chat has not loaded yet. When the call fails or takes longer than its limit, it sets nothing and the model reads docs itself with view_skill.
requirements: litellm==1.110.3
"""

import asyncio
import json
import logging
import os
import time
from dataclasses import dataclass

import yaml
from pydantic import BaseModel, Field

try:
    import litellm
except ImportError:
    # Open WebUI installs LiteLLM from `requirements:` above before it loads this file. The doc check
    # (hub/open-webui/docs_check.py) loads this file only for its head rules, without LiteLLM.
    litellm = None

log = logging.getLogger(__name__)

# What Hub Core's phone program sends at call start (docs/rust/phone.md). No caller has spoken yet,
# so there is nothing to route.
WARM_UP = "Warm-up: the call has started."
# What the id of a pinned doc starts with (docs/open-webui/doc-heads.md). A pinned doc is in the
# agent's prompt already, so the router never asks about one.
PINNED = "core-"


@dataclass(frozen=True)
class Connection:
    """Where the Decisions call goes: a LiteLLM model name, an endpoint (blank: the provider's own) and
    a key. compose.yaml sets them from the company's secrets file."""

    model: str
    api_base: str | None
    key: str | None

    @classmethod
    def from_env(cls, environ) -> "Connection":
        return cls(
            model=environ.get("DOC_ROUTER_MODEL") or "openai/gpt-6-luna",
            api_base=environ.get("DOC_ROUTER_API_BASE") or None,
            key=environ.get("DOC_ROUTER_API_KEY") or None,
        )


def text_of(message: dict) -> str:
    content = message.get("content")
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return " ".join(
            part.get("text", "") for part in content if isinstance(part, dict) and part.get("type") == "text"
        )
    return ""


def head_of(content: str) -> dict:
    """The YAML head of a doc (between its first two `---` lines); empty when it has none."""
    if not content.startswith("---\n"):
        return {}
    end = content.find("\n---", 3)
    if end < 0:
        return {}
    head = yaml.safe_load(content[4:end])
    return head if isinstance(head, dict) else {}


def usable(head: dict, tools: set[str]) -> bool:
    """Whether an agent with these tools may use a doc: it has every tool in the doc's `tools:`, and
    at least one in its `tools_any:` when the doc has that key. A head with neither key is not usable."""
    needed, any_of = head.get("tools"), head.get("tools_any")
    if not isinstance(needed, list) and not isinstance(any_of, list):
        return False
    return set(needed or []) <= tools and (not isinstance(any_of, list) or bool(set(any_of) & tools))


def loaded_docs(messages: list) -> set[str]:
    """The docs a `view_skill` call of this chat has loaded: the call has an answer in the messages.
    Open WebUI does not load one of these again (preload_skills, v0.13.3), so the router does not ask
    about it."""
    answered = {
        message.get("tool_call_id")
        for message in messages
        if isinstance(message, dict) and message.get("role") == "tool"
    }
    loaded = set()
    for message in messages:
        if not isinstance(message, dict):
            continue
        for call in message.get("tool_calls") or []:
            function = (call or {}).get("function") or {}
            if function.get("name") != "view_skill" or call.get("id") not in answered:
                continue
            try:
                arguments = json.loads(function.get("arguments") or "{}")
            except ValueError:
                continue
            if isinstance(arguments, dict) and isinstance(arguments.get("id"), str):
                loaded.add(arguments["id"])
    return loaded


class Tree:
    """The docs one agent may use (`usable`). A doc with `tools: []` is for every agent; a skill with
    neither `tools:` nor `tools_any:` in its head (such as one of Hub Core's) is not in the tree, and
    the model reads it itself. Neither is a pinned doc, which is always in the prompt."""

    def __init__(self, docs: list[tuple[str, str]], tools: set[str]):
        self.docs = {}
        for doc_id, content in docs:
            if doc_id.startswith(PINNED):
                continue
            head = head_of(content)
            if usable(head, tools):
                self.docs[doc_id] = {
                    "description": " ".join(str(head.get("description") or "").split()),
                    "parent": head.get("parent"),
                    "needs": list(head.get("needs") or []),
                }

    def candidates(self) -> dict[str, str]:
        """Each doc the router may ask about, with its description. A folder's own doc (one that is
        another doc's parent) is not asked about: it loads with any doc under it."""
        parents = {doc["parent"] for doc in self.docs.values()}
        return {doc_id: doc["description"] for doc_id, doc in self.docs.items() if doc_id not in parents}

    def with_what_they_need(self, chosen: list[str]) -> list[str]:
        """The chosen docs, their parents, and the docs they need, each only if this agent may use it."""
        out, todo = set(), list(chosen)
        while todo:
            doc_id = todo.pop()
            if doc_id in out or doc_id not in self.docs:
                continue
            out.add(doc_id)
            doc = self.docs[doc_id]
            todo += ([doc["parent"]] if doc["parent"] else []) + doc["needs"]
        return sorted(out)


class OpenWebUITools:
    """The function names of an agent's tools, as Open WebUI holds them: a Python tool's specs, and
    the function list setup gives each of the agent's MCP connections. Kept for a few minutes, since
    only setup changes them."""

    def __init__(self, seconds: float = 300.0):
        self._seconds = seconds
        self._names: dict[str, tuple[float, set[str]]] = {}

    async def names_for(self, model: dict) -> set[str]:
        model_id = model.get("id", "")
        saved = self._names.get(model_id)
        if saved and time.monotonic() - saved[0] < self._seconds:
            return saved[1]

        names = await self._look_up(((model.get("info") or {}).get("meta") or {}).get("toolIds") or [])
        self._names[model_id] = (time.monotonic(), names)
        return names

    @staticmethod
    async def _look_up(tool_ids: list[str]) -> set[str]:
        from open_webui.models.config import Config
        from open_webui.models.tools import Tools

        names = set()
        connections = None
        for tool_id in tool_ids:
            if tool_id.startswith("server:mcp:"):
                if connections is None:
                    connections = await Config.get("tool_server.connections", []) or []
                names |= _mcp_names(connections, tool_id[len("server:mcp:") :])
            else:
                tool = await Tools.get_tool_by_id(tool_id)
                names |= {
                    spec.get("name") for spec in (tool.specs if tool else None) or [] if spec.get("name")
                }
        return names


def _mcp_names(connections: list[dict], server_id: str) -> set[str]:
    """The functions setup lets this MCP connection offer."""
    for connection in connections:
        if connection.get("type") == "mcp" and (connection.get("info") or {}).get("id") == server_id:
            allowed = (connection.get("config") or {}).get("function_name_filter_list") or []
            if isinstance(allowed, str):
                allowed = allowed.split(",")
            return {name.strip() for name in allowed if name.strip()}
    return set()


class OpenWebUIDocs:
    """The docs a person may read, as Open WebUI holds them: Open WebUI's own group check."""

    async def docs_for(self, user_id: str) -> list[tuple[str, str]]:
        from open_webui.models.skills import Skills

        return [
            (skill.id, skill.content or "")
            for skill in await Skills.get_skills(user_id=user_id)
            if skill.is_active
        ]


class LiteLLMDecisions:
    """One Decisions call in OpenAI's request shape, sent through LiteLLM, which takes it to the
    provider the model names: one predicate per doc, each answered with a probability."""

    def __init__(self, adecisions=None):
        self._adecisions = adecisions or (litellm.adecisions if litellm else None)

    async def decide(self, text: str, docs: dict[str, str], connection: Connection) -> dict[str, float]:
        if self._adecisions is None:
            raise RuntimeError("LiteLLM is not installed")

        answer = await self._adecisions(
            model=connection.model,
            input=text,
            questions=[
                {
                    "type": "predicate",
                    "name": doc_id,
                    "instructions": "To answer the person's message correctly, the assistant must follow "
                    f"this guidance doc. Doc: {description}",
                }
                for doc_id, description in docs.items()
            ],
            api_key=connection.key,
            api_base=connection.api_base,
        )
        return {
            item.name: float(item.probability or 0.0)
            for item in getattr(answer, "answers", None) or ()
            if getattr(item, "type", None) == "predicate" and getattr(item, "name", None) in docs
        }


class Filter:
    class Valves(BaseModel):
        priority: int = Field(
            default=-1, description="Runs before the other Filters, so it routes on the person's own words"
        )
        seconds: float = Field(
            default=1.0, description="How long routing may take; after that it sets nothing for this turn"
        )
        threshold: float = Field(
            default=0.5, description="A doc whose probability is at least this is loaded"
        )

    def __init__(self, docs=None, decisions=None, tools=None, environ=None):
        self.valves = self.Valves()
        # Where the docs, the agents' tools, the decisions and the settings come from. Tests hand in fakes.
        self._docs = docs or OpenWebUIDocs()
        self._tools = tools or OpenWebUITools()
        self._decisions = decisions or LiteLLMDecisions()
        self._environ = os.environ if environ is None else environ

    async def inlet(self, body: dict, __user__: dict | None = None, __model__: dict | None = None) -> dict:
        # An inlet that raises fails the whole turn. Without a pick the model reads docs itself.
        model = __model__ or {}
        started = time.perf_counter()
        try:
            chosen = await asyncio.wait_for(
                self._route(body, (__user__ or {}).get("id"), model),
                self.valves.seconds,
            )
        except Exception as error:
            log.warning("doc router: %s no pick (%s)", model.get("id"), type(error).__name__)
            return body

        if chosen is None:
            return body

        if chosen:
            body["skill_ids"] = sorted(set(body.get("skill_ids") or []) | set(chosen))
        log.info("doc router: %s %s in %.2fs", model.get("id"), chosen, time.perf_counter() - started)
        return body

    async def _route(self, body: dict, user_id: str | None, model: dict) -> list[str] | None:
        """The docs to load, or None when this turn is not routed (no call is made)."""
        serves = ((model.get("info") or {}).get("meta") or {}).get("serves")
        connection = Connection.from_env(self._environ)
        messages = body.get("messages")
        if not isinstance(serves, str) or not serves.strip() or not connection.key:
            return None
        if not user_id or not isinstance(messages, list):
            return None

        last = next((m for m in reversed(messages) if isinstance(m, dict) and m.get("role") == "user"), None)
        text = text_of(last).strip() if last else ""
        if not text or text == WARM_UP:
            return None

        tree = Tree(await self._docs.docs_for(user_id), await self._tools.names_for(model))
        loaded = loaded_docs(messages)
        candidates = {doc_id: text for doc_id, text in tree.candidates().items() if doc_id not in loaded}
        if not candidates:
            return []

        question = f"The assistant serves {serves.strip()}.\nThe person's message: {text}"
        probabilities = await self._decisions.decide(question, candidates, connection)
        chosen = [doc_id for doc_id, p in probabilities.items() if p >= self.valves.threshold]
        return tree.with_what_they_need(chosen)
