use serde::{Deserialize, Serialize};
use serde_json::{Map, Value};
use serde_with::{DefaultOnNull, serde_as};

use super::FeaturePermissions;

/// What the members of a group may do on top of every user's default permissions.
#[serde_as]
#[derive(Debug, Clone, PartialEq, Eq, Default, Serialize, Deserialize)]
pub struct GroupPermissions {
    #[serde_as(as = "DefaultOnNull")]
    #[serde(default)]
    pub features: FeaturePermissions,
    /// The whole map is written back, so the permissions this SDK does not name are kept.
    #[serde(flatten)]
    pub extra: Map<String, Value>,
}
