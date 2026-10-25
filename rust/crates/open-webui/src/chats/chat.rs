use serde::{Deserialize, Serialize};
use serde_json::{Map, Value};
use serde_with::{DefaultOnNull, VecSkipError, serde_as};

use super::ChatHistory;

/// The chat object of a saved chat, as Open WebUI stores it.
#[serde_as]
#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
pub(crate) struct Chat {
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub title: Option<String>,
    /// The models the chat screen shows the chat under.
    #[serde_as(as = "DefaultOnNull<VecSkipError<_>>")]
    #[serde(default)]
    pub models: Vec<String>,
    #[serde_as(as = "DefaultOnNull")]
    #[serde(default)]
    pub history: ChatHistory,
    /// The chat is read, a turn is added, and it is written back whole: what Open WebUI keeps
    /// here that this SDK does not name (params, files, tags, dates) must survive that.
    #[serde(flatten)]
    pub extra: Map<String, Value>,
}
