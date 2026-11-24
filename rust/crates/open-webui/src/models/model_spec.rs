use std::collections::BTreeMap;

use super::{BuiltinTool, ModelCapabilities, ModelReasoningEffort, ModelTerminal};

/// A model record as setup wants it. Fields not named here are left as they are on an update.
#[derive(Debug, Clone, PartialEq, Eq, Default)]
pub struct ModelSpec {
    pub id: String,
    pub name: String,
    /// The model this one is built on. `None` makes a record for the provider's own model.
    pub base_model_id: Option<String>,
    pub system_prompt: Option<String>,
    /// Tool ids, such as `server:mcp:<connection id>` or a Python tool's id.
    pub tool_ids: Vec<String>,
    /// Ids of the filters that run for this model only (not the global ones). `None` leaves them
    /// as they are.
    pub filter_ids: Option<Vec<String>>,
    /// The model's picture as a `data:image/...;base64,...` URI. `None` leaves the picture as it is.
    pub profile_image_url: Option<String>,
    /// Kept out of the model list; for a base model that is only built upon.
    pub hidden: bool,
    /// Groups that may use the model.
    pub read_group_ids: Vec<String>,
    /// `native` or `legacy`. `None` leaves it as it is.
    pub function_calling: Option<String>,
    /// The switches to write; a switch left `None` is left as it is.
    pub capabilities: Option<ModelCapabilities>,
    /// The chat length, in tokens, at which Open WebUI summarizes the chat. `None` leaves it as
    /// it is.
    pub compact_token_threshold: Option<u64>,
    /// Whether the model gets Open WebUI's skills tool, which lists the skills the person may read
    /// and loads one on demand. `None` leaves it as it is.
    pub skills_tool: Option<bool>,
    /// The other built-in tools to switch on or off. A tool not named is left as it is.
    pub builtin_tools: BTreeMap<BuiltinTool, bool>,
    /// The terminal Open WebUI picks for a chat with the model.
    pub terminal: ModelTerminal,
    /// How much the model reasons before it answers.
    pub reasoning_effort: ModelReasoningEffort,
    /// Who the model serves, in words the doc router puts before each message (`meta.serves`).
    /// Setup owns it: `None` takes away one saved before.
    pub serves: Option<String>,
}
