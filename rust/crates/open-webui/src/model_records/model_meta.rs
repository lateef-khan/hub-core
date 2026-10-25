use serde::{Deserialize, Serialize};
use serde_json::{Map, Value};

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
    /// Posted back with the record, so the image, description and capabilities stay.
    #[serde(flatten)]
    pub extra: Map<String, Value>,
}
