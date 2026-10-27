use std::collections::BTreeMap;

use serde::Deserialize;
use serde_with::{DefaultOnNull, serde_as};

/// What `GET /openai/config` answers. The keys are left out on purpose.
#[serde_as]
#[derive(Deserialize)]
pub(super) struct OpenAiConfig {
    #[serde_as(as = "DefaultOnNull")]
    #[serde(rename = "OPENAI_API_BASE_URLS", default)]
    pub urls: Vec<String>,
    /// By the connection's place in the list, as text; older installs key it by the URL.
    #[serde_as(as = "DefaultOnNull")]
    #[serde(rename = "OPENAI_API_CONFIGS", default)]
    pub configs: BTreeMap<String, ConnectionConfig>,
}

#[derive(Deserialize)]
pub(super) struct ConnectionConfig {
    #[serde(default)]
    pub api_type: Option<String>,
}
