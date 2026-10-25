use serde::{Deserialize, Serialize};
use serde_json::{Map, Value};
use serde_with::{DefaultOnNull, serde_as};

use crate::models::AccessGrant;
use crate::tool_servers::comma_list;

/// A null or missing field reads as empty.
#[serde_as]
#[derive(Debug, Clone, PartialEq, Eq, Default, Serialize, Deserialize)]
pub struct ToolServerConfig {
    /// Open WebUI uses a connection only when this is true.
    #[serde_as(as = "DefaultOnNull")]
    #[serde(default)]
    pub enable: bool,
    /// The only tools of the server the models see. Empty means all of them.
    #[serde(with = "comma_list", default)]
    pub function_name_filter_list: Vec<String>,
    #[serde_as(as = "DefaultOnNull")]
    #[serde(default)]
    pub access_grants: Vec<AccessGrant>,
    /// The whole connection list is written back, so what Open WebUI keeps here that this SDK
    /// does not name is kept.
    #[serde(flatten)]
    pub extra: Map<String, Value>,
}
