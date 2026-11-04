mod support;

use serde_json::json;
use support::{AGENTS, World};

/// `AGENTS` where staff keeps the time and web search tools on.
fn agents_with_builtin_tools() -> String {
    AGENTS.replace(
        "    prompt: prompts/staff.md\n    groups: [AI-Staff, AI-Admin]\n",
        "    prompt: prompts/staff.md\n    groups: [AI-Staff, AI-Admin]\n    builtin_tools: [time, web_search]\n",
    )
}

/// `AGENTS` where the phone and guest agents, which have no screen, set `builtin_tools: []`.
fn agents_without_screens() -> String {
    AGENTS
        .replace(
            "    prompt: prompts/guest.md\n    groups: [AI-Guest, Service accounts]\n",
            "    prompt: prompts/guest.md\n    groups: [AI-Guest, Service accounts]\n    builtin_tools: []\n",
        )
        .replace(
            "    prompt: prompts/phone.md\n    groups: [AI-Guest, Service accounts]\n",
            "    prompt: prompts/phone.md\n    groups: [AI-Guest, Service accounts]\n    builtin_tools: []\n",
        )
}

// Open WebUI v0.12.3 adds `ask_user` to a model unless `meta.builtinTools.user_input` is false,
// and the tool waits for a click in a browser (utils/tools.py, tools/builtin.py).
#[tokio::test]
async fn an_agent_that_sets_an_empty_list_has_user_input_and_the_rest_off() {
    let world = World::with_agents(&agents_without_screens()).await;

    world.run().await;

    for agent in ["guest", "phone"] {
        let tools = world.fake.model(agent).unwrap()["meta"]["builtinTools"].clone();
        assert_eq!(tools["user_input"], false, "{agent}");
        assert_eq!(tools["web_search"], false, "{agent}");
        assert_eq!(tools["time"], false, "{agent}");
        assert_eq!(tools["memory"], false, "{agent}");
    }
}

#[tokio::test]
async fn an_agent_that_does_not_set_the_key_keeps_open_webuis_defaults() {
    let world = World::with_agents(&agents_without_screens()).await;
    world.run().await;
    world
        .fake
        .set_builtin_tool("staff", "user_input", json!(true));
    world.fake.set_builtin_tool("staff", "time", json!(false));

    world.run().await;

    let staff = world.fake.model("staff").unwrap()["meta"]["builtinTools"].clone();
    assert_eq!(staff["user_input"], true);
    assert_eq!(staff["time"], false);
}

#[tokio::test]
async fn an_agent_keeps_on_only_the_built_in_tools_it_lists() {
    let world = World::with_agents(&agents_with_builtin_tools()).await;

    world.run().await;

    let staff = world.fake.model("staff").unwrap()["meta"]["builtinTools"].clone();
    assert_eq!(staff["time"], true);
    assert_eq!(staff["web_search"], true);
    assert_eq!(staff["user_input"], false);
    assert_eq!(staff["notes"], false);
}

// The tools that read uploaded files are not Hub switches: setup turns uploads on for every agent.
#[tokio::test]
async fn the_file_tools_switch_is_left_as_it_is_and_skills_are_off() {
    let world = World::with_agents(&agents_without_screens()).await;
    world.run().await;
    world.fake.set_builtin_tool("phone", "files", json!(true));

    world.run().await;

    let tools = world.fake.model("phone").unwrap()["meta"]["builtinTools"].clone();
    assert_eq!(tools["files"], true);
    assert_eq!(tools["skills"], false);
}

#[tokio::test]
async fn a_switch_of_an_agent_that_sets_the_list_is_put_back_at_the_next_run() {
    let world = World::with_agents(&agents_without_screens()).await;
    world.run().await;
    world
        .fake
        .set_builtin_tool("phone", "user_input", json!(true));

    world.run().await;

    assert_eq!(
        world.fake.model("phone").unwrap()["meta"]["builtinTools"]["user_input"],
        false
    );
}

#[tokio::test]
async fn an_unknown_built_in_tool_in_agents_yaml_is_an_error_that_names_it() {
    let dir = tempfile::tempdir().unwrap();
    let path = dir.path().join("agents.yaml");
    std::fs::write(
        &path,
        "base_model: m\nagents:\n  a:\n    model: a\n    name: A\n    prompt: a.md\n    groups: [g]\n    builtin_tools: [teleport]\n",
    )
    .unwrap();

    let error = setup::agents_file::AgentsFile::load(&path).unwrap_err();

    assert!(error.to_string().contains("teleport"), "{error}");
}
