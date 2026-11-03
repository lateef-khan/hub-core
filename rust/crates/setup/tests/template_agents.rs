use std::path::Path;

use setup::agents_file::AgentsFile;

/// The `agents.yaml` that a new company gets from the Hub Core template.
fn template_agents_file() -> AgentsFile {
    let path = Path::new(env!("CARGO_MANIFEST_DIR"))
        .join("../../../template/{% if 'open-webui' in apps %}open-webui{% endif %}/agents.yaml");

    AgentsFile::load(&path).expect("the template agents.yaml loads")
}

// The phone and guest agents have no screen, so Open WebUI's `ask_user` would wait for a click
// that never comes; the template switches all built-in tools off for them.
#[test]
fn the_template_switches_off_every_built_in_tool_for_the_agents_without_screens() {
    let file = template_agents_file();

    for name in ["guest", "phone"] {
        let agent = &file.agents[name];
        assert_eq!(agent.builtin_tools, Some(vec![]), "{name}");
    }
}
