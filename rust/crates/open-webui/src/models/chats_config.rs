use serde::{Deserialize, Serialize};
use serde_json::{Map, Value};

/// Open WebUI's chat settings (`/api/v1/chats/config`). The route takes the whole object back,
/// so what this struct does not name is kept in `extra` and posted as it was read.
#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct ChatsConfig {
    /// Whether a long chat is summarized once it passes the token threshold.
    #[serde(rename = "ENABLE_CONTEXT_COMPACTION")]
    pub enable_context_compaction: bool,
    #[serde(flatten)]
    pub extra: Map<String, Value>,
}
