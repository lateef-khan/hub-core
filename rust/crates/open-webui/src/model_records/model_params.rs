use serde::{Deserialize, Serialize};
use serde_json::{Map, Value};

/// The `params` of a model record.
#[derive(Debug, Clone, PartialEq, Default, Serialize, Deserialize)]
pub(crate) struct ModelParams {
    /// The system prompt.
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub system: Option<String>,
    /// `native` lets the model call its tools itself; `legacy` has Open WebUI do it.
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub function_calling: Option<String>,
    /// The chat length, in tokens, at which Open WebUI summarizes the chat.
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub compact_token_threshold: Option<u64>,
    /// How much the model reasons before it answers: `low`, `medium` or `high`.
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub reasoning_effort: Option<String>,
    /// Posted back with the record, so parameters set in Open WebUI (temperature and the
    /// like) stay.
    #[serde(flatten)]
    pub extra: Map<String, Value>,
}
