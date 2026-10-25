use std::collections::BTreeMap;

use serde::Deserialize;

/// An MCP server an agent may use.
#[derive(Debug, Clone, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct Server {
    pub url: String,
    /// Header name to the name of the environment variable that holds its value.
    #[serde(default)]
    pub headers: BTreeMap<String, String>,
}
