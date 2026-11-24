"""
title: Doc router
description: Picks the docs a message needs before the model starts, and has Open WebUI load them (skill_ids). One Decisions call on a user turn of an agent that has `serves:` in agents.yaml, with one yes-or-no question per doc whose tools the agent has and that the chat has not loaded yet. When the call fails or takes longer than its limit (2 seconds on a chat's first message, 1 after), it sets nothing and the model reads docs itself with view_skill. When Open WebUI loads it, it loads the agents' tool names and opens the connection to the decision model.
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


def well_formed(head: dict) -> bool:
    """Whether the keys the router reads hold what it needs: `tools:`, `tools_any:` and `needs:` are
    lists of names, and `parent:` is a name."""

    def names(value) -> bool:
        return value is None or (isinstance(value, list) and all(isinstance(v, str) for v in value))

    parent = head.get("parent")
    return all(names(head.get(key)) for key in ("tools", "tools_any", "needs")) and (
        parent is None or isinstance(parent, str)
    )


def usable(head: dict, tools: set[str]) -> bool:
    """Whether an agent with these tools may use a doc: it has every tool in the doc's `tools:`, and
    at least one in its `tools_any:` when the doc has that key. A head with neither key is not usable."""
    needed, any_of = head.get("tools"), head.get("tools_any")
    if not isinstance(needed, list) and not isinstance(any_of, list):
        return False
    return set(needed or []) <= tools and (not isinstance(any_of, list) or bool(set(any_of) & tools))


def is_first_message(messages: list) -> bool:
    """Whether the newest user message is the chat's first one. The phone's warm-up does not count."""
    users = [
        m
        for m in messages
        if isinstance(m, dict) and m.get("role") == "user" and text_of(m).strip() != WARM_UP
    ]
    return len(users) <= 1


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
            try:
                head = head_of(content)
            except yaml.YAMLError:
                head = None
            if head is None or not well_formed(head):
                log.warning("doc router: %s skipped, its head is not what the router reads", doc_id)
                continue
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
    the function list setup gives each of the agent's MCP connections. Once an agent's names are
    saved, a turn never waits for them: names older than a few minutes (only setup changes them)
    are used once more while a fresh look-up runs in the background."""

    def __init__(self, seconds: float = 300.0, look_up=None):
        self._seconds = seconds
        self._look_up = look_up or _look_up_tool_names
        self._names: dict[str, tuple[float, set[str]]] = {}
        self._refreshing: dict[str, asyncio.Task] = {}

    async def names_for(self, model: dict) -> set[str]:
        model_id = model.get("id", "")
        saved = self._names.get(model_id)
        if saved is None:
            return await self._fetch(model_id, model)

        if time.monotonic() - saved[0] >= self._seconds and model_id not in self._refreshing:
            task = asyncio.get_running_loop().create_task(self._refresh(model_id, model))
            self._refreshing[model_id] = task
            task.add_done_callback(lambda _: self._refreshing.pop(model_id, None))
        return saved[1]

    async def _fetch(self, model_id: str, model: dict) -> set[str]:
        names = await self._look_up(((model.get("info") or {}).get("meta") or {}).get("toolIds") or [])
        self._names[model_id] = (time.monotonic(), names)
        return names

    async def _refresh(self, model_id: str, model: dict) -> None:
        # Runs in the background, so nothing else sees its error. The old names stay until one works.
        try:
            await self._fetch(model_id, model)
        except Exception as error:
            log.warning("doc router: %s tool names not loaded (%s)", model_id, type(error).__name__)


async def _look_up_tool_names(tool_ids: list[str]) -> set[str]:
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
            names |= {spec.get("name") for spec in (tool.specs if tool else None) or [] if spec.get("name")}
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


class OpenWebUIModels:
    """The models of the agents the router routes: the ones whose meta holds `serves`, as Open WebUI
    hands a model to a filter (`id`, and `info.meta` with `toolIds`)."""

    async def routed(self) -> list[dict]:
        from open_webui.models.models import Models

        out = []
        for record in await Models.get_all_models():
            meta = record.meta.model_dump() if record.meta else {}
            if isinstance(meta.get("serves"), str) and meta["serves"].strip():
                out.append({"id": record.id, "info": {"meta": meta}})
        return out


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

    async def connect(self, connection: Connection) -> None:
        """Opens the connection the Decisions call uses, with a free `GET <provider>/models` through
        LiteLLM's own client for the provider, so the call finds it open. Any answer will do; a call
        is paid only when it asks a question. The client keeps an idle connection for 15 seconds
        (LiteLLM's AIOHTTP_KEEPALIVE_TIMEOUT)."""
        if litellm is None:
            return

        from litellm.decisions.call import get_decisions_provider_config
        from litellm.llms.custom_httpx.http_handler import get_async_httpx_client

        model, provider, key, base = litellm.get_llm_provider(
            model=connection.model, api_base=connection.api_base, api_key=connection.key
        )
        config = get_decisions_provider_config(model, provider)
        api_base, api_key = config.resolve_connection(base or connection.api_base, key or connection.key)
        if not api_base:
            return

        client = get_async_httpx_client(llm_provider=litellm.LlmProviders(provider))
        headers = {"Authorization": f"Bearer {api_key}"} if api_key else {}
        await client.get(f"{api_base.rstrip('/')}/models", headers=headers)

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
        # Open WebUI v0.13.3 sorts filters by this (backend/open_webui/utils/filter.py,
        # resolve_filter_pipeline.get_priority). It builds Valves(**(saved valves or {})), so with no
        # saved valves this default -1 sorts the router before the filters at 0.
        priority: int = Field(
            default=-1, description="Runs before the other Filters, so it routes on the person's own words"
        )
        seconds: float = Field(
            default=1.0, description="How long routing may take; after that it sets nothing for this turn"
        )
        first_seconds: float = Field(
            default=2.0,
            description="How long routing may take on a chat's first message, when the most docs are needed",
        )
        threshold: float = Field(
            default=0.5, description="A doc whose probability is at least this is loaded"
        )

    def __init__(self, docs=None, decisions=None, tools=None, environ=None, models=None):
        self.valves = self.Valves()
        # Where the docs, the agents' tools and models, the decisions and the settings come from. Tests
        # hand in fakes.
        self._docs = docs or OpenWebUIDocs()
        self._tools = tools or OpenWebUITools()
        self._models = models or OpenWebUIModels()
        self._decisions = decisions or LiteLLMDecisions()
        self._environ = os.environ if environ is None else environ
        # Open WebUI makes the filter when it loads this file (at start, or at the first model list or
        # chat), inside its event loop: warm up then, so a chat's first turn finds things ready.
        try:
            self._warming = asyncio.get_running_loop().create_task(self.warm())
        except RuntimeError:
            self._warming = None

    async def warm(self) -> None:
        """Loads the tool names of every agent with `serves`, and opens the connection to the decision
        model. It asks no question, so it costs nothing. A failure is logged and changes nothing."""
        connection = Connection.from_env(self._environ)
        if not connection.key:
            return

        started = time.perf_counter()
        try:
            models = await self._models.routed()
            for model in models:
                await self._tools.names_for(model)
            await self._decisions.connect(connection)
        except Exception as error:
            log.warning("doc router: warm-up failed (%s)", type(error).__name__)
            return
        log.info("doc router: warmed %d agents in %.2fs", len(models), time.perf_counter() - started)

    async def inlet(self, body: dict, __user__: dict | None = None, __model__: dict | None = None) -> dict:
        # An inlet that raises fails the whole turn. Without a pick the model reads docs itself.
        model = __model__ or {}
        started = time.perf_counter()
        messages = body.get("messages")
        first = isinstance(messages, list) and is_first_message(messages)
        try:
            chosen = await asyncio.wait_for(
                self._route(body, (__user__ or {}).get("id"), model),
                self.valves.first_seconds if first else self.valves.seconds,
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
