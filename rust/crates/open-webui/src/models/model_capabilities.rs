use serde::{Deserialize, Serialize};
use serde_json::{Map, Value};

/// The `meta.capabilities` of a model record. A switch left `None` is not written, and Open
/// WebUI treats a switch it does not find as on.
#[derive(Debug, Clone, PartialEq, Eq, Default, Serialize, Deserialize)]
pub struct ModelCapabilities {
    /// Whether Open WebUI puts the text of attached files into the prompt.
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub file_context: Option<bool>,
    /// Whether answers carry source citations.
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub citations: Option<bool>,
    /// Whether people may attach files to a chat with the model.
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub file_upload: Option<bool>,
    /// The switches this struct does not name (vision, web search, ...), posted back as they are.
    #[serde(flatten)]
    pub extra: Map<String, Value>,
}
