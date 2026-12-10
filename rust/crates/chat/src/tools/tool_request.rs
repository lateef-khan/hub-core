use serde::Deserialize;

use super::tool::Tool;

/// What the tool posts: the session the model or the agent is in (the Open WebUI chat, or the
/// Agno session), the tool, and its arguments.
#[derive(Debug, Clone, PartialEq, Deserialize)]
pub struct ToolRequest {
    pub chat_id: String,
    #[serde(flatten)]
    pub tool: Tool,
}
