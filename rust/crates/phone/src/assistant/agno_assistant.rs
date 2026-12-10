use std::collections::{BTreeMap, HashMap};
use std::sync::{Arc, Mutex, PoisonError};
use std::time::Duration;

use agno::AgnoClient;
use agno::models::{RunOptions, Session};
use tokio::sync::mpsc::UnboundedSender;

use super::forward::forward;
use super::{Answer, Assistant, AssistantError, SessionRef, ToolStarted};

/// An agent of the Hub's AgentOS, asked through the `agno` SDK in one session per call, signed
/// with the program's own key. The session's user is the call's title. Agno keeps its own
/// models, so the program asks no fallback agent.
#[derive(Debug, Clone)]
pub struct AgnoAssistant {
    client: AgnoClient,
    agent: String,
    wait: Duration,
    sessions: Arc<Mutex<HashMap<String, Session>>>,
}

impl AgnoAssistant {
    pub fn new(client: AgnoClient, agent: impl Into<String>, wait: Duration) -> Self {
        Self {
            client,
            agent: agent.into(),
            wait,
            sessions: Arc::default(),
        }
    }

    fn session(&self, session: &SessionRef) -> Result<Session, AssistantError> {
        self.sessions
            .lock()
            .unwrap_or_else(PoisonError::into_inner)
            .get(&session.id)
            .cloned()
            .ok_or(AssistantError::NoSession)
    }

    async fn run(
        &self,
        agent: &str,
        session: &SessionRef,
        question: &str,
        options: RunOptions<'_>,
        progress: UnboundedSender<ToolStarted>,
    ) -> Result<Answer, AssistantError> {
        let session = self.session(session)?;
        let answer = self
            .client
            .agents()
            .run(
                agent,
                &session,
                question,
                options,
                Some(forward(progress, |tool: agno::models::ToolStarted| {
                    tool.name
                })),
                self.wait,
            )
            .await?;
        Ok(Answer {
            text: answer.text,
            reply_id: answer.run_id,
        })
    }
}

impl Assistant for AgnoAssistant {
    async fn open_session(&self, title: &str) -> Result<SessionRef, AssistantError> {
        let session = Session::start(title);
        let found = SessionRef {
            id: session.id.clone(),
        };
        self.sessions
            .lock()
            .unwrap_or_else(PoisonError::into_inner)
            .insert(session.id.clone(), session);
        Ok(found)
    }

    async fn ask(
        &self,
        session: &SessionRef,
        _after: Option<&str>,
        question: &str,
        progress: UnboundedSender<ToolStarted>,
    ) -> Result<Answer, AssistantError> {
        self.run(
            &self.agent,
            session,
            question,
            RunOptions::default(),
            progress,
        )
        .await
    }

    fn fallback_agents(&self) -> Vec<String> {
        Vec::new()
    }

    async fn ask_as(
        &self,
        agent: &str,
        session: &SessionRef,
        _after: Option<&str>,
        question: &str,
        progress: UnboundedSender<ToolStarted>,
    ) -> Result<Answer, AssistantError> {
        self.run(agent, session, question, RunOptions::default(), progress)
            .await
    }

    async fn ask_with_variables(
        &self,
        session: &SessionRef,
        _after: Option<&str>,
        question: &str,
        variables: &BTreeMap<String, String>,
        progress: UnboundedSender<ToolStarted>,
    ) -> Result<Answer, AssistantError> {
        let options = RunOptions {
            metadata: Some(variables),
        };
        self.run(&self.agent, session, question, options, progress)
            .await
    }

    async fn close_session(&self, session: &SessionRef) -> Result<(), AssistantError> {
        let open = self
            .sessions
            .lock()
            .unwrap_or_else(PoisonError::into_inner)
            .remove(&session.id)
            .ok_or(AssistantError::NoSession)?;
        Ok(self.client.sessions().delete(&open).await?)
    }

    async fn title_of(&self, session_id: &str) -> Result<String, AssistantError> {
        self.sessions
            .lock()
            .unwrap_or_else(PoisonError::into_inner)
            .get(session_id)
            .map(|session| session.user.clone())
            .ok_or(AssistantError::NoSession)
    }
}
