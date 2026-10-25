use serde::Serialize;

/// The body that subscribes a channel to an account's call events.
#[derive(Serialize)]
#[serde(rename_all = "camelCase")]
pub(super) struct CallEventsSubscription<'a> {
    channel_id: &'a str,
    account_keys: [AccountEvents<'a>; 1],
}

#[derive(Serialize)]
struct AccountEvents<'a> {
    id: &'a str,
    events: [&'static str; 3],
}

impl<'a> CallEventsSubscription<'a> {
    pub(super) fn new(channel_id: &'a str, account_key: &'a str) -> Self {
        Self {
            channel_id,
            account_keys: [AccountEvents {
                id: account_key,
                events: ["STARTING", "ACTIVE", "ENDING"],
            }],
        }
    }
}
