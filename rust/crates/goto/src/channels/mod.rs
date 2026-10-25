mod channel_answer;
mod new_webhook_channel;

use reqwest::Method;
use secrecy::{ExposeSecret, SecretString};

use crate::client::Host;
use crate::models::Channel;
use crate::utils::json;
use crate::{Error, GoToClient};
use channel_answer::ChannelAnswer;
use new_webhook_channel::NewWebhookChannel;

const PAGE_SIZE: &str = "100";

/// The webhook channels GoTo posts events through.
#[derive(Debug, Clone, Copy)]
pub struct Channels<'a> {
    client: &'a GoToClient,
}

impl<'a> Channels<'a> {
    pub(crate) fn new(client: &'a GoToClient) -> Self {
        Self { client }
    }

    /// Makes a webhook channel named `nickname`. GoTo first sends `OPTIONS` to `webhook_url`
    /// and refuses the channel unless the URL answers 2xx, so the receiver must be up.
    pub async fn create_webhook(
        &self,
        nickname: &str,
        webhook_url: &SecretString,
    ) -> Result<Channel, Error> {
        let url = self.client.url(
            Host::Api,
            &["notification-channel", "v1", "channels", nickname],
        );
        let body = NewWebhookChannel::new(webhook_url.expose_secret());
        let answer = self
            .client
            .write(Method::POST, url, Some(&body), None)
            .await?;
        json::parse::<ChannelAnswer>(&answer)?.into_channel()
    }

    /// Every channel of the token's owner, all pages. GoTo cannot filter by nickname, so this
    /// is every environment's channels, and other apps' too.
    pub async fn list(&self) -> Result<Vec<Channel>, Error> {
        let mut url = self
            .client
            .url(Host::Api, &["notification-channel", "v1", "channels"]);
        url.query_pairs_mut().append_pair("pageSize", PAGE_SIZE);
        self.client
            .all_items::<ChannelAnswer>(url)
            .await?
            .into_iter()
            .map(ChannelAnswer::into_channel)
            .collect()
    }

    /// Deletes a channel and its subscriptions. A channel that is gone already counts as
    /// deleted: another server deleted it first, or GoTo's list was a few seconds behind.
    pub async fn delete(&self, nickname: &str, channel_id: &str) -> Result<(), Error> {
        let url = self.client.url(
            Host::Api,
            &[
                "notification-channel",
                "v1",
                "channels",
                nickname,
                channel_id,
            ],
        );
        match self
            .client
            .write(Method::DELETE, url, None::<&()>, None)
            .await
        {
            Ok(_) | Err(Error::Api { status: 404, .. }) => Ok(()),
            Err(error) => Err(error),
        }
    }
}
