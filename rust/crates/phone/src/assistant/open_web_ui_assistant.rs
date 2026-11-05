use std::collections::BTreeMap;
use std::time::Duration;

use open_webui::models::{Answer, ChatRef, ToolStarted};
use open_webui::{Error, OpenWebUiClient};
use tokio::sync::mpsc::UnboundedSender;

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
    async fn open_chat(&self, title: &str) -> Result<ChatRef, Error> {
        let chats = self.client.chats();
        match chats.find_by_title(title).await? {
            Some(chat) => Ok(chat),
            None => chats.create(title, Vec::new()).await,
        }
    }

    async fn ask(
        &self,
        chat: &ChatRef,
        question: &str,
        progress: UnboundedSender<ToolStarted>,
    ) -> Result<Answer, Error> {
        self.client
            .completions()
            .ask(chat, &self.model, question, Some(progress), self.wait)
            .await
    }

    async fn ask_with_variables(
        &self,
        chat: &ChatRef,
        question: &str,
        variables: &BTreeMap<String, String>,
        progress: UnboundedSender<ToolStarted>,
    ) -> Result<Answer, Error> {
        self.client
            .completions()
            .ask_with_chat_variables(
                chat,
                &self.model,
                question,
                variables,
                Some(progress),
                self.wait,
            )
            .await
    }

    async fn delete_chat(&self, chat: &ChatRef) -> Result<(), Error> {
        self.client.chats().delete(&chat.id).await
    }

    async fn title_of(&self, chat_id: &str) -> Result<String, Error> {
        self.client.chats().title_of(chat_id).await
    }
}
