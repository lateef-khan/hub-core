use std::time::Duration;

use chatwoot::ChatwootClient;
use hub_host::{ChatRule, FeatureNote, HostContext, Mount, StartError};
use inbox_file::{AnsweredBy, InboxFile};
use open_webui::OpenWebUiClient;

use crate::app::{App, AppOptions, ChatInbox};
use crate::assistant::OpenWebUiAssistant;
use crate::conversation::TITLE_PREFIX;
use crate::settings::{ChatwootSettings, Settings};
use crate::webhook;

/// The chats as a feature of the hub program.
#[derive(Debug)]
pub struct ChatFeature;

impl ChatFeature {
    /// Chatwoot's agent bot and the Open WebUI tool post to the private routes. Nothing here
    /// faces the internet. `open_webui` is the hub's one client, which asks as the `hub`
    /// account.
    ///
    /// The feature is off when the inbox file lists no chat. It answers the chat inboxes Chatwoot
    /// has when it starts; one it does not have yet is named in `/health`.
    pub async fn start(
        ctx: &HostContext,
        open_webui: &OpenWebUiClient,
    ) -> Result<Mount, StartError> {
        let settings = Settings::load()?;
        let chatwoot = ChatwootSettings::load()?;
        let file = InboxFile::load()?;

        let is_chat = |answered_by: &AnsweredBy| matches!(answered_by, AnsweredBy::Chat { .. });
        if !file
            .inboxes()
            .iter()
            .any(|inbox| is_chat(&inbox.answered_by))
        {
            return Err(StartError::Off(format!(
                "no inbox in {} is answered by `chat <model>`",
                file.path().display()
            )));
        }

        let client = |token: &secrecy::SecretString| {
            ChatwootClient::new(
                chatwoot.url.clone(),
                chatwoot.account_id,
                token.clone(),
                None,
            )
        };
        let staff = client(&chatwoot.admin_token);
        let found = file.look_up(&staff, is_chat).await?;
        let chats = found
            .found
            .iter()
            .filter_map(|inbox| match &inbox.answered_by {
                AnsweredBy::Chat { model } => Some(ChatInbox {
                    inbox: inbox.id,
                    model: model.clone(),
                }),
                AnsweredBy::Staff | AnsweredBy::Phone => None,
            })
            .collect();

        let assistant = OpenWebUiAssistant::new(
            open_webui.clone(),
            Duration::from_secs(settings.answer_wait_seconds),
        );
        let app = App::new(
            assistant,
            staff,
            client(&chatwoot.bot_token),
            AppOptions { chats },
            ctx.tracker.clone(),
        );
        Ok(Mount {
            private: Some(webhook::router(app)),
            chat_rules: vec![ChatRule {
                prefix: TITLE_PREFIX,
                idle: Duration::from_secs(settings.chat_idle_minutes * 60),
            }],
            note: FeatureNote::new(found.note()),
            ..Mount::default()
        })
    }
}
