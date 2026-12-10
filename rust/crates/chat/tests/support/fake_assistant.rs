use std::collections::{HashMap, VecDeque};
use std::sync::atomic::{AtomicUsize, Ordering};
use std::sync::{Arc, Mutex};

use chat::assistant::{Assistant, AssistantError, SeedLine, SessionRef};
use hub_settings::Answerer;

use super::Reply;

#[derive(Default)]
struct FakeState {
    /// conversation -> session id
    sessions: Mutex<HashMap<u64, String>>,
    /// session ids that are not a conversation's
    foreign: Mutex<Vec<String>>,
    created: Mutex<Vec<(u64, Vec<SeedLine>)>>,
    asked: Mutex<Vec<(String, String)>>,
    answerers: Mutex<Vec<Answerer>>,
    script: Mutex<VecDeque<Reply>>,
    running: AtomicUsize,
    most_running: AtomicUsize,
}

/// Whoever answers, as far as the program uses it. An ask not scripted answers
/// `answer to: <question>`.
#[derive(Clone, Default)]
pub struct FakeAssistant(Arc<FakeState>);

impl FakeAssistant {
    pub fn with_session(self, conversation: u64, id: &str) -> Self {
        self.0
            .sessions
            .lock()
            .unwrap()
            .insert(conversation, id.to_owned());
        self
    }

    /// A session that is not a Chatwoot conversation's, such as a staff member's own chat.
    pub fn with_foreign_session(self, id: &str) -> Self {
        self.0.foreign.lock().unwrap().push(id.to_owned());
        self
    }

    pub fn script(self, replies: Vec<Reply>) -> Self {
        *self.0.script.lock().unwrap() = replies.into();
        self
    }

    pub fn created(&self) -> Vec<(u64, Vec<SeedLine>)> {
        self.0.created.lock().unwrap().clone()
    }

    /// (session id, question) of every ask, in the order they began.
    pub fn asked(&self) -> Vec<(String, String)> {
        self.0.asked.lock().unwrap().clone()
    }

    /// Who was asked, in the order the asks began.
    pub fn asked_answerers(&self) -> Vec<Answerer> {
        self.0.answerers.lock().unwrap().clone()
    }

    pub fn most_asks_at_once(&self) -> usize {
        self.0.most_running.load(Ordering::SeqCst)
    }
}

impl Assistant for FakeAssistant {
    async fn find_session(
        &self,
        _answerer: &Answerer,
        conversation: u64,
    ) -> Result<Option<SessionRef>, AssistantError> {
        Ok(self
            .0
            .sessions
            .lock()
            .unwrap()
            .get(&conversation)
            .map(|id| SessionRef { id: id.clone() }))
    }

    async fn start_session(
        &self,
        _answerer: &Answerer,
        conversation: u64,
        seed: Vec<SeedLine>,
    ) -> Result<SessionRef, AssistantError> {
        let id = format!("chat-{conversation}");
        self.0
            .sessions
            .lock()
            .unwrap()
            .insert(conversation, id.clone());
        self.0.created.lock().unwrap().push((conversation, seed));
        Ok(SessionRef { id })
    }

    async fn ask(
        &self,
        answerer: &Answerer,
        session: &SessionRef,
        question: &str,
    ) -> Result<String, AssistantError> {
        self.0
            .asked
            .lock()
            .unwrap()
            .push((session.id.clone(), question.to_owned()));
        self.0.answerers.lock().unwrap().push(answerer.clone());
        let now = self.0.running.fetch_add(1, Ordering::SeqCst) + 1;
        self.0.most_running.fetch_max(now, Ordering::SeqCst);
        let reply = self.0.script.lock().unwrap().pop_front();
        let result = match reply {
            Some(reply) => {
                tokio::time::sleep(reply.delay).await;
                reply.result
            }
            None => Ok(format!("answer to: {question}")),
        };
        self.0.running.fetch_sub(1, Ordering::SeqCst);
        result
    }

    async fn conversation_of(&self, session_id: &str) -> Result<Option<u64>, AssistantError> {
        if self
            .0
            .foreign
            .lock()
            .unwrap()
            .iter()
            .any(|id| id == session_id)
        {
            return Ok(None);
        }
        self.0
            .sessions
            .lock()
            .unwrap()
            .iter()
            .find(|(_, id)| id.as_str() == session_id)
            .map(|(conversation, _)| Some(*conversation))
            .ok_or_else(|| {
                AssistantError::from(open_webui::Error::Api {
                    status: 404,
                    body: "chat not found".into(),
                })
            })
    }
}
