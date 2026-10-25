use serde::Deserialize;
use serde_with::{DefaultOnNull, VecSkipError, serde_as};

/// The accounts a channel is subscribed to. A channel with none gets an answer without them.
#[serde_as]
#[derive(Deserialize)]
#[serde(rename_all = "camelCase")]
pub(super) struct SubscribedAccounts {
    #[serde_as(as = "DefaultOnNull<VecSkipError<_>>")]
    #[serde(default)]
    pub(super) account_keys: Vec<String>,
}
