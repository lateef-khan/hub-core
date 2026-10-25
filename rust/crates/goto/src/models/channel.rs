use secrecy::SecretString;
use serde_json::Value;

use crate::Error;
use crate::utils::json::text;

/// A GoTo notification channel, which GoTo posts events to.
#[derive(Debug, Clone)]
pub struct Channel {
    /// GoTo's id for it, such as `Webhook.<guid>`. A subscription names it.
    pub channel_id: String,
    /// The name its owner gave it; its URL and its delete go by this and the id.
    pub nickname: String,
    /// Where GoTo posts its events, or `None` for a channel that is not a webhook. The path
    /// holds a secret.
    pub webhook_url: Option<SecretString>,
    /// How long GoTo keeps it. A webhook channel gets the longest GoTo allows.
    pub lifetime_seconds: i64,
}

impl Channel {
    /// Reads one channel as GoTo lists or creates it.
    pub fn read(channel: &Value) -> Result<Self, Error> {
        let required = |field: &str| {
            text(channel, &[field])
                .map(str::to_owned)
                .ok_or_else(|| Error::Malformed(format!("A GoTo channel has no {field}.")))
        };
        Ok(Self {
            channel_id: required("channelId")?,
            nickname: required("channelNickname")?,
            webhook_url: text(channel, &["webhookChannelData", "webhook", "url"])
                .map(SecretString::from),
            lifetime_seconds: channel
                .get("channelLifetime")
                .and_then(Value::as_i64)
                .unwrap_or(0),
        })
    }
}
