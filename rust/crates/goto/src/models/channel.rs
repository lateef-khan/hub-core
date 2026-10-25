use secrecy::SecretString;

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
