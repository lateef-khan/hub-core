use std::collections::BTreeMap;
use std::time::Duration;

use open_webui::models::{Answer, AskOptions, ChatRef, Parent, ToolStarted};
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
        after: Option<&str>,
        question: &str,
        progress: UnboundedSender<ToolStarted>,
    ) -> Result<Answer, Error> {
        let options = AskOptions {
            parent: parent(after),
            chat_variables: None,
        };

        self.client
            .completions()
            .ask_with(
                chat,
                &self.model,
                question,
                options,
                Some(progress),
                self.wait,
            )
            .await
    }

    async fn ask_with_variables(
        &self,
        chat: &ChatRef,
        after: Option<&str>,
        question: &str,
        variables: &BTreeMap<String, String>,
        progress: UnboundedSender<ToolStarted>,
    ) -> Result<Answer, Error> {
        let options = AskOptions {
            parent: parent(after),
            chat_variables: Some(variables),
        };

        self.client
            .completions()
            .ask_with(
                chat,
                &self.model,
                question,
                options,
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

/// The program names every parent itself: Open WebUI's current message can be a reply that is
/// still being written.
fn parent(after: Option<&str>) -> Parent<'_> {
    after.map_or(Parent::Root, Parent::Message)
}
