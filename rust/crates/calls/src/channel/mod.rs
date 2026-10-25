//! Keeps the program's GoTo webhook channel and its call-events and call-report subscriptions
//! alive.

mod utils;

use secrecy::{ExposeSecret, SecretString};
use std::time::Duration;

use goto::GoToClient;
use goto::models::Channel;
use tokio::sync::oneshot;
use tokio::time::{MissedTickBehavior, interval};

use crate::Error;
pub use utils::webhook_url::webhook_url;

/// How often the channel is checked.
pub const EVERY: Duration = Duration::from_secs(15 * 60);

#[derive(Debug)]
pub struct ChannelKeeper {
    goto: GoToClient,
    nickname: String,
    /// Where GoTo posts events. The path holds a secret, so it is never logged.
    webhook_url: SecretString,
    account_key: String,
}

impl ChannelKeeper {
    pub fn new(
        goto: GoToClient,
        nickname: String,
        webhook_url: SecretString,
        account_key: String,
    ) -> Self {
        Self {
            goto,
            nickname,
            webhook_url,
            account_key,
        }
    }

    /// Checks the channel at once and then every [`EVERY`], for as long as the program runs.
    /// `listening` says the web server is up: making a channel makes GoTo send `OPTIONS` to it.
    pub async fn run(&self, listening: oneshot::Receiver<()>) {
        tracing::info!("The GoTo channel job keeps channel {}.", self.nickname);
        let _ = listening.await;

        let mut ticker = interval(EVERY);
        ticker.set_missed_tick_behavior(MissedTickBehavior::Delay);
        loop {
            ticker.tick().await;
            if let Err(error) = self.keep_once().await {
                tracing::warn!(%error, "The GoTo channel job failed; trying again next tick.");
            }
        }
    }

    /// Deletes each channel with this program's nickname and another URL, makes the channel
    /// when none is left, and subscribes it to calls and to reports when a subscription does
    /// not show the account.
    pub async fn keep_once(&self) -> Result<(), Error> {
        let ours: Vec<Channel> = self
            .goto
            .channels()
            .list()
            .await?
            .into_iter()
            .filter(|channel| channel.nickname == self.nickname)
            .collect();

        let kept = ours.iter().position(|channel| {
            channel
                .webhook_url
                .as_ref()
                .is_some_and(|url| url.expose_secret() == self.webhook_url.expose_secret())
        });
        for (index, stale) in ours.iter().enumerate() {
            if Some(index) != kept {
                self.delete_and_log(stale).await;
            }
        }

        let channel_id = match kept {
            Some(index) => ours[index].channel_id.clone(),
            None => {
                let made = self
                    .goto
                    .channels()
                    .create_webhook(&self.nickname, &self.webhook_url)
                    .await?;
                tracing::info!("Made GoTo channel {} ({}).", made.channel_id, made.nickname);
                made.channel_id
            }
        };

        self.keep_subscription(
            "call-events",
            &channel_id,
            self.keep_call_events(&channel_id),
        )
        .await;
        self.keep_subscription(
            "call-report",
            &channel_id,
            self.keep_call_reports(&channel_id),
        )
        .await;
        Ok(())
    }

    /// One subscription that fails to read or subscribe is logged and does not stop the other.
    async fn keep_subscription(
        &self,
        subscription: &str,
        channel_id: &str,
        keep: impl Future<Output = Result<(), goto::Error>>,
    ) {
        if let Err(error) = keep.await {
            tracing::warn!(
                %error,
                "Could not keep the {subscription} subscription of GoTo channel {channel_id}."
            );
        }
    }

    async fn keep_call_events(&self, channel_id: &str) -> Result<(), goto::Error> {
        // Read before subscribing, never after: GoTo's read lags a subscribe by a second or two.
        let accounts = self
            .goto
            .subscriptions()
            .call_event_account_keys(channel_id)
            .await?;
        if !accounts.contains(&self.account_key) {
            tracing::warn!(
                "GoTo channel {channel_id} has no call-events subscription for the account; subscribing."
            );
            self.goto
                .subscriptions()
                .subscribe_to_call_events(channel_id)
                .await?;
        }
        Ok(())
    }

    async fn keep_call_reports(&self, channel_id: &str) -> Result<(), goto::Error> {
        let accounts = self
            .goto
            .subscriptions()
            .call_report_account_keys(channel_id)
            .await?;
        if !accounts.contains(&self.account_key) {
            tracing::warn!(
                "GoTo channel {channel_id} has no call-report subscription for the account; subscribing."
            );
            self.goto
                .subscriptions()
                .subscribe_to_call_reports(channel_id)
                .await?;
        }
        Ok(())
    }

    /// One failed delete does not stop the others, or the create after them.
    async fn delete_and_log(&self, stale: &Channel) {
        match self
            .goto
            .channels()
            .delete(&stale.nickname, &stale.channel_id)
            .await
        {
            Ok(()) => tracing::info!(
                "Deleted stale GoTo channel {} ({}).",
                stale.channel_id,
                stale.nickname
            ),
            Err(error) => tracing::warn!(
                %error,
                "Could not delete stale GoTo channel {}.",
                stale.channel_id
            ),
        }
    }
}
