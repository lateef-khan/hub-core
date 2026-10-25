use serde::Deserialize;

/// GoTo's answer to a call-report subscribe: the subscriptions it holds now.
#[derive(Deserialize)]
pub(super) struct ReportSubscriptions {
    #[serde(default)]
    items: Vec<ReportSubscription>,
}

#[derive(Deserialize)]
#[serde(rename_all = "camelCase")]
struct ReportSubscription {
    value: Option<String>,
    #[serde(default)]
    event_types: Vec<String>,
}

impl ReportSubscriptions {
    /// Whether the account is subscribed to `REPORT_SUMMARY` events.
    pub(super) fn confirm(&self, account_key: &str) -> bool {
        self.items.iter().any(|item| {
            item.value.as_deref() == Some(account_key)
                && item.event_types.iter().any(|kind| kind == "REPORT_SUMMARY")
        })
    }
}
