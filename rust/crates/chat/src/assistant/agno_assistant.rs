use std::collections::HashMap;
use std::sync::{Arc, Mutex, PoisonError};
use std::time::{Duration, Instant};

use agno::models::{RunOptions, Session};
use agno::{AgnoClient, Error};

use super::agno_session::AgnoSession;
use super::{SeedLine, SessionRef};

/// The session's user in Agno: this and the Chatwoot conversation id.
const USER_PREFIX: &str = "chatwoot:";

/// The agents of the Hub's AgentOS, asked through the `agno` SDK in one session per
/// conversation, signed with the program's own key.
///
/// The program keeps the sessions it opened, so one that it does not know after a restart is
/// opened again with what was said before. A session idle for longer than `idle` is deleted in
/// Agno, as Open WebUI's sweep deletes an idle chat.
#[derive(Debug, Clone)]
pub struct AgnoAssistant {
    client: AgnoClient,
    wait: Duration,
    idle: Duration,
    sessions: Arc<Mutex<HashMap<u64, AgnoSession>>>,
}

impl AgnoAssistant {
    pub fn new(client: AgnoClient, wait: Duration, idle: Duration) -> Self {
        Self {
            client,
            wait,
            idle,
            sessions: Arc::default(),
        }
    }

    /// The conversation's open session. Deletes the sessions idle for too long first.
    pub fn find_session(&self, conversation: u64) -> Option<SessionRef> {
        let mut sessions = self.sessions();
        let idle: Vec<u64> = sessions
            .iter()
            .filter(|(_, open)| open.used.elapsed() > self.idle)
            .map(|(conversation, _)| *conversation)
            .collect();
        for gone in idle {
            if let Some(open) = sessions.remove(&gone) {
                self.delete(open.session);
            }
        }
        sessions.get(&conversation).map(|open| SessionRef {
            id: open.session.id.clone(),
        })
    }

    /// Opens a session for the conversation. Agno makes it on its first run, which also tells
    /// the agent `seed`.
    pub fn start_session(&self, conversation: u64, seed: Vec<SeedLine>) -> SessionRef {
        let session = Session::start(format!("{USER_PREFIX}{conversation}"));
        let found = SessionRef {
            id: session.id.clone(),
        };
        let open = AgnoSession {
            session,
            seed,
            used: Instant::now(),
        };
        if let Some(earlier) = self.sessions().insert(conversation, open) {
            self.delete(earlier.session);
        }
        found
    }

    /// Asks `agent` in the session and waits for its answer. The first question carries what
    /// was said before the session opened.
    pub async fn ask(
        &self,
        agent: &str,
        session: &SessionRef,
        question: &str,
    ) -> Result<Option<String>, Error> {
        let Some((conversation, open, seed)) = self.take_seed(&session.id) else {
            return Ok(None);
        };
        let message = with_earlier(&seed, question);
        let answer = self
            .client
            .agents()
            .run(
                agent,
                &open,
                &message,
                RunOptions::default(),
                None,
                self.wait,
            )
            .await;
        if answer.is_err() && !seed.is_empty() {
            self.give_back(conversation, &session.id, seed);
        }
        Ok(Some(answer?.text))
    }

    /// The conversation of the session `session_id`, when the program opened it.
    pub fn conversation_of(&self, session_id: &str) -> Option<u64> {
        self.sessions()
            .iter()
            .find(|(_, open)| open.session.id == session_id)
            .map(|(conversation, _)| *conversation)
    }

    /// Marks the session used, and takes its seed, which is told only once.
    fn take_seed(&self, session_id: &str) -> Option<(u64, Session, Vec<SeedLine>)> {
        let mut sessions = self.sessions();
        let (conversation, open) = sessions
            .iter_mut()
            .find(|(_, open)| open.session.id == session_id)?;
        open.used = Instant::now();
        let taken = (
            *conversation,
            open.session.clone(),
            std::mem::take(&mut open.seed),
        );
        drop(sessions);
        Some(taken)
    }

    /// Keeps the seed of a first question that got no answer, for the next one.
    fn give_back(&self, conversation: u64, session_id: &str, seed: Vec<SeedLine>) {
        if let Some(open) = self.sessions().get_mut(&conversation)
            && open.session.id == session_id
        {
            open.seed = seed;
        }
    }

    fn delete(&self, session: Session) {
        let client = self.client.clone();
        tokio::spawn(async move {
            if let Err(error) = client.sessions().delete(&session).await {
                tracing::warn!(user = session.user, %error, "could not delete an idle Agno session");
            }
        });
    }

    fn sessions(&self) -> std::sync::MutexGuard<'_, HashMap<u64, AgnoSession>> {
        self.sessions.lock().unwrap_or_else(PoisonError::into_inner)
    }
}

/// The question, after what was said before the session opened, if anything was.
fn with_earlier(seed: &[SeedLine], question: &str) -> String {
    if seed.is_empty() {
        return question.to_owned();
    }
    let earlier: Vec<String> = seed
        .iter()
        .map(|line| match line {
            SeedLine::Visitor(text) => format!("Visitor: {text}"),
            SeedLine::Team(text) => format!("Us: {text}"),
        })
        .collect();
    format!(
        "The conversation so far:\n{}\n\nThe visitor's new message:\n{question}",
        earlier.join("\n")
    )
}
