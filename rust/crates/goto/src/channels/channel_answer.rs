use secrecy::SecretString;
use serde::Deserialize;

use crate::Error;
use crate::models::Channel;

/// One channel as GoTo lists or creates it.
#[derive(Deserialize)]
#[serde(rename_all = "camelCase")]
pub(super) struct ChannelAnswer {
    channel_id: Option<String>,
    channel_nickname: Option<String>,
    webhook_channel_data: Option<WebhookData>,
    channel_lifetime: Option<i64>,
}

#[derive(Deserialize)]
struct WebhookData {
    webhook: Option<Webhook>,
}

#[derive(Deserialize)]
struct Webhook {
    url: Option<SecretString>,
}

impl ChannelAnswer {
    /// Fails when GoTo left out the channel's id or nickname.
    pub(super) fn into_channel(self) -> Result<Channel, Error> {
        let required = |value: Option<String>, field: &str| {
            value.ok_or_else(|| Error::Malformed(format!("A GoTo channel has no {field}.")))
        };
        Ok(Channel {
            channel_id: required(self.channel_id, "channelId")?,
            nickname: required(self.channel_nickname, "channelNickname")?,
            webhook_url: self
                .webhook_channel_data
                .and_then(|data| data.webhook)
                .and_then(|webhook| webhook.url),
            lifetime_seconds: self.channel_lifetime.unwrap_or(0),
        })
    }
}
