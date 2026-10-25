use serde::{Deserialize, Serialize};
use serde_json::{Map, Value};

/// Open WebUI's admin settings (`/api/v1/auths/admin/config`). The route takes the whole object
/// back, so what this struct does not name is kept in `extra` and posted as it was read.
#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct AdminConfig {
    /// Whether a user's saved memories are put into the system prompt.
    #[serde(rename = "ENABLE_MEMORY_SYSTEM_CONTEXT")]
    pub enable_memory_system_context: bool,
    #[serde(flatten)]
    pub extra: Map<String, Value>,
}
