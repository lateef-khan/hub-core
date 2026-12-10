//! The model side: the call's session and the answers. The phone line is answered by an Open
//! WebUI model or by an agent of the Hub's AgentOS, as `OPENWEBUI_PHONE_MODEL` says. A trait,
//! so the tests can stand in for both.

mod agno_assistant;
mod answer;
mod assistant_error;
mod forward;
mod open_web_ui_assistant;
mod session_ref;
mod tool_started;

use std::collections::BTreeMap;
use std::future::Future;

use tokio::sync::mpsc::UnboundedSender;

pub use agno_assistant::AgnoAssistant;
pub use answer::Answer;
pub use assistant_error::AssistantError;
pub use open_web_ui_assistant::OpenWebUiAssistant;
pub use session_ref::SessionRef;
pub use tool_started::ToolStarted;

/// Everything the program asks of whoever answers the phone line.
pub trait Assistant: Send + Sync + 'static {
    /// The session titled `title`, made empty when there is none.
    fn open_session(
        &self,
        title: &str,
    ) -> impl Future<Output = Result<SessionRef, AssistantError>> + Send;

    /// Asks and waits for the answer. The question goes under the reply `after`, or at the start
    /// of the session when that is `None`; an Agno session has one line of runs, so Agno takes
    /// no `after`. `progress` hears each tool the model starts.
    fn ask(
        &self,
        session: &SessionRef,
        after: Option<&str>,
        question: &str,
        progress: UnboundedSender<ToolStarted>,
    ) -> impl Future<Output = Result<Answer, AssistantError>> + Send;

    /// The ids of the agents asked, in this order, when the model of [`Assistant::ask`] failed:
    /// copies of it on other base models. Empty when none is set.
    fn fallback_agents(&self) -> Vec<String>;

    /// Like [`Assistant::ask`], to the agent `agent` (one of [`Assistant::fallback_agents`])
    /// instead of the usual one.
    fn ask_as(
        &self,
        agent: &str,
        session: &SessionRef,
        after: Option<&str>,
        question: &str,
        progress: UnboundedSender<ToolStarted>,
    ) -> impl Future<Output = Result<Answer, AssistantError>> + Send;

    /// Like [`Assistant::ask`], with hidden variables, which reach the model's filters or the
    /// agent's hooks and tools, and never the model.
    fn ask_with_variables(
        &self,
        session: &SessionRef,
        after: Option<&str>,
        question: &str,
        variables: &BTreeMap<String, String>,
        progress: UnboundedSender<ToolStarted>,
    ) -> impl Future<Output = Result<Answer, AssistantError>> + Send;

    /// Deletes the session and what was said in it.
    fn close_session(
        &self,
        session: &SessionRef,
    ) -> impl Future<Output = Result<(), AssistantError>> + Send;

    /// The title the session was opened with.
    fn title_of(
        &self,
        session_id: &str,
    ) -> impl Future<Output = Result<String, AssistantError>> + Send;
}
