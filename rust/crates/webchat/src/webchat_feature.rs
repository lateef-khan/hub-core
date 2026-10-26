use std::sync::Arc;
use std::time::Duration;

use chatwoot::ChatwootClient;
use hub_host::{ChatRule, HostContext, Mount, StartError};
use open_webui::OpenWebUiClient;

use crate::app::{App, AppOptions};
use crate::assistant::OpenWebUiAssistant;
use crate::conversation::TITLE_PREFIX;
use crate::settings::{ChatwootSettings, Settings};
use crate::webhook;

/// Web chat as a feature of the hub program.
#[derive(Debug)]
pub struct WebchatFeature;

impl WebchatFeature {
    /// Chatwoot's agent bot and the Open WebUI tool post to the private routes. Nothing here
    /// faces the internet. `open_webui` is the hub's one client, which asks as the `hub`
    /// account.
    pub async fn start(
        ctx: &HostContext,
        open_webui: &OpenWebUiClient,
    ) -> Result<Mount, StartError> {
        let settings = Settings::load()?;
        let chatwoot = ChatwootSettings::load()?;

        let client = |token: &secrecy::SecretString| {
            ChatwootClient::new(
                chatwoot.url.clone(),
                chatwoot.account_id,
                token.clone(),
                None,
            )
        };
        let assistant = OpenWebUiAssistant::new(
            open_webui.clone(),
            settings.model.clone(),
            Duration::from_secs(settings.answer_wait_seconds),
        );
        let app = App::new(
            assistant,
            client(&chatwoot.admin_token),
            client(&chatwoot.bot_token),
            AppOptions {
                website_inbox: settings.website_inbox,
                hours_inbox: settings.hours_inbox,
            },
            Arc::new(chrono::Utc::now),
            ctx.tracker.clone(),
        );
        Ok(Mount {
            private: Some(webhook::router(app)),
            chat_rules: vec![ChatRule {
                prefix: TITLE_PREFIX,
                idle: Duration::from_secs(settings.chat_idle_minutes * 60),
            }],
            ..Mount::default()
        })
    }
}
