//! The model side: the chats and the answers. A trait, so the tests can stand in for Open WebUI.

mod open_web_ui_assistant;

use std::collections::BTreeMap;
use std::future::Future;

use open_webui::Error;
use open_webui::models::{Answer, ChatRef, ToolStarted};
use tokio::sync::mpsc::UnboundedSender;

pub use open_web_ui_assistant::OpenWebUiAssistant;

/// Everything the program asks of Open WebUI.
pub trait Assistant: Send + Sync + 'static {
    /// The chat with exactly this title, made empty when there is none.
    fn open_chat(&self, title: &str) -> impl Future<Output = Result<ChatRef, Error>> + Send;

    /// Asks the model and waits for its answer. The question goes under the message `after`, or
    /// at the start of the chat when that is `None`. `progress` hears each tool the model starts.
    fn ask(
        &self,
        chat: &ChatRef,
        after: Option<&str>,
        question: &str,
        progress: UnboundedSender<ToolStarted>,
    ) -> impl Future<Output = Result<Answer, Error>> + Send;

    /// The ids of the agents asked, in this order, when the model of [`Assistant::ask`] failed:
    /// copies of it on other base models. Empty when none is set.
    fn fallback_agents(&self) -> Vec<String>;

    /// Like [`Assistant::ask`], to the agent `agent` (one of [`Assistant::fallback_agents`])
    /// instead of the usual one.
    fn ask_as(
        &self,
        agent: &str,
        chat: &ChatRef,
        after: Option<&str>,
        question: &str,
        progress: UnboundedSender<ToolStarted>,
    ) -> impl Future<Output = Result<Answer, Error>> + Send;

    /// Like [`Assistant::ask`], and sets the chat's hidden variables, which reach the model's
    /// filters and never the model.
    fn ask_with_variables(
        &self,
        chat: &ChatRef,
        after: Option<&str>,
        question: &str,
        variables: &BTreeMap<String, String>,
        progress: UnboundedSender<ToolStarted>,
    ) -> impl Future<Output = Result<Answer, Error>> + Send;

    fn delete_chat(&self, chat: &ChatRef) -> impl Future<Output = Result<(), Error>> + Send;

    fn title_of(&self, chat_id: &str) -> impl Future<Output = Result<String, Error>> + Send;
}
