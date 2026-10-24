use serde::{Deserialize, Serialize};

use crate::models::AccessGrant;
use crate::tool_servers::comma_list;

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct ToolServerConfig {
    pub enable: bool,
    /// The only tools of the server the models see. Empty means all of them.
    #[serde(with = "comma_list", default)]
    pub function_name_filter_list: Vec<String>,
    #[serde(default)]
    pub access_grants: Vec<AccessGrant>,
}
