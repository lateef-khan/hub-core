use serde::Deserialize;

/// GoTo's 207 answer to a call-event subscribe: one status per account key.
#[derive(Deserialize)]
#[serde(rename_all = "camelCase")]
pub(super) struct AccountKeyStatuses {
    #[serde(default)]
    account_keys: Vec<AccountKeyStatus>,
}

#[derive(Deserialize)]
struct AccountKeyStatus {
    status: Option<i64>,
}

impl AccountKeyStatuses {
    /// Whether every account key was subscribed; any of them can be a refusal.
    pub(super) fn all_accepted(&self) -> bool {
        self.account_keys.iter().all(|key| {
            key.status
                .is_some_and(|status| (200..300).contains(&status))
        })
    }
}
