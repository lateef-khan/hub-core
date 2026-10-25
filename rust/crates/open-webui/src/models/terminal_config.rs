use serde::{Deserialize, Serialize};
use serde_json::{Map, Value};
use serde_with::{DefaultOnNull, serde_as};

use crate::models::AccessGrant;

/// The `config` of a terminal connection. A null or missing field reads as empty.
#[serde_as]
#[derive(Debug, Clone, PartialEq, Eq, Default, Serialize, Deserialize)]
pub struct TerminalConfig {
    /// The groups that may use the terminal. Empty means administrators only.
    #[serde_as(as = "DefaultOnNull")]
    #[serde(default)]
    pub access_grants: Vec<AccessGrant>,
    /// The whole connection list is written back, so what Open WebUI keeps here that this SDK
    /// does not name (the upload mode, the contexts) is kept.
    #[serde(flatten)]
    pub extra: Map<String, Value>,
}
