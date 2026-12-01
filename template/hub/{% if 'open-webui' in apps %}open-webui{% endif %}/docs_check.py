"""Checks a company's docs and agents.yaml against the doc head format the doc router reads
(docs/open-webui/doc-heads.md in Hub Core). From the company's `open-webui/` folder:

    python3 ../hub/open-webui/docs_check.py agents.yaml

It prints one line for each problem and exits 1 when there is one. It needs PyYAML and pydantic (the
router's own rules are loaded from filters/doc_router.py, so the two cannot drift apart). A company's
own test can call `problems(Path("agents.yaml"))` instead.
"""

import ast
import importlib.util
import re
import sys
from pathlib import Path

import yaml

HERE = Path(__file__).resolve().parent
NAME = re.compile(r"[a-z0-9_-]+")


def _router():
    spec = importlib.util.spec_from_file_location("hub_doc_router", HERE / "filters" / "doc_router.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


router = _router()


def tree_docs(root: Path) -> dict[str, Path]:
    """Each doc and skill under `root` by id, the way setup names them (docs/rust/setup.md, "Skills and
    pinned parts"): a folder with a SKILL.md is one skill; any other folder's `.md` files are docs, its
    `index.md` is the folder's own doc, and a file whose id is not a name (README.md) is left out."""
    found: dict[str, Path] = {}

    def walk(folder: Path, prefix: str):
        if prefix and (folder / "SKILL.md").is_file():
            found[prefix] = folder / "SKILL.md"
            return

        for path in sorted(folder.iterdir()):
            if path.is_dir():
                walk(path, f"{prefix}-{path.name}" if prefix else path.name)
            elif path.suffix == ".md":
                doc_id = (
                    prefix if path.stem == "index" else (f"{prefix}-{path.stem}" if prefix else path.stem)
                )
                if doc_id and NAME.fullmatch(doc_id):
                    found[doc_id] = path

    if root.is_dir():
        walk(root, "")
    return found


def python_tool_functions(path: Path) -> set[str]:
    """The public methods of a Python tool's `Tools` class, read without running the file. Open WebUI
    offers each of them to the model as a tool."""
    for node in ast.parse(path.read_text()).body:
        if isinstance(node, ast.ClassDef) and node.name == "Tools":
            return {
                item.name
                for item in node.body
                if isinstance(item, ast.FunctionDef | ast.AsyncFunctionDef) and not item.name.startswith("_")
            }
    return set()


def tools_of(agent: dict, tool_folders: list[Path]) -> set[str]:
    """The function names an agent's tools hold: its MCP tools and its Python tools' methods."""
    names = {name for functions in (agent.get("tools") or {}).values() for name in functions or []}
    for tool_id in agent.get("python_tools") or []:
        path = next(
            (folder / f"{tool_id}.py" for folder in tool_folders if (folder / f"{tool_id}.py").is_file()),
            None,
        )
        if path:
            names |= python_tool_functions(path)
    return names


def routed(head: dict) -> bool:
    """Whether the router may ask about a doc: its head names `tools:` or `tools_any:`."""
    return "tools" in head or "tools_any" in head


def for_agent(head: dict, agent: str) -> bool:
    """Whether an agent may use a doc by its `agents:` key: a head without `agents:` is for every agent."""
    names = head.get("agents")
    return not isinstance(names, list) or agent in names


def head_problems(
    path: Path, head: dict, ids: set[str], folder_doc: str | None, agent_names: set[str]
) -> list[str]:
    """What is wrong with the keys the router reads in one doc's head. Setup checks the description."""
    out = []
    for key in ("tools", "tools_any", "needs", "agents"):
        value = head.get(key)
        if value is not None and not (isinstance(value, list) and all(isinstance(v, str) for v in value)):
            out.append(f"{path}: {key} must be a list of names")
    for needed in head.get("needs") or []:
        if isinstance(needed, str) and needed not in ids:
            out.append(f"{path}: needs {needed}, which is not a doc")
    for named in head["agents"] if isinstance(head.get("agents"), list) else []:
        if isinstance(named, str) and named not in agent_names:
            out.append(f"{path}: agents names {named}, which is not an agent in agents.yaml")
    if head.get("parent") != folder_doc:
        wanted = f"parent: {folder_doc}" if folder_doc else "no parent"
        out.append(f"{path}: has parent {head.get('parent')}; its folder's place in the tree says {wanted}")
    return out


def problems(agents_path: Path, hub_dir: Path = HERE) -> list[str]:
    """Every problem of the docs beside `agents_path` and of the agents that route on them."""
    company = agents_path.resolve().parent
    root = company / "docs" if (company / "docs").is_dir() else company / "skills"
    docs = tree_docs(root)
    ids = set(docs)
    out = []

    agents = (yaml.safe_load(agents_path.read_text()) or {}).get("agents") or {}

    heads = {}
    for doc_id, path in docs.items():
        if path.name == "SKILL.md":
            continue
        text = path.read_text()
        if not text.startswith("---\n"):
            out.append(f"{path}: has no head between two --- lines")
            continue
        try:
            heads[doc_id] = router.head_of(text)
        except yaml.YAMLError as error:
            out.append(f"{path}: its head is not YAML: {error}")
            continue
        if not routed(heads[doc_id]):
            continue
        own_folder = path.parent.parent if path.name == "index.md" else path.parent
        folder_doc = next(
            (i for i, p in docs.items() if p == own_folder / "index.md" and own_folder != root), None
        )
        out += head_problems(path, heads[doc_id], ids, folder_doc, set(agents))

    tool_folders = [company / "tools", hub_dir / "tools"]
    for name, agent in agents.items():
        if not (agent.get("serves") or "").strip():
            continue
        tools = tools_of(agent, tool_folders)
        tree = router.Tree([(doc_id, docs[doc_id].read_text()) for doc_id in heads], tools)
        listed = set(agent.get("skills") or []) | set(agent.get("pinned") or [])
        for doc_id in sorted(d for d in tree.docs if for_agent(heads[d], name)):
            if doc_id not in listed:
                out.append(f"agents.yaml: {name} may use {doc_id} but does not list it under skills")
            for needed in tree.docs[doc_id]["needs"]:
                if needed not in heads or needed.startswith(router.PINNED):
                    continue
                if not for_agent(heads[needed], name):
                    out.append(
                        f"agents.yaml: {name} may use {doc_id}, which needs {needed}, "
                        f"but {needed} is limited to other agents"
                    )
                elif needed not in tree.docs:
                    out.append(f"agents.yaml: {name} may use {doc_id} but not {needed}, which it needs")
        for doc_id in sorted(set(agent.get("skills") or [])):
            if doc_id.startswith(router.PINNED) or doc_id not in heads:
                continue
            if routed(heads[doc_id]) and doc_id not in tree.docs:
                out.append(f"agents.yaml: {name} lists {doc_id}, but lacks a tool its head names")
    return out


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        print("usage: docs_check.py <agents.yaml>", file=sys.stderr)
        return 2
    found = problems(Path(argv[1]))
    for line in found:
        print(line)
    if not found:
        print("The docs and agents.yaml match the doc head format.")
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
