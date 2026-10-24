use std::time::Duration;

use open_webui::models::{Answer, ChatRef, SeedMessage};
use open_webui::{Error, OpenWebUiClient};

use super::Assistant;

/// The real thing: an Open WebUI model asked through the SDK.
#[derive(Debug, Clone)]
pub struct OpenWebUiAssistant {
    client: OpenWebUiClient,
    model: String,
    wait: Duration,
}

impl OpenWebUiAssistant {
    pub fn new(client: OpenWebUiClient, model: impl Into<String>, wait: Duration) -> Self {
        Self {
            client,
            model: model.into(),
            wait,
        }
    }
}

impl Assistant for OpenWebUiAssistant {
    async fn find_chat(&self, title: &str) -> Result<Option<ChatRef>, Error> {
        self.client.chats().find_by_title(title).await
    }

    async fn create_chat(&self, title: &str, seed: Vec<SeedMessage>) -> Result<ChatRef, Error> {
        self.client.chats().create(title, seed).await
    }

    async fn ask(&self, chat: &ChatRef, question: &str) -> Result<Answer, Error> {
        self.client
            .completions()
            .ask(chat, &self.model, question, None, self.wait)
            .await
    }

    async fn title_of(&self, chat_id: &str) -> Result<String, Error> {
        self.client.chats().title_of(chat_id).await
    }

    async fn sweep(&self, prefix: &str, idle: Duration) -> Result<usize, Error> {
        self.client.chats().sweep(prefix, idle).await
    }
}
