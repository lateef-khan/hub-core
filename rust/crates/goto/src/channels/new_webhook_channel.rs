use serde::Serialize;

/// The body that makes a webhook channel.
#[derive(Serialize)]
#[serde(rename_all = "camelCase")]
pub(super) struct NewWebhookChannel<'a> {
    channel_type: &'static str,
    webhook_channel_data: WebhookData<'a>,
}

#[derive(Serialize)]
struct WebhookData<'a> {
    webhook: Webhook<'a>,
}

#[derive(Serialize)]
struct Webhook<'a> {
    url: &'a str,
}

impl<'a> NewWebhookChannel<'a> {
    pub(super) fn new(url: &'a str) -> Self {
        Self {
            channel_type: "Webhook",
            webhook_channel_data: WebhookData {
                webhook: Webhook { url },
            },
        }
    }
}
