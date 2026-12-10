use std::time::Duration;

use agno::AgnoClient;
use chatwoot::ChatwootClient;
use hub_host::{ChatRule, FeatureNote, HostContext, Mount, StartError};
use hub_settings::{Answerer, SettingsError};
use inbox_file::{AnsweredBy, InboxFile};
use open_webui::OpenWebUiClient;

use crate::app::{App, AppOptions, ChatInbox};
use crate::assistant::{AgnoAssistant, Assistants, OpenWebUiAssistant, TITLE_PREFIX};
use crate::settings::{ChatwootSettings, Settings};
use crate::webhook;

/// The chats as a feature of the hub program.
#[derive(Debug)]
pub struct ChatFeature;

impl ChatFeature {
    /// Chatwoot's agent bot and the tools post to the private routes. Nothing here faces the
    /// internet. `open_webui` is the hub's one client, which asks as the `hub` account. `agno`
    /// is the hub's Agno client, needed only when an inbox says `chat agno:<agent>`.
    ///
    /// The feature is off when the inbox file lists no chat. It answers the chat inboxes Chatwoot
    /// has when it starts; one it does not have yet is named in `/health`.
    pub async fn start(
        ctx: &HostContext,
        open_webui: &OpenWebUiClient,
        agno: Result<AgnoClient, SettingsError>,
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
        let mut chats = Vec::new();
        for inbox in &found.found {
            if let AnsweredBy::Chat { model } = &inbox.answered_by {
                let answerer = Answerer::parse(model).map_err(|reason| {
                    StartError::Off(format!("who answers the inbox {}: {reason}", inbox.name))
                })?;
                chats.push(ChatInbox {
                    inbox: inbox.id,
                    answerer,
                });
            }
        }

        let wait = Duration::from_secs(settings.answer_wait_seconds);
        let idle = Duration::from_secs(settings.chat_idle_minutes * 60);
        let agno = if chats.iter().any(|chat| chat.answerer.is_agno()) {
            Some(AgnoAssistant::new(agno?, wait, idle))
        } else {
            None
        };
        let assistant = Assistants::new(OpenWebUiAssistant::new(open_webui.clone(), wait), agno);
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
                idle,
            }],
            note: FeatureNote::new(found.note()),
            ..Mount::default()
        })
    }
}
