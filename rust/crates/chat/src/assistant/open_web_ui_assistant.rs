use std::time::Duration;

use open_webui::models::{ChatRef, SeedMessage};
use open_webui::{Error, OpenWebUiClient};

use super::{SeedLine, SessionRef};

/// A chat's title is this and the Chatwoot conversation id. The program finds its chats again by
/// title and keeps no list of them.
pub(crate) const TITLE_PREFIX: &str = "chatwoot:";

/// Open WebUI's models asked through the SDK, in one saved chat per conversation.
#[derive(Debug, Clone)]
pub struct OpenWebUiAssistant {
    client: OpenWebUiClient,
    wait: Duration,
}

impl OpenWebUiAssistant {
    pub fn new(client: OpenWebUiClient, wait: Duration) -> Self {
        Self { client, wait }
    }

    /// The conversation's chat, found by its title.
    pub async fn find_session(&self, conversation: u64) -> Result<Option<SessionRef>, Error> {
        let chat = self
            .client
            .chats()
            .find_by_title(&title(conversation))
            .await?;
        Ok(chat.map(|chat| SessionRef { id: chat.id }))
    }

    /// Makes the conversation's chat, which starts with `seed`.
    pub async fn start_session(
        &self,
        conversation: u64,
        seed: Vec<SeedLine>,
    ) -> Result<SessionRef, Error> {
        let seed = seed.into_iter().map(seed_message).collect();
        let chat = self
            .client
            .chats()
            .create(&title(conversation), seed)
            .await?;
        Ok(SessionRef { id: chat.id })
    }

    /// Asks `model` in the chat and waits for its answer.
    pub async fn ask(
        &self,
        model: &str,
        session: &SessionRef,
        question: &str,
    ) -> Result<String, Error> {
        let chat = ChatRef {
            id: session.id.clone(),
        };
        let answer = self
            .client
            .completions()
            .ask(&chat, model, question, None, self.wait)
            .await?;
        Ok(answer.text)
    }

    /// The conversation of the chat `chat_id`, from its title.
    pub async fn conversation_of(&self, chat_id: &str) -> Result<Option<u64>, Error> {
        let title = self.client.chats().title_of(chat_id).await?;
        Ok(title
            .strip_prefix(TITLE_PREFIX)
            .and_then(|id| id.parse().ok()))
    }
}

fn title(conversation: u64) -> String {
    format!("{TITLE_PREFIX}{conversation}")
}

/// The visitor's messages as `user`, and ours and staff's as `assistant`.
fn seed_message(line: SeedLine) -> SeedMessage {
    match line {
        SeedLine::Visitor(text) => SeedMessage::user(text),
        SeedLine::Team(text) => SeedMessage::assistant(text),
    }
}
