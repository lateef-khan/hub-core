use serde::Deserialize;
use serde_with::{DefaultOnError, serde_as};

/// The inbox a webhook event happened in.
#[serde_as]
#[derive(Debug, Clone, PartialEq, Eq, Deserialize)]
pub struct WebhookInbox {
    #[serde_as(as = "DefaultOnError")]
    #[serde(default)]
    pub id: Option<u64>,
}
