use serde::{Deserialize, Serialize};
use serde_json::{Map, Value};

use crate::models::ModelCapabilities;

/// The `meta` of a model record.
#[derive(Debug, Clone, PartialEq, Default, Serialize, Deserialize)]
pub(crate) struct ModelMeta {
    #[serde(rename = "toolIds", default)]
    pub tool_ids: Vec<String>,
    /// Kept out of the model list.
    #[serde(default)]
    pub hidden: bool,
    /// The model's picture.
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub profile_image_url: Option<String>,
    /// The id of the terminal connection Open WebUI picks for a chat with the model.
    #[serde(
        rename = "terminalId",
        default,
        skip_serializing_if = "Option::is_none"
    )]
    pub terminal_id: Option<String>,
    /// What the model may do with files, sources and the like.
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub capabilities: Option<ModelCapabilities>,
    /// Posted back with the record, so the image and description stay.
    #[serde(flatten)]
    pub extra: Map<String, Value>,
}
