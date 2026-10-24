use std::collections::{HashMap, VecDeque};
use std::sync::atomic::{AtomicUsize, Ordering};
use std::sync::{Arc, Mutex};
use std::time::Duration;

use glue::assistant::Assistant;
use open_webui::Error;
use open_webui::models::{Answer, ChatRef, SeedMessage};

use super::Reply;

#[derive(Default)]
struct FakeState {
    /// title -> chat id
    chats: Mutex<HashMap<String, String>>,
    created: Mutex<Vec<(String, Vec<SeedMessage>)>>,
    asked: Mutex<Vec<(String, String)>>,
    script: Mutex<VecDeque<Reply>>,
    sweeps: Mutex<Vec<(String, Duration)>>,
    running: AtomicUsize,
    most_running: AtomicUsize,
}

/// Open WebUI, as far as the program uses it. An ask not scripted answers `answer to: <question>`.
#[derive(Clone, Default)]
pub struct FakeAssistant(Arc<FakeState>);

impl FakeAssistant {
    pub fn with_chat(self, title: &str, id: &str) -> Self {
        self.0
            .chats
            .lock()
            .unwrap()
            .insert(title.to_owned(), id.to_owned());
        self
    }

    pub fn script(self, replies: Vec<Reply>) -> Self {
        *self.0.script.lock().unwrap() = replies.into();
        self
    }

    pub fn created(&self) -> Vec<(String, Vec<SeedMessage>)> {
        self.0.created.lock().unwrap().clone()
    }

    /// (chat id, question) of every ask, in the order they began.
    pub fn asked(&self) -> Vec<(String, String)> {
        self.0.asked.lock().unwrap().clone()
    }

    pub fn most_asks_at_once(&self) -> usize {
        self.0.most_running.load(Ordering::SeqCst)
    }

    pub fn sweeps(&self) -> Vec<(String, Duration)> {
        self.0.sweeps.lock().unwrap().clone()
    }
}

impl Assistant for FakeAssistant {
    async fn find_chat(&self, title: &str) -> Result<Option<ChatRef>, Error> {
        Ok(self
            .0
            .chats
            .lock()
            .unwrap()
            .get(title)
            .map(|id| ChatRef { id: id.clone() }))
    }

    async fn create_chat(&self, title: &str, seed: Vec<SeedMessage>) -> Result<ChatRef, Error> {
        let id = format!("chat-{}", title.trim_start_matches("chatwoot:"));
        self.0
            .chats
            .lock()
            .unwrap()
            .insert(title.to_owned(), id.clone());
        self.0
            .created
            .lock()
            .unwrap()
            .push((title.to_owned(), seed));
        Ok(ChatRef { id })
    }

    async fn ask(&self, chat: &ChatRef, question: &str) -> Result<Answer, Error> {
        self.0
            .asked
            .lock()
            .unwrap()
            .push((chat.id.clone(), question.to_owned()));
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
        result.map(|text| Answer { text })
    }

    async fn title_of(&self, chat_id: &str) -> Result<String, Error> {
        self.0
            .chats
            .lock()
            .unwrap()
            .iter()
            .find(|(_, id)| id.as_str() == chat_id)
            .map(|(title, _)| title.clone())
            .ok_or_else(|| Error::Api {
                status: 404,
                body: "chat not found".into(),
            })
    }

    async fn sweep(&self, prefix: &str, idle: Duration) -> Result<usize, Error> {
        self.0
            .sweeps
            .lock()
            .unwrap()
            .push((prefix.to_owned(), idle));
        Ok(0)
    }
}
