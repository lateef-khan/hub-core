use serde::Deserialize;
use serde_with::{DefaultOnNull, serde_as};

use super::GroupPermissions;

/// A null or missing field reads as empty.
#[serde_as]
#[derive(Debug, Clone, PartialEq, Eq, Deserialize)]
pub struct Group {
    pub id: String,
    pub name: String,
    #[serde_as(as = "DefaultOnNull")]
    #[serde(default)]
    pub description: String,
    #[serde_as(as = "DefaultOnNull")]
    #[serde(default)]
    pub permissions: GroupPermissions,
}
