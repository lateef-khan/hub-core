mod account_key_statuses;
mod call_events_subscription;
mod call_reports_subscription;
mod report_subscriptions;
mod subscribed_accounts;

use reqwest::Method;

use crate::client::Host;
use crate::{Error, GoToClient};
use account_key_statuses::AccountKeyStatuses;
use call_events_subscription::CallEventsSubscription;
use call_reports_subscription::CallReportsSubscription;
use report_subscriptions::ReportSubscriptions;
use subscribed_accounts::SubscribedAccounts;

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
        let body = CallEventsSubscription::new(channel_id, self.client.account_key()?);
        let answer = self
            .client
            .write(
                Method::POST,
                self.client.url(Host::Api, &CALL_EVENTS),
                Some(&body),
                None,
            )
            .await?;

        let accepted = serde_json::from_str::<AccountKeyStatuses>(&answer)
            .is_ok_and(|statuses| statuses.all_accepted());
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
        let body = CallReportsSubscription::new(channel_id, account_key);
        let answer = self
            .client
            .write(
                Method::POST,
                self.client.url(Host::Api, &CALL_REPORTS),
                Some(&body),
                None,
            )
            .await?;

        let confirmed = serde_json::from_str::<ReportSubscriptions>(&answer)
            .is_ok_and(|subscriptions| subscriptions.confirm(account_key));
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
        let answer: SubscribedAccounts = self.client.get(url).await?;
        Ok(answer.account_keys)
    }
}
