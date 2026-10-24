use serde::Deserialize;
use serde_json::Value;

/// What the Open WebUI tool posts: the chat the model is in, the tool, and its arguments.
#[derive(Debug, Clone, Deserialize)]
pub struct ToolRequest {
    pub chat_id: String,
    pub name: String,
    #[serde(default)]
    pub args: Value,
}
