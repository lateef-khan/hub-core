//! The model side: the chats and the answers. A trait, so the tests can stand in for Open WebUI.

mod open_web_ui_assistant;

use std::future::Future;
use std::time::Duration;

use open_webui::Error;
use open_webui::models::{Answer, ChatRef, ToolStarted};
use tokio::sync::mpsc::UnboundedSender;

pub use open_web_ui_assistant::OpenWebUiAssistant;

/// Everything the program asks of Open WebUI.
pub trait Assistant: Send + Sync + 'static {
    /// The chat with exactly this title, made empty when there is none.
    fn open_chat(&self, title: &str) -> impl Future<Output = Result<ChatRef, Error>> + Send;

    /// Asks the model and waits for its answer. `progress` hears each tool the model starts.
    fn ask(
        &self,
        chat: &ChatRef,
        question: &str,
        progress: UnboundedSender<ToolStarted>,
    ) -> impl Future<Output = Result<Answer, Error>> + Send;

    fn delete_chat(&self, chat: &ChatRef) -> impl Future<Output = Result<(), Error>> + Send;

    fn title_of(&self, chat_id: &str) -> impl Future<Output = Result<String, Error>> + Send;

    /// Deletes the chats whose title starts with `prefix` and that were idle longer than
    /// `idle`; returns how many went.
    fn sweep(
        &self,
        prefix: &str,
        idle: Duration,
    ) -> impl Future<Output = Result<usize, Error>> + Send;
}
