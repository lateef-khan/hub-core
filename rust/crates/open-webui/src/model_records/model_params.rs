use serde::{Deserialize, Serialize};
use serde_json::{Map, Value};

/// The `params` of a model record.
#[derive(Debug, Clone, PartialEq, Default, Serialize, Deserialize)]
pub(crate) struct ModelParams {
    /// The system prompt.
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub system: Option<String>,
    /// Posted back with the record, so parameters set in Open WebUI (temperature and the
    /// like) stay.
    #[serde(flatten)]
    pub extra: Map<String, Value>,
}
