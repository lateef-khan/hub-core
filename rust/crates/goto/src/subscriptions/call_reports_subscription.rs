use serde::Serialize;

/// The body that subscribes a channel to an account's `REPORT_SUMMARY` events.
#[derive(Serialize)]
#[serde(rename_all = "camelCase")]
pub(super) struct CallReportsSubscription<'a> {
    channel_id: &'a str,
    event_types: [&'static str; 1],
    account_keys: [&'a str; 1],
}

impl<'a> CallReportsSubscription<'a> {
    pub(super) fn new(channel_id: &'a str, account_key: &'a str) -> Self {
        Self {
            channel_id,
            event_types: ["REPORT_SUMMARY"],
            account_keys: [account_key],
        }
    }
}
