use serde::{Deserialize, Serialize};
use serde_json::{Map, Value};
use serde_with::{DefaultOnNull, serde_as};

/// A null or missing field reads as empty.
#[serde_as]
#[derive(Debug, Clone, PartialEq, Eq, Default, Serialize, Deserialize)]
pub struct ToolServerInfo {
    #[serde_as(as = "DefaultOnNull")]
    #[serde(default)]
    pub id: String,
    #[serde_as(as = "DefaultOnNull")]
    #[serde(default)]
    pub name: String,
    #[serde_as(as = "DefaultOnNull")]
    #[serde(default)]
    pub description: String,
    /// The whole connection list is written back, so what Open WebUI keeps here that this SDK
    /// does not name is kept.
    #[serde(flatten)]
    pub extra: Map<String, Value>,
}
