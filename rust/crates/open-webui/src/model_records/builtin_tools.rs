use serde::{Deserialize, Serialize};
use serde_json::{Map, Value};

/// The `meta.builtinTools` of a model record: which of Open WebUI's own tools the model gets. A
/// switch Open WebUI does not find is on.
#[derive(Debug, Clone, PartialEq, Eq, Default, Serialize, Deserialize)]
pub(crate) struct BuiltinTools {
    /// Lists the skills the person may read and loads one on demand.
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub skills: Option<bool>,
    /// The switches this struct does not name (knowledge, code interpreter, ...), posted back as
    /// they are.
    #[serde(flatten)]
    pub extra: Map<String, Value>,
}
