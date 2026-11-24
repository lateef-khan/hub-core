use serde::{Deserialize, Serialize};
use serde_json::{Map, Value};

use super::builtin_tools::BuiltinTools;
use crate::models::ModelCapabilities;

/// The `meta` of a model record.
#[derive(Debug, Clone, PartialEq, Default, Serialize, Deserialize)]
pub(crate) struct ModelMeta {
    #[serde(rename = "toolIds", default)]
    pub tool_ids: Vec<String>,
    /// The filters that run for this model, besides the global ones.
    #[serde(rename = "filterIds", default, skip_serializing_if = "Option::is_none")]
    pub filter_ids: Option<Vec<String>>,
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
    /// Which of Open WebUI's own tools the model gets.
    #[serde(
        rename = "builtinTools",
        default,
        skip_serializing_if = "Option::is_none"
    )]
    pub builtin_tools: Option<BuiltinTools>,
    /// Who the model serves, which the doc router reads.
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub serves: Option<String>,
    /// Posted back with the record, so the image and description stay.
    #[serde(flatten)]
    pub extra: Map<String, Value>,
}
