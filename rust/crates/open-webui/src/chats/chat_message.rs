use serde::{Deserialize, Serialize};
use serde_json::{Map, Value};
use serde_with::{DefaultOnNull, VecSkipError, serde_as};

/// One message of a chat's tree. A null or missing field reads as empty and an odd id in a list
/// is skipped. A value of another type still fails the chat: it is written back whole, and
/// reading such a value as empty would wipe it.
#[serde_as]
#[derive(Debug, Clone, PartialEq, Default, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
pub(crate) struct ChatMessage {
    #[serde_as(as = "DefaultOnNull")]
    #[serde(default)]
    pub id: String,
    /// `null` on the first message, as Open WebUI itself writes it.
    #[serde(default)]
    pub parent_id: Option<String>,
    #[serde_as(as = "DefaultOnNull<VecSkipError<_>>")]
    #[serde(default)]
    pub children_ids: Vec<String>,
    #[serde_as(as = "DefaultOnNull")]
    #[serde(default)]
    pub role: String,
    #[serde_as(as = "DefaultOnNull")]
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
    #[serde_as(as = "Option<VecSkipError<_>>")]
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
