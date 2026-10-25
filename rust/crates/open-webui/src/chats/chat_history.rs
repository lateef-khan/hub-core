use std::collections::BTreeMap;

use serde::{Deserialize, Serialize};
use serde_json::{Map, Value};
use serde_with::{DefaultOnNull, serde_as};

use super::ChatMessage;

/// The tree of a chat's messages, keyed by id, and the last one.
#[serde_as]
#[derive(Debug, Clone, PartialEq, Default, Serialize, Deserialize)]
pub(crate) struct ChatHistory {
    #[serde(rename = "currentId", default)]
    pub current_id: Option<String>,
    #[serde_as(as = "DefaultOnNull")]
    #[serde(default)]
    pub messages: BTreeMap<String, ChatMessage>,
    /// Written back with the chat, so what Open WebUI adds here is kept.
    #[serde(flatten)]
    pub extra: Map<String, Value>,
}
