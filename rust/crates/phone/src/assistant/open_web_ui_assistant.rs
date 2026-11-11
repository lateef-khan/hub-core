use std::collections::BTreeMap;
use std::time::Duration;

use open_webui::models::{Answer, AskOptions, ChatRef, Parent, ToolStarted, fallback_agent_id};
use open_webui::{Error, OpenWebUiClient};
use tokio::sync::mpsc::UnboundedSender;

use super::Assistant;

/// The real thing: an Open WebUI model asked through the SDK.
#[derive(Debug, Clone)]
pub struct OpenWebUiAssistant {
    client: OpenWebUiClient,
    model: String,
    /// The hidden copies of `model` on other base models, in the order they are tried.
    fallbacks: Vec<String>,
    wait: Duration,
}

impl OpenWebUiAssistant {
    pub fn new(client: OpenWebUiClient, model: impl Into<String>, wait: Duration) -> Self {
        Self {
            client,
            model: model.into(),
            fallbacks: Vec::new(),
            wait,
        }
    }

    /// Sets the provider models whose copies of the agent are asked when it fails. Setup makes
    /// the copies from the agent's `fallback_models`; this names the same models.
    pub fn with_fallback_models(mut self, base_models: &[String]) -> Self {
        self.fallbacks = base_models
            .iter()
            .map(|base| fallback_agent_id(&self.model, base))
            .collect();
        self
    }

    async fn ask_model(
        &self,
        model: &str,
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
            .ask_with(chat, model, question, options, Some(progress), self.wait)
            .await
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
        self.ask_model(&self.model, chat, after, question, progress)
            .await
    }

    fn fallback_agents(&self) -> Vec<String> {
        self.fallbacks.clone()
    }

    async fn ask_as(
        &self,
        agent: &str,
        chat: &ChatRef,
        after: Option<&str>,
        question: &str,
        progress: UnboundedSender<ToolStarted>,
    ) -> Result<Answer, Error> {
        self.ask_model(agent, chat, after, question, progress).await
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
