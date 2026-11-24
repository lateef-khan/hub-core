"""The doc router filter, through `Filter.inlet` (what Open WebUI calls before a turn) with fake docs,
tools and decisions, and through LiteLLM against a stand-in for the Decisions API on a local port.

The expected request is OpenAI's Decisions shape: `model`, `input`, and one `predicate` question per
doc with a `name` and `instructions`; the answer holds a `probability` per predicate.
"""

import asyncio
import json
import sys
import threading
import types
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from doc_router import Filter, OpenWebUITools

KEY = {"DOC_ROUTER_API_KEY": "k"}


def doc(name, tools, description="A doc.", parent=None, needs=(), tools_any=None):
    head = ["---", f"name: {name}", "description: >-", f"  {description}"]
    if parent:
        head.append(f"parent: {parent}")
    head.append(f"needs: [{', '.join(needs)}]")
    if tools is not None:
        head.append(f"tools: [{', '.join(tools)}]")
    if tools_any is not None:
        head.append(f"tools_any: [{', '.join(tools_any)}]")
    head += ["---", "", "TEXT", ""]
    return name, "\n".join(head)


DOCS = [
    doc("service", ["search"], "Service: one machine."),
    doc("service-parts", ["search_parts"], "Parts: a part number.", parent="service"),
    doc("service-symptom", ["search", "search_parts"], "A fault.", parent="service", needs=["service-parts"]),
    doc("my-unit", ["my_unit"], "My unit: their own machine."),
    doc("records-one-unit", ["get_unit"], "One unit: an owner."),
    doc("company-contact", [], "Contact: the phone number."),
    doc("excel-and-charts", None, "A Hub Core skill, with no tools in its head."),
]
TOOLS = {
    "guest": {"search", "search_parts", "my_unit", "call_method"},
    "dealer": {"search", "search_parts"},
    "staff": {"search", "search_parts", "get_unit"},
    "phone": {"search", "search_parts", "my_unit", "end_call"},
    "mail-drafter": {"search", "search_parts", "my_unit"},
}
SERVES = {
    "guest": "the public, in web chat",
    "dealer": "a dealer, signed in",
    "staff": "staff, signed in",
    "phone": "the public, on a phone call",
}


class Docs:
    def __init__(self, docs=DOCS):
        self.docs = list(docs)

    async def docs_for(self, user_id):
        return self.docs


class Tools:
    """The function names each agent's tools hold, as Open WebUI would give them; records who asked."""

    def __init__(self):
        self.asked = []

    async def names_for(self, model):
        self.asked.append(model["id"])
        return TOOLS[model["id"]]


class Models:
    """The models of the agents with `serves`, as Open WebUI holds them."""

    async def routed(self):
        return [model_of(agent) for agent in SERVES]


class Decide:
    """Answers each doc with the probability given, 0 for the rest; records what it was asked."""

    def __init__(self, probabilities=None, error=None, delay=0.0):
        self.probabilities = probabilities or {}
        self.error, self.delay = error, delay
        self.asked = []
        self.connected = []

    async def connect(self, connection):
        self.connected.append(connection.model)

    async def decide(self, text, docs, connection):
        self.asked.append((text, dict(docs)))
        await asyncio.sleep(self.delay)
        if self.error:
            raise self.error
        return {name: self.probabilities.get(name, 0.0) for name in docs}


def model_of(agent):
    """The model Open WebUI hands a filter: setup saved `serves` in its meta when agents.yaml has it."""
    meta = {"serves": SERVES[agent]} if agent in SERVES else {}
    return {"id": agent, "info": {"meta": meta}}


def router(decide, environ=KEY, docs=None):
    return Filter(docs or Docs(), decisions=decide, tools=Tools(), environ=environ)


def run(filter_, text, model="guest", body=None, history=()):
    body = body or {}
    body["messages"] = [*history, {"role": "user", "content": text}]
    return asyncio.run(filter_.inlet(body, {"id": "user-1"}, model_of(model)))


def viewed(*doc_ids):
    """Earlier turns in which a view_skill call loaded each doc, as Open WebUI hands the messages to an
    inlet (OpenAI tool calls, each with its tool answer)."""
    messages = []
    for n, doc_id in enumerate(doc_ids):
        call = {"id": f"fc{n}", "function": {"name": "view_skill", "arguments": json.dumps({"id": doc_id})}}
        messages += [
            {"role": "assistant", "content": "", "tool_calls": [call]},
            {"role": "tool", "tool_call_id": f"fc{n}", "content": "<skill>TEXT</skill>"},
        ]
    return messages


def test_the_docs_the_message_needs_are_loaded():
    decide = Decide({"my-unit": 0.9, "service-parts": 0.2})

    body = run(router(decide), "is my treadmill still in warranty")

    assert body["skill_ids"] == ["my-unit"]


def test_only_docs_whose_tools_the_agent_has_are_asked_about():
    decide = Decide()

    run(router(decide), "who owns this machine", model="guest")

    assert sorted(decide.asked[0][1]) == ["company-contact", "my-unit", "service-parts", "service-symptom"]


def test_a_doc_with_tools_any_is_asked_about_only_for_an_agent_with_one_of_them():
    docs = Docs(
        [
            *DOCS,
            doc("invoices", None, "Invoices.", tools_any=["get_unit", "my_unit"]),
            doc("unit-parts", ["search_parts"], "Unit parts.", tools_any=["get_unit"]),
        ]
    )

    asked = {}
    for model in ("guest", "dealer", "staff"):
        decide = Decide()
        run(router(decide, docs=docs), "where is my invoice", model=model)
        asked[model] = {doc_id for doc_id in decide.asked[0][1] if doc_id in ("invoices", "unit-parts")}

    assert asked == {"guest": {"invoices"}, "dealer": set(), "staff": {"invoices", "unit-parts"}}


def test_a_pinned_core_doc_is_never_asked_about():
    decide = Decide({"core-defaults": 0.9})
    docs = Docs([*DOCS, doc("core-defaults", [], "What every agent is. Pinned: always in the prompt.")])

    body = run(router(decide, docs=docs), "who are you", model="dealer")

    assert "core-defaults" not in decide.asked[0][1]
    assert "skill_ids" not in body


def test_a_folder_doc_and_the_docs_a_doc_needs_load_with_it():
    decide = Decide({"service-symptom": 0.8})

    body = run(router(decide), "my treadmill belt slips", model="staff")

    assert body["skill_ids"] == ["service", "service-parts", "service-symptom"]


def test_the_skill_ids_the_body_already_has_stay():
    decide = Decide({"service-parts": 0.7})

    body = run(router(decide), "and the belt part number?", body={"skill_ids": ["my-unit"]})

    assert body["skill_ids"] == ["my-unit", "service", "service-parts"]


def test_the_router_puts_who_the_agent_serves_before_the_newest_message():
    decide = Decide()
    history = [{"role": "user", "content": "hi"}, {"role": "assistant", "content": "Hello"}]

    run(router(decide), "what is a part number", model="dealer", history=history)

    assert (
        decide.asked[0][0]
        == "The assistant serves a dealer, signed in.\nThe person's message: what is a part number"
    )


def test_an_agent_that_serves_no_one_is_not_routed():
    # A filter of Hub Core runs for every model; agents.yaml gives `serves:` only to the agents to route.
    decide = Decide({"my-unit": 0.9})

    body = run(router(decide), "is my treadmill still in warranty", model="mail-drafter")

    assert decide.asked == [] and "skill_ids" not in body


def test_a_doc_the_chat_has_loaded_is_not_asked_about_again():
    decide = Decide({"my-unit": 0.9})

    body = run(router(decide), "and the part for it?", history=viewed("my-unit", "service-parts"))

    assert sorted(decide.asked[0][1]) == ["company-contact", "service-symptom"]
    assert "skill_ids" not in body


def test_when_the_chat_has_loaded_every_doc_no_call_is_made():
    decide = Decide({"my-unit": 0.9})
    history = viewed("my-unit", "service-parts", "service-symptom", "company-contact")

    body = run(router(decide), "thanks, and the part?", history=history)

    assert decide.asked == [] and "skill_ids" not in body


def test_a_view_skill_call_without_an_answer_has_not_loaded_its_doc():
    decide = Decide()
    history = viewed("my-unit")[:1]

    run(router(decide), "my warranty", history=history)

    assert "my-unit" in decide.asked[0][1]


def test_an_error_sets_nothing():
    body = run(router(Decide({"my-unit": 0.9}, error=RuntimeError("HTTP 500"))), "my warranty")

    assert "skill_ids" not in body


def test_a_slow_answer_sets_nothing():
    filter_ = router(Decide({"my-unit": 0.9}, delay=0.5))
    filter_.valves.seconds = filter_.valves.first_seconds = 0.05

    body = run(filter_, "my warranty")

    assert "skill_ids" not in body


def test_a_chats_first_message_may_take_longer_than_a_later_one():
    def slow_router():
        filter_ = router(Decide({"my-unit": 0.9}, delay=0.2))
        filter_.valves.seconds, filter_.valves.first_seconds = 0.05, 2.0
        return filter_

    first = run(slow_router(), "is my treadmill still in warranty")
    later = run(slow_router(), "and my bike?", history=[{"role": "user", "content": "hi"}])
    after_warm_up = run(
        slow_router(),
        "is my treadmill still in warranty",
        model="phone",
        history=[{"role": "user", "content": "Warm-up: the call has started."}],
    )

    assert first["skill_ids"] == ["my-unit"]
    assert "skill_ids" not in later
    assert after_warm_up["skill_ids"] == ["my-unit"]


def test_the_warm_up_loads_each_routed_agents_tool_names_and_opens_the_connection_without_a_question():
    decide, tools = Decide(), Tools()
    filter_ = Filter(Docs(), decisions=decide, tools=tools, environ=KEY, models=Models())

    asyncio.run(filter_.warm())

    assert sorted(tools.asked) == sorted(SERVES)
    assert decide.connected == ["openai/gpt-6-luna"]
    assert decide.asked == []


def test_without_a_key_there_is_no_warm_up():
    decide, tools = Decide(), Tools()

    asyncio.run(Filter(Docs(), decisions=decide, tools=tools, environ={}, models=Models()).warm())

    assert tools.asked == [] and decide.connected == []


def test_without_a_key_nothing_is_asked():
    decide = Decide({"my-unit": 0.9})

    body = run(router(decide, environ={}), "my warranty")

    assert decide.asked == [] and "skill_ids" not in body


def test_the_phone_warm_up_is_not_routed():
    decide = Decide({"my-unit": 0.9})

    body = run(router(decide), "Warm-up: the call has started.", model="phone")

    assert decide.asked == [] and "skill_ids" not in body


class DecisionsServer:
    """A stand-in for a Decisions API on a local port, with keep-alive. It answers every POST with a
    status and the body `answer` makes from the request: like the API, one answer per question, in the
    order asked. It answers a GET with an empty model list, and notes the client's port of each call,
    which tells one connection from another."""

    def __init__(self, status, answer):
        server = self
        self.requests = []
        self.calls = []

        class Handler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                server.requests.append((self.path, self.headers["Authorization"], body))
                server.calls.append(("POST", self.path, self.client_address[1]))
                self.reply(status, answer(body))

            def do_GET(self):
                server.calls.append(("GET", self.path, self.client_address[1]))
                self.reply(200, {"object": "list", "data": []})

            def reply(self, status, body):
                data = json.dumps(body).encode()
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def log_message(self, *args):
                pass

        self.http = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=self.http.serve_forever, daemon=True).start()
        self.base = f"http://127.0.0.1:{self.http.server_port}/v1"

    def close(self):
        self.http.shutdown()


def answer(probabilities):
    """An answer to each question asked: the probability given for its name, 0.01 for the rest."""

    def make(request):
        return {
            "id": "decision-1",
            "model": request["model"],
            "answers": [
                {"type": "predicate", "name": q["name"], "probability": probabilities.get(q["name"], 0.01)}
                for q in request["questions"]
            ],
            "usage": {"input_tokens": 50, "output_tokens": 4, "total_tokens": 54},
        }

    return make


def run_on(server, environ, text="is my treadmill still in warranty"):
    filter_ = Filter(Docs(), tools=Tools(), environ={"DOC_ROUTER_API_BASE": server.base, **environ})
    # LiteLLM's first call in a process prepares itself for longer than a turn may wait.
    filter_.valves.seconds = 30
    try:
        return run(filter_, text)
    finally:
        server.close()


def test_litellm_sends_one_predicate_per_doc_and_the_probabilities_pick():
    server = DecisionsServer(200, answer({"my-unit": 0.93, "service-parts": 0.12}))

    body = run_on(server, {"DOC_ROUTER_API_KEY": "sk-test"})

    path, auth, sent = server.requests[0]
    assert (path, auth) == ("/v1/decisions", "Bearer sk-test")
    assert sent["model"] == "gpt-6-luna"
    assert sent["input"] == (
        "The assistant serves the public, in web chat.\n"
        "The person's message: is my treadmill still in warranty"
    )
    assert [(q["type"], q["name"]) for q in sent["questions"]] == [
        ("predicate", "service-parts"),
        ("predicate", "service-symptom"),
        ("predicate", "my-unit"),
        ("predicate", "company-contact"),
    ]
    assert sent["questions"][2]["instructions"].endswith("Doc: My unit: their own machine.")
    assert body["skill_ids"] == ["my-unit"]


def test_the_warm_up_opens_the_connection_the_decisions_call_then_uses():
    server = DecisionsServer(200, answer({"my-unit": 0.9}))
    filter_ = Filter(
        Docs(),
        tools=Tools(),
        models=Models(),
        environ={"DOC_ROUTER_API_BASE": server.base, "DOC_ROUTER_API_KEY": "sk-test"},
    )
    body = {"messages": [{"role": "user", "content": "is my treadmill still in warranty"}]}

    async def warm_then_turn():
        await filter_.warm()
        return await filter_.inlet(body, {"id": "user-1"}, model_of("guest"))

    try:
        asyncio.run(warm_then_turn())
    finally:
        server.close()

    (get, get_path, get_port), (post, post_path, post_port) = server.calls
    assert (get, get_path, post, post_path) == ("GET", "/v1/models", "POST", "/v1/decisions")
    assert post_port == get_port
    assert body["skill_ids"] == ["my-unit"]


def test_the_model_setting_names_the_decision_model():
    server = DecisionsServer(200, answer({"my-unit": 0.9}))

    run_on(server, {"DOC_ROUTER_API_KEY": "sk-test", "DOC_ROUTER_MODEL": "openai/gpt-other"})

    assert server.requests[0][2]["model"] == "gpt-other"


def test_a_refused_call_sets_nothing():
    server = DecisionsServer(
        429, lambda request: {"error": {"message": "rate limit", "type": "rate_limit_error"}}
    )

    body = run_on(server, {"DOC_ROUTER_API_KEY": "sk-test"})

    assert "skill_ids" not in body


def test_names_past_their_time_are_used_once_more_while_fresh_ones_load():
    answers = iter([{"search"}, {"search", "get_unit"}])

    async def look_up(tool_ids):
        return next(answers, {"search", "get_unit"})

    tools = OpenWebUITools(seconds=0.0, look_up=look_up)
    model = {"id": "staff", "info": {"meta": {"toolIds": ["server:mcp:dab-staff"]}}}

    async def three_turns():
        first = await tools.names_for(model)
        second = await tools.names_for(model)
        await asyncio.sleep(0)
        third = await tools.names_for(model)
        return first, second, third

    first, second, third = asyncio.run(three_turns())

    assert (first, second, third) == ({"search"}, {"search"}, {"search", "get_unit"})


def test_a_failed_fresh_look_up_keeps_the_names_it_had():
    answers = iter([{"search"}])

    async def look_up(tool_ids):
        answer = next(answers, None)
        if answer is None:
            raise ConnectionError("database gone")
        return answer

    tools = OpenWebUITools(seconds=0.0, look_up=look_up)
    model = {"id": "staff", "info": {"meta": {"toolIds": ["server:mcp:dab-staff"]}}}

    async def three_turns():
        await tools.names_for(model)
        await tools.names_for(model)
        await asyncio.sleep(0)
        return await tools.names_for(model)

    assert asyncio.run(three_turns()) == {"search"}


def test_an_agents_tool_names_come_from_its_mcp_connections_and_python_tools(monkeypatch):
    connections = [
        {
            "type": "mcp",
            "info": {"id": "dab-staff"},
            "config": {"function_name_filter_list": "find_model,get_unit"},
        },
        {"type": "mcp", "info": {"id": "dab-guest"}, "config": {"function_name_filter_list": "my_unit"}},
        {"type": "mcp", "info": {"id": "kb-staff"}, "config": {"function_name_filter_list": ["search"]}},
    ]

    class Config:
        @staticmethod
        async def get(key, default=None):
            return connections if key == "tool_server.connections" else default

    class OpenWebUIToolsTable:
        @staticmethod
        async def get_tool_by_id(tool_id):
            specs = {"clock": [{"name": "open_now"}]}.get(tool_id)
            return types.SimpleNamespace(specs=specs) if specs else None

    monkeypatch.setitem(sys.modules, "open_webui", types.ModuleType("open_webui"))
    monkeypatch.setitem(sys.modules, "open_webui.models", types.ModuleType("open_webui.models"))
    monkeypatch.setitem(sys.modules, "open_webui.models.config", types.SimpleNamespace(Config=Config))
    monkeypatch.setitem(
        sys.modules, "open_webui.models.tools", types.SimpleNamespace(Tools=OpenWebUIToolsTable)
    )
    model = {
        "id": "staff",
        "info": {"meta": {"toolIds": ["server:mcp:dab-staff", "server:mcp:kb-staff", "clock", "gone"]}},
    }

    names = asyncio.run(OpenWebUITools().names_for(model))

    assert names == {"find_model", "get_unit", "search", "open_now"}


def test_a_doc_with_a_bad_head_is_left_out_and_the_others_are_still_routed():
    decide = Decide({"my-unit": 0.9})
    docs = Docs(
        [
            *DOCS,
            ("not-yaml", "---\ndescription: [broken\ntools: []\n---\nTEXT\n"),
            ("tools-of-dicts", "---\ndescription: A doc.\ntools: [{a: b}]\n---\nTEXT\n"),
            ("needs-a-string", "---\ndescription: A doc.\ntools: []\nneeds: my-unit\n---\nTEXT\n"),
            ("parent-a-list", "---\ndescription: A doc.\ntools: []\nparent: [service]\n---\nTEXT\n"),
        ]
    )

    body = run(router(decide, docs=docs), "is my treadmill still in warranty")

    assert sorted(decide.asked[0][1]) == ["company-contact", "my-unit", "service-parts", "service-symptom"]
    assert body["skill_ids"] == ["my-unit"]
