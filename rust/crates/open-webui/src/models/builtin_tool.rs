use serde::Deserialize;

/// One of Open WebUI's own tools that a model gets unless its `meta.builtinTools` switches it off.
/// These are the categories of Open WebUI v0.13.0 (`utils/tools.py`, `get_builtin_tools`). The
/// skills tool is set with a model's skills, and the tools that read uploaded files are left
/// alone, because the Hub turns file uploads on for every agent model.
#[derive(Debug, Clone, Copy, PartialEq, Eq, PartialOrd, Ord, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum BuiltinTool {
    Automations,
    Calendar,
    Channels,
    Chats,
    CodeInterpreter,
    ImageGeneration,
    Knowledge,
    Memory,
    Notes,
    Notifications,
    Subagents,
    Tasks,
    Time,
    /// `create_tool` ("Tool Creation"): lets the model write a private Python tool. Open WebUI
    /// v0.13.0 adds it to a model whose user may create tools, unless this is false.
    Tools,
    /// `ask_user`: asks the person in the browser a question and waits for a click. A phone call
    /// or a chat the program asks has nobody to click, so the turn waits until it times out.
    UserInput,
    WebSearch,
}

impl BuiltinTool {
    /// Every tool setup switches.
    pub const ALL: [Self; 16] = [
        Self::Automations,
        Self::Calendar,
        Self::Channels,
        Self::Chats,
        Self::CodeInterpreter,
        Self::ImageGeneration,
        Self::Knowledge,
        Self::Memory,
        Self::Notes,
        Self::Notifications,
        Self::Subagents,
        Self::Tasks,
        Self::Time,
        Self::Tools,
        Self::UserInput,
        Self::WebSearch,
    ];

    /// The key of the switch in `meta.builtinTools`.
    pub const fn key(self) -> &'static str {
        match self {
            Self::Automations => "automations",
            Self::Calendar => "calendar",
            Self::Channels => "channels",
            Self::Chats => "chats",
            Self::CodeInterpreter => "code_interpreter",
            Self::ImageGeneration => "image_generation",
            Self::Knowledge => "knowledge",
            Self::Memory => "memory",
            Self::Notes => "notes",
            Self::Notifications => "notifications",
            Self::Subagents => "subagents",
            Self::Tasks => "tasks",
            Self::Time => "time",
            Self::Tools => "tools",
            Self::UserInput => "user_input",
            Self::WebSearch => "web_search",
        }
    }
}

#[cfg(test)]
mod tests {
    use super::BuiltinTool;

    // The categories Open WebUI v0.13.0 reads with `is_builtin_tool_enabled(...)` in
    // `utils/tools.py`, less `skills` and `files`.
    #[test]
    fn the_switches_are_the_categories_open_webui_reads() {
        let keys: Vec<_> = BuiltinTool::ALL.iter().map(|tool| tool.key()).collect();

        assert_eq!(
            keys,
            [
                "automations",
                "calendar",
                "channels",
                "chats",
                "code_interpreter",
                "image_generation",
                "knowledge",
                "memory",
                "notes",
                "notifications",
                "subagents",
                "tasks",
                "time",
                "tools",
                "user_input",
                "web_search"
            ]
        );
    }

    #[test]
    fn a_name_in_agents_yaml_is_the_key_of_the_switch() {
        for tool in BuiltinTool::ALL {
            let read: BuiltinTool = serde_json::from_str(&format!("\"{}\"", tool.key())).unwrap();

            assert_eq!(read, tool);
        }
    }
}
