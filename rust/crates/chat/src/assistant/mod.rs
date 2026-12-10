//! The model side: the sessions and the answers. Each chat inbox is answered by an Open WebUI
//! model or by an agent of the Hub's AgentOS, as the inbox file says. A trait, so the tests can
//! stand in for both.

mod agno_assistant;
mod agno_session;
mod assistant_error;
mod assistants;
mod open_web_ui_assistant;
mod seed_line;
mod session_ref;

use std::future::Future;

use hub_settings::Answerer;

pub use agno_assistant::AgnoAssistant;
pub use assistant_error::AssistantError;
pub use assistants::Assistants;
pub use open_web_ui_assistant::OpenWebUiAssistant;
pub(crate) use open_web_ui_assistant::TITLE_PREFIX;
pub use seed_line::SeedLine;
pub use session_ref::SessionRef;

/// Everything the program asks of whoever answers a conversation.
pub trait Assistant: Send + Sync + 'static {
    /// The open session of the Chatwoot conversation `conversation` with `answerer`, if there is
    /// one.
    fn find_session(
        &self,
        answerer: &Answerer,
        conversation: u64,
    ) -> impl Future<Output = Result<Option<SessionRef>, AssistantError>> + Send;

    /// Opens a session for the conversation that knows `seed`, what was said before, oldest
    /// first.
    fn start_session(
        &self,
        answerer: &Answerer,
        conversation: u64,
        seed: Vec<SeedLine>,
    ) -> impl Future<Output = Result<SessionRef, AssistantError>> + Send;

    /// Asks `answerer` in the session and waits for the answer's text.
    fn ask(
        &self,
        answerer: &Answerer,
        session: &SessionRef,
        question: &str,
    ) -> impl Future<Output = Result<String, AssistantError>> + Send;

    /// The Chatwoot conversation of the session `session_id`, or none when the session is not a
    /// conversation's.
    fn conversation_of(
        &self,
        session_id: &str,
    ) -> impl Future<Output = Result<Option<u64>, AssistantError>> + Send;
}
