use serde::Deserialize;
use serde_with::{DefaultOnNull, VecSkipError, serde_as};

/// GoTo's answer to a call-report subscribe: the subscriptions it holds now.
#[serde_as]
#[derive(Deserialize)]
pub(super) struct ReportSubscriptions {
    #[serde_as(as = "DefaultOnNull<VecSkipError<_>>")]
    #[serde(default)]
    items: Vec<ReportSubscription>,
}

#[serde_as]
#[derive(Deserialize)]
#[serde(rename_all = "camelCase")]
struct ReportSubscription {
    value: Option<String>,
    #[serde_as(as = "DefaultOnNull<VecSkipError<_>>")]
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
