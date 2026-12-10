use std::collections::BTreeMap;
use std::time::Duration;

use open_webui::models::{AskOptions, ChatRef, Parent, fallback_agent_id};
use open_webui::{Error, OpenWebUiClient};
use tokio::sync::mpsc::UnboundedSender;

use super::forward::forward;
use super::{Answer, Assistant, AssistantError, SessionRef, ToolStarted};

/// An Open WebUI model asked through the SDK, in one chat per call.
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
        session: &SessionRef,
        options: AskOptions<'_>,
        question: &str,
        progress: UnboundedSender<ToolStarted>,
    ) -> Result<Answer, AssistantError> {
        let answer = self
            .client
            .completions()
            .ask_with(
                &chat(session),
                model,
                question,
                options,
                Some(forward(
                    progress,
                    |tool: open_webui::models::ToolStarted| tool.name,
                )),
                self.wait,
            )
            .await?;
        Ok(Answer {
            text: answer.text,
            reply_id: answer.reply_id,
        })
    }
}

impl Assistant for OpenWebUiAssistant {
    async fn open_session(&self, title: &str) -> Result<SessionRef, AssistantError> {
        let chats = self.client.chats();
        let chat = match chats.find_by_title(title).await? {
            Some(chat) => chat,
            None => chats.create(title, Vec::new()).await?,
        };
        Ok(SessionRef { id: chat.id })
    }

    async fn ask(
        &self,
        session: &SessionRef,
        after: Option<&str>,
        question: &str,
        progress: UnboundedSender<ToolStarted>,
    ) -> Result<Answer, AssistantError> {
        let options = AskOptions {
            parent: parent(after),
            chat_variables: None,
        };
        self.ask_model(&self.model, session, options, question, progress)
            .await
    }

    fn fallback_agents(&self) -> Vec<String> {
        self.fallbacks.clone()
    }

    async fn ask_as(
        &self,
        agent: &str,
        session: &SessionRef,
        after: Option<&str>,
        question: &str,
        progress: UnboundedSender<ToolStarted>,
    ) -> Result<Answer, AssistantError> {
        let options = AskOptions {
            parent: parent(after),
            chat_variables: None,
        };
        self.ask_model(agent, session, options, question, progress)
            .await
    }

    async fn ask_with_variables(
        &self,
        session: &SessionRef,
        after: Option<&str>,
        question: &str,
        variables: &BTreeMap<String, String>,
        progress: UnboundedSender<ToolStarted>,
    ) -> Result<Answer, AssistantError> {
        let options = AskOptions {
            parent: parent(after),
            chat_variables: Some(variables),
        };
        self.ask_model(&self.model, session, options, question, progress)
            .await
    }

    async fn close_session(&self, session: &SessionRef) -> Result<(), AssistantError> {
        Ok(self.client.chats().delete(&session.id).await?)
    }

    async fn title_of(&self, session_id: &str) -> Result<String, AssistantError> {
        let title: Result<String, Error> = self.client.chats().title_of(session_id).await;
        Ok(title?)
    }
}

fn chat(session: &SessionRef) -> ChatRef {
    ChatRef {
        id: session.id.clone(),
    }
}

/// The program names every parent itself: Open WebUI's current message can be a reply that is
/// still being written.
fn parent(after: Option<&str>) -> Parent<'_> {
    after.map_or(Parent::Root, Parent::Message)
}
