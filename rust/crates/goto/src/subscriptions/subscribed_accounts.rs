use serde::Deserialize;

/// The accounts a channel is subscribed to. A channel with none gets an answer without them.
#[derive(Deserialize)]
#[serde(rename_all = "camelCase")]
pub(super) struct SubscribedAccounts {
    #[serde(default)]
    pub(super) account_keys: Vec<String>,
}
