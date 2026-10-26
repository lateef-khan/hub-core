use serde::Deserialize;

use super::tool::Tool;

/// What the Open WebUI tool posts: the chat the model is in, the tool, and its arguments.
#[derive(Debug, Clone, PartialEq, Deserialize)]
pub struct ToolRequest {
    pub chat_id: String,
    #[serde(flatten)]
    pub tool: Tool,
}
