use serde::{Deserialize, Serialize};
use serde_json::{Map, Value};

/// One message of a chat's tree.
#[derive(Debug, Clone, PartialEq, Default, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
pub(crate) struct ChatMessage {
    pub id: String,
    /// `null` on the first message, as Open WebUI itself writes it.
    #[serde(default)]
    pub parent_id: Option<String>,
    #[serde(default)]
    pub children_ids: Vec<String>,
    pub role: String,
    #[serde(default)]
    pub content: String,
    /// The model of an assistant message.
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub model: Option<String>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub model_name: Option<String>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub model_idx: Option<u32>,
    /// The models a user message was sent to.
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub models: Option<Vec<String>>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub done: Option<bool>,
    /// Seconds since the epoch.
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub timestamp: Option<u64>,
    /// Written back with the chat, so what Open WebUI keeps on a message (sources, usage,
    /// files, feedback) is kept.
    #[serde(flatten)]
    pub extra: Map<String, Value>,
}
