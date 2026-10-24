use reqwest::Method;
use serde_json::{Value, json};

use crate::client::Host;
use crate::utils::json::{get, items, text};
use crate::{Error, GoToClient};

const CALL_EVENTS: [&str; 3] = ["call-events", "v1", "subscriptions"];
const CALL_REPORTS: [&str; 3] = ["call-events-report", "v1", "subscriptions"];

/// A channel's subscriptions to the account's call events and call reports. Reading what a
/// channel is subscribed to lags a subscribe by a second or two, so read before subscribing,
/// never after.
#[derive(Debug, Clone, Copy)]
pub struct Subscriptions<'a> {
    client: &'a GoToClient,
}

impl<'a> Subscriptions<'a> {
    pub(crate) fn new(client: &'a GoToClient) -> Self {
        Self { client }
    }

    /// Subscribes a channel to the `STARTING`, `ACTIVE` and `ENDING` call events of the account.
    /// A ringing line shows only in `ACTIVE` events. A repeat subscribe is harmless, but it does
    /// not change the events of a subscription that exists, and the read does not show them.
    pub async fn subscribe_to_call_events(&self, channel_id: &str) -> Result<(), Error> {
        let body = json!({
            "channelId": channel_id,
            "accountKeys": [{
                "id": self.client.account_key()?,
                "events": ["STARTING", "ACTIVE", "ENDING"],
            }],
        });
        let answer = self
            .client
            .write(
                Method::POST,
                self.client.url(Host::Api, &CALL_EVENTS),
                Some(&body),
                None,
            )
            .await?;

        // A 207 carries one status per account key, and any of them can be a refusal.
        let accepted = serde_json::from_str::<Value>(&answer).is_ok_and(|answer| {
            items(&answer, "accountKeys").all(|key| {
                key.get("status")
                    .and_then(Value::as_i64)
                    .is_some_and(|status| (200..300).contains(&status))
            })
        });
        if accepted {
            Ok(())
        } else {
            Err(Error::SubscriptionRefused(answer))
        }
    }

    /// The accounts whose call events a channel is subscribed to; empty when it has none.
    pub async fn call_event_account_keys(&self, channel_id: &str) -> Result<Vec<String>, Error> {
        self.account_keys(&CALL_EVENTS, channel_id).await
    }

    /// Subscribes a channel to the account's `REPORT_SUMMARY` events: one post per call, a few
    /// minutes after it ends, once its report is ready. Needs `call-events.v1.notifications.manage`.
    pub async fn subscribe_to_call_reports(&self, channel_id: &str) -> Result<(), Error> {
        let account_key = self.client.account_key()?;
        let body = json!({
            "channelId": channel_id,
            "eventTypes": ["REPORT_SUMMARY"],
            "accountKeys": [account_key],
        });
        let answer = self
            .client
            .write(
                Method::POST,
                self.client.url(Host::Api, &CALL_REPORTS),
                Some(&body),
                None,
            )
            .await?;

        let confirmed = serde_json::from_str::<Value>(&answer).is_ok_and(|answer| {
            items(&answer, "items").any(|item| {
                text(item, &["value"]) == Some(account_key)
                    && items(item, "eventTypes").any(|kind| kind.as_str() == Some("REPORT_SUMMARY"))
            })
        });
        if confirmed {
            Ok(())
        } else {
            Err(Error::SubscriptionRefused(answer))
        }
    }

    /// The accounts whose call reports a channel is subscribed to; empty when it has none.
    pub async fn call_report_account_keys(&self, channel_id: &str) -> Result<Vec<String>, Error> {
        self.account_keys(&CALL_REPORTS, channel_id).await
    }

    async fn account_keys(&self, route: &[&str], channel_id: &str) -> Result<Vec<String>, Error> {
        // Without channelId GoTo answers 400, which only means the id is missing.
        let mut url = self.client.url(Host::Api, route);
        url.query_pairs_mut().append_pair("channelId", channel_id);
        let answer = self.client.get(url).await?;
        Ok(get(&answer, &["accountKeys"])
            .and_then(Value::as_array)
            .into_iter()
            .flatten()
            .filter_map(|key| key.as_str().map(str::to_owned))
            .collect())
    }
}
