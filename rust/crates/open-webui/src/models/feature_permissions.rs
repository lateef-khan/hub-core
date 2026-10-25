use serde::{Deserialize, Serialize};
use serde_json::{Map, Value};
use serde_with::{DefaultOnNull, serde_as};

/// The `features` part of a group's permissions.
#[serde_as]
#[derive(Debug, Clone, PartialEq, Eq, Default, Serialize, Deserialize)]
pub struct FeaturePermissions {
    /// The member may make an API key for itself.
    #[serde_as(as = "DefaultOnNull")]
    #[serde(default)]
    pub api_keys: bool,
    /// The whole map is written back, so the features this SDK does not name are kept.
    #[serde(flatten)]
    pub extra: Map<String, Value>,
}
