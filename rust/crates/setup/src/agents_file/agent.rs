use std::collections::BTreeMap;
use std::path::PathBuf;

use open_webui::models::BuiltinTool;
use serde::Deserialize;

use super::Effort;

/// One Open WebUI model: the prompt, who may use it, and which tools it has.
#[derive(Debug, Clone, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct Agent {
    /// The model's id in Open WebUI.
    pub model: String,
    /// The name people see.
    pub name: String,
    /// The provider's model this agent is built on, when it is not the file's `base_model`.
    #[serde(default)]
    pub base_model: Option<String>,
    /// Provider models the phone tries, in this order, after the agent's own model fails. Setup
    /// makes one hidden copy of the agent for each: the same prompt, tools, filters, skills,
    /// pinned parts, groups, terminal and chat length, and the reasoning effort in the form that
    /// model's connection takes; only the base model differs. A copy is removed when its model
    /// leaves the list. The phone asks the copies through `OPENWEBUI_PHONE_FALLBACK_MODELS`, which
    /// holds the same list.
    #[serde(default)]
    pub fallback_models: Vec<String>,
    /// How much the model reasons before it answers: `low`, `medium` or `high`. Blank leaves Open
    /// WebUI's default, and takes away an effort that setup set before.
    #[serde(default)]
    pub effort: Option<Effort>,
    /// The system prompt file, relative to the folder of `agents.yaml`.
    pub prompt: PathBuf,
    /// The roles whose group may use the model.
    pub groups: Vec<String>,
    /// For each MCP server, the names of the tools this agent may call.
    #[serde(default)]
    pub tools: BTreeMap<String, Vec<String>>,
    /// Ids of Python tools: the file names, without `.py`, in Hub Core's or the company's folder.
    #[serde(default)]
    pub python_tools: Vec<String>,
    /// Ids of the company's Python filters: the file names, without `.py`, in the company's
    /// filters folder. A filter runs for this agent's model only, before each of its turns. A
    /// name with no file is a failed item.
    #[serde(default)]
    pub filters: Vec<String>,
    /// Names of skills (`skills/<name>/SKILL.md`) the agent may load when a task calls for them.
    /// Open WebUI lists every skill the person may read, so each is made readable by this agent's
    /// groups. An agent that lists none has Open WebUI's skills tool off.
    #[serde(default)]
    pub skills: Vec<String>,
    /// The Open WebUI built-in tools the agent keeps on. When the key is there, setup switches
    /// every other one off, so a turn the program asks, with nobody at a screen, cannot wait for a
    /// person to click (`user_input`) and the model is not offered tools its prompt never
    /// mentions: `time`, `web_search`, `memory`, `notes`, `chats`, `knowledge`,
    /// `code_interpreter`, `image_generation`, `channels`, `calendar`, `automations`,
    /// `notifications`, `subagents`, `tasks`, `tools` (Tool Creation), `user_input`. `[]` switches all of them off. An agent
    /// without the key keeps Open WebUI's defaults, untouched. The skills tool follows `skills`,
    /// and the tools that read uploaded files stay as they are.
    #[serde(default)]
    pub builtin_tools: Option<Vec<BuiltinTool>>,
    /// Names of parts (`skills/<name>/SKILL.md`) whose text is added to the agent's instructions,
    /// in this order, so it is there from the first turn. A part is not also a skill of the same
    /// agent.
    #[serde(default)]
    pub pinned: Vec<String>,
    /// The chat length, in tokens, at which Open WebUI summarizes the chat. Open WebUI's own
    /// limit is 80000 whatever the model can hold, so set it below the smallest window an agent's
    /// model has. Blank leaves Open WebUI's limit.
    #[serde(default)]
    pub compact_token_threshold: Option<u64>,
    /// Who the agent serves, in a few words ("dealers, signed in"). The doc router
    /// (hub/open-webui/filters/doc_router.py) routes only an agent that has it, and puts it before
    /// each message it asks about. Setup saves it on the agent's model (`meta.serves`); without it
    /// the model has none.
    #[serde(default)]
    pub serves: Option<String>,
    /// Gives the agent the Hub terminal (Open Terminal), where it makes Excel files and charts with
    /// Python. Only the groups of the agents that have it may use the terminal.
    #[serde(default)]
    pub terminal: bool,
}
