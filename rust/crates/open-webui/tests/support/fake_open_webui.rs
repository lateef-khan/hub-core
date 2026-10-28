use std::sync::atomic::{AtomicUsize, Ordering};
use std::sync::{Arc, Mutex};
use std::time::Duration;

use serde_json::{Value, json};
use wiremock::matchers::{method, path};
use wiremock::{Mock, MockServer, Request, Respond, ResponseTemplate};

use super::{Finish, TOKEN, json_reply};

/// Open WebUI with one saved chat, `chat-1`. It answers as v0.12.3 does for a caller that holds
/// an API key: a completion that names a socket session is answered at once and its reply goes
/// to the user's socket room, which an API key never joins, so the saved reply stays unfinished.
pub struct FakeOpenWebUi {
    pub server: MockServer,
    /// The saved chat record, as the chat calls answer it.
    chat: Arc<Mutex<Value>>,
    /// The body of every completion request.
    pub asked: Arc<Mutex<Vec<Value>>>,
}

struct Chat(Arc<Mutex<Value>>, Finish, Arc<AtomicUsize>);

struct Completion {
    chat: Arc<Mutex<Value>>,
    finish: Finish,
    asked: Arc<Mutex<Vec<Value>>>,
    delay: Duration,
}

struct SaveChat(Arc<Mutex<Value>>);

/// Sets `fields` on the reply message `reply_id` of the chat record.
fn finish_reply(record: &mut Value, reply_id: &str, fields: &Value) {
    let reply = &mut record["chat"]["history"]["messages"][reply_id];
    for (name, value) in fields.as_object().unwrap() {
        reply[name] = value.clone();
    }
    reply["done"] = json!(true);
}

impl FakeOpenWebUi {
    /// `chat` is the fixture the saved chat starts as.
    pub async fn start(chat: &str, finish: Finish) -> Self {
        Self::start_slow(chat, finish, Duration::ZERO).await
    }

    /// Like [`Self::start`], with a completion request that takes `delay` to return.
    pub async fn start_slow(chat: &str, finish: Finish, delay: Duration) -> Self {
        let server = MockServer::start().await;
        let record = Arc::new(Mutex::new(serde_json::from_str(chat).unwrap()));
        let asked = Arc::new(Mutex::new(Vec::new()));
        let reads = Arc::new(AtomicUsize::new(0));
        Mock::given(method("GET"))
            .and(path("/api/v1/chats/chat-1"))
            .respond_with(Chat(record.clone(), finish.clone(), reads.clone()))
            .mount(&server)
            .await;
        Mock::given(method("POST"))
            .and(path("/api/v1/chats/chat-1"))
            .respond_with(SaveChat(record.clone()))
            .mount(&server)
            .await;
        Mock::given(method("POST"))
            .and(path("/api/chat/completions"))
            .respond_with(Completion {
                chat: record.clone(),
                finish,
                asked: asked.clone(),
                delay,
            })
            .mount(&server)
            .await;
        Self {
            server,
            chat: record,
            asked,
        }
    }

    /// The saved chat's messages, oldest first, as (role, content).
    pub fn saved_turns(&self) -> Vec<(String, String)> {
        let record = self.chat.lock().unwrap();
        let history = &record["chat"]["history"];
        let mut turns = Vec::new();
        let mut at = history["currentId"].as_str().map(str::to_owned);
        while let Some(id) = at {
            let message = &history["messages"][&id];
            turns.push((
                message["role"].as_str().unwrap().to_owned(),
                message["content"].as_str().unwrap_or_default().to_owned(),
            ));
            at = message["parentId"].as_str().map(str::to_owned);
        }
        turns.reverse();
        turns
    }
}

impl Respond for Chat {
    fn respond(&self, _: &Request) -> ResponseTemplate {
        let mut record = self.0.lock().unwrap();
        if let Finish::OnTheSecondRead(fields) = &self.1 {
            // Only the reads after the request see a reply that is asked for and not done.
            if let Some(id) = pending_reply(&record)
                && self.2.fetch_add(1, Ordering::SeqCst) >= 1
            {
                finish_reply(&mut record, &id, fields);
            }
        }
        json_reply(200, record.to_string())
    }
}

/// The id of the reply that has been asked for and is not done.
fn pending_reply(record: &Value) -> Option<String> {
    let messages = record["chat"]["history"]["messages"].as_object()?;
    messages
        .iter()
        .find(|(_, message)| message["role"] == "assistant" && message["done"] == json!(false))
        .map(|(id, _)| id.clone())
}

impl Respond for SaveChat {
    fn respond(&self, request: &Request) -> ResponseTemplate {
        let body: Value = serde_json::from_slice(&request.body).unwrap();
        self.0.lock().unwrap()["chat"] = body["chat"].clone();
        json_reply(200, "{}")
    }
}

impl Respond for Completion {
    fn respond(&self, request: &Request) -> ResponseTemplate {
        let authorized = request
            .headers
            .get("authorization")
            .is_some_and(|value| value.as_bytes() == format!("Bearer {TOKEN}").as_bytes());
        if !authorized {
            return json_reply(401, r#"{"detail":"Not authenticated"}"#);
        }
        let body: Value = serde_json::from_slice(&request.body).unwrap();
        self.asked.lock().unwrap().push(body.clone());
        if body.get("session_id").is_some() {
            return json_reply(
                200,
                r#"{"status": true, "task_ids": ["task-1"], "chat_id": "chat-1"}"#,
            );
        }
        if let Finish::WithTheRequest(fields) = &self.finish {
            let mut record = self.chat.lock().unwrap();
            finish_reply(&mut record, body["id"].as_str().unwrap(), fields);
        }
        json_reply(200, "null").set_delay(self.delay)
    }
}
