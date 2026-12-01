"""The doc check (template/hub/<open-webui>/docs_check.py), through `problems()` on a small company folder.

The rules come from docs/open-webui/doc-heads.md: a doc the router may ask about names `tools:` or
`tools_any:`; its `parent:` is its folder's own doc (`index.md`); every doc in `needs:` is a doc; an
agent with `serves:` lists every doc whose tools it has, no doc whose tools it lacks, and may use every
doc a doc of its needs. A `core-` doc is pinned and never asked about.
"""

from conftest import HUB, load

docs_check = load("docs_check", HUB / "docs_check.py")

AGENTS = """
base_model: m
agents:
  guest:
    model: guest
    name: Guest
    serves: the public, in web chat
    prompt: prompts/guest.md
    groups: [Guest]
    tools:
      kb: [search]
    python_tools: [clock]
    skills: [service, service-parts, company-hours, notes]
    pinned: [core-defaults]
  drafter:
    model: drafter
    name: Drafter
    prompt: prompts/drafter.md
    groups: [Staff]
    skills: [service-parts]
"""

CLOCK = """
class Tools:
    class Valves:
        pass

    def __init__(self):
        pass

    async def open_now(self) -> str:
        return ""

    def _helper(self):
        pass
"""


def head(tools="[search]", parent=None, needs="[]", extra=None):
    lines = ["---", "description: A doc, for any question.", f"tools: {tools}", f"needs: {needs}"]
    if parent:
        lines.append(f"parent: {parent}")
    if extra:
        lines.append(extra)
    return "\n".join([*lines, "---", "", "TEXT", ""])


def company(tmp_path, agents=AGENTS, files=None):
    """A company's open-webui folder with agents.yaml and docs/, and a Hub Core folder with one tool."""
    hub = tmp_path / "hub"
    (hub / "tools").mkdir(parents=True)
    (hub / "tools" / "clock.py").write_text(CLOCK)
    folder = tmp_path / "open-webui"
    folder.mkdir()
    (folder / "agents.yaml").write_text(agents)
    tree = {
        "docs/README.md": "For people.",
        "docs/service/index.md": head(),
        "docs/service/parts.md": head(parent="service"),
        "docs/company/hours.md": head(tools="[open_now]"),
        "docs/notes.md": head(tools="[]"),
        "docs/core/defaults.md": head(tools="[]"),
        "docs/charts/SKILL.md": "---\ndescription: A skill with no tools in its head.\n---\n",
        **(files or {}),
    }
    for name, text in tree.items():
        path = folder / name
        path.parent.mkdir(parents=True, exist_ok=True)
        if text is not None:
            path.write_text(text)
    return docs_check.problems(folder / "agents.yaml", hub)


def test_docs_that_follow_the_format_have_no_problems(tmp_path):
    assert company(tmp_path) == []


def test_an_agent_that_may_use_a_doc_must_list_it(tmp_path):
    agents = AGENTS.replace("company-hours, ", "")

    assert company(tmp_path, agents) == [
        "agents.yaml: guest may use company-hours but does not list it under skills"
    ]


def test_an_agent_may_not_list_a_doc_whose_tools_it_lacks(tmp_path):
    files = {"docs/company/hours.md": head(tools="[open_now, transfer]")}

    assert company(tmp_path, files=files) == [
        "agents.yaml: guest lists company-hours, but lacks a tool its head names"
    ]


def test_a_doc_with_tools_any_is_for_an_agent_with_one_of_them(tmp_path):
    files = {"docs/company/hours.md": head(tools="[]", extra="tools_any: [open_now, transfer]")}

    assert company(tmp_path, files=files) == []


def test_a_doc_in_a_folder_with_an_index_names_that_doc_as_its_parent(tmp_path):
    files = {"docs/service/parts.md": head(), "docs/notes.md": head(tools="[]", parent="service")}

    found = company(tmp_path, files=files)

    assert [line.split(": ", 1)[1] for line in found] == [
        "has parent service; its folder's place in the tree says no parent",
        "has parent None; its folder's place in the tree says parent: service",
    ]


def test_a_doc_may_need_only_docs_that_exist_and_that_the_agent_may_use(tmp_path):
    files = {
        "docs/notes.md": head(tools="[]", needs="[gone]"),
        "docs/service/index.md": head(needs="[company-hours]"),
        "docs/company/hours.md": head(tools="[transfer]"),
    }
    agents = AGENTS.replace("company-hours, ", "")

    found = company(tmp_path, agents, files)

    assert found[0].endswith("notes.md: needs gone, which is not a doc")
    assert found[1:] == ["agents.yaml: guest may use service but not company-hours, which it needs"]


def test_tools_and_needs_are_lists_of_names(tmp_path):
    files = {"docs/notes.md": head(tools="search")}

    assert company(tmp_path, files=files)[0].endswith("notes.md: tools must be a list of names")


def test_an_agent_that_serves_no_one_is_not_routed_and_not_checked(tmp_path):
    agents = AGENTS.replace("    serves: the public, in web chat\n", "")

    assert company(tmp_path, agents, {"docs/company/hours.md": head(tools="[open_now, transfer]")}) == []


def test_a_doc_limited_to_other_agents_is_not_asked_of_an_agent_it_does_not_name(tmp_path):
    files = {"docs/mail.md": head(tools="[]", extra="agents: [drafter]")}

    assert company(tmp_path, files=files) == []


def test_a_doc_limited_to_agents_must_still_be_listed_by_an_agent_it_names(tmp_path):
    files = {"docs/mail.md": head(tools="[]", extra="agents: [guest, drafter]")}

    assert company(tmp_path, files=files) == [
        "agents.yaml: guest may use mail but does not list it under skills"
    ]


def test_agents_is_a_list_of_names_of_agents_in_agents_yaml(tmp_path):
    files = {
        "docs/notes.md": head(tools="[]", extra="agents: drafter"),
        "docs/service/parts.md": head(parent="service", extra="agents: [guest, gone]"),
    }

    found = company(tmp_path, files=files)

    assert [line.split(": ", 1)[1] for line in found] == [
        "agents must be a list of names",
        "agents names gone, which is not an agent in agents.yaml",
    ]


def test_an_agent_may_not_need_a_doc_limited_to_other_agents(tmp_path):
    files = {
        "docs/notes.md": head(tools="[]", needs="[mail]"),
        "docs/mail.md": head(tools="[]", extra="agents: [drafter]"),
    }

    assert company(tmp_path, files=files) == [
        "agents.yaml: guest may use notes, which needs mail, but mail is limited to other agents"
    ]
