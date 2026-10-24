#![allow(dead_code)] // each test file uses part of this
//! A web chat program wired to a Chatwoot that wiremock plays and an Open WebUI that a fake plays.

use std::collections::{HashMap, VecDeque};
use std::sync::atomic::{AtomicUsize, Ordering};
use std::sync::{Arc, Mutex};
use std::time::Duration;

use axum::Router;
use axum::body::Body;
use axum::http::Request;
use chatwoot::{ChatwootClient, Secret};
use chrono::{DateTime, Utc};
use glue::app::{App, AppOptions};
use glue::assistant::Assistant;
use glue::webhook;
use open_webui::Error;
use open_webui::models::{Answer, ChatRef, SeedMessage};
use serde_json::{Value, json};
use tower::ServiceExt;
use url::Url;
use wiremock::matchers::{method, path, path_regex};
use wiremock::{Mock, MockServer, ResponseTemplate};

pub const ACCOUNT: u64 = 7;
pub const STAFF_TOKEN: &str = "admin-token";
pub const BOT_TOKEN: &str = "bot-token";
pub const HOURS_INBOX: u64 = 3;

pub fn fixture(name: &str) -> String {
    std::fs::read_to_string(format!("tests/fixtures/{name}.json")).unwrap()
}

pub fn json_reply(status: u16, body: impl Into<String>) -> ResponseTemplate {
    ResponseTemplate::new(status).set_body_raw(body.into(), "application/json")
}

pub fn at(time: &str) -> DateTime<Utc> {
    time.parse().unwrap()
}

/// What the fake does for one `ask`.
pub struct Reply {
    pub delay: Duration,
    pub result: Result<String, Error>,
}

impl Reply {
    pub fn text(text: &str) -> Self {
        Self {
            delay: Duration::ZERO,
            result: Ok(text.to_owned()),
        }
    }

    pub fn slow(text: &str, delay: Duration) -> Self {
        Self {
            delay,
            result: Ok(text.to_owned()),
        }
    }

    pub fn failing(error: Error) -> Self {
        Self {
            delay: Duration::ZERO,
            result: Err(error),
        }
    }
}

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

pub struct World {
    pub chatwoot: MockServer,
    pub fake: FakeAssistant,
    pub app: Arc<App<FakeAssistant>>,
    router: Router,
}

impl World {
    /// A program whose clock reads `now`. The Chatwoot mock answers the typing dots, the
    /// posting of a message and a pending conversation; a test mounts the rest.
    pub async fn start(fake: FakeAssistant, now: &str) -> Self {
        let chatwoot = MockServer::start().await;
        // Below the default priority, so a test's own conversation answer wins.
        Mock::given(method("GET"))
            .and(path_regex(r"^/api/v1/accounts/7/conversations/\d+$"))
            .respond_with(json_reply(200, fixture("conversation_shown")))
            .with_priority(10)
            .mount(&chatwoot)
            .await;
        Mock::given(method("POST"))
            .and(path_regex(
                r"^/api/v1/accounts/7/conversations/\d+/toggle_typing_status$",
            ))
            .respond_with(json_reply(200, "{}"))
            .mount(&chatwoot)
            .await;
        Mock::given(method("POST"))
            .and(path_regex(
                r"^/api/v1/accounts/7/conversations/\d+/messages$",
            ))
            .respond_with(json_reply(200, fixture("message_created")))
            .mount(&chatwoot)
            .await;

        let client = |token: &str| {
            ChatwootClient::new(
                Url::parse(&chatwoot.uri()).unwrap(),
                ACCOUNT,
                Secret::new(token),
                None,
            )
        };
        let now = at(now);
        let app = App::new(
            fake.clone(),
            client(STAFF_TOKEN),
            client(BOT_TOKEN),
            AppOptions {
                hours_inbox: Some(HOURS_INBOX),
                chat_idle: Duration::from_secs(3600),
            },
            Arc::new(move || now),
        );
        let router = webhook::router(app.clone());
        Self {
            chatwoot,
            fake,
            app,
            router,
        }
    }

    /// Mounts a Chatwoot answer.
    pub async fn mount(&self, verb: &str, route: &str, status: u16, body: impl Into<String>) {
        Mock::given(method(verb))
            .and(path(format!("/api/v1/accounts/{ACCOUNT}/{route}")))
            .respond_with(json_reply(status, body))
            .mount(&self.chatwoot)
            .await;
    }

    pub async fn webhook(&self, event: Value) -> u16 {
        self.post("/chatwoot", event).await.0
    }

    /// The tool call the Open WebUI tool makes; the answer's `result`.
    pub async fn tool(&self, chat_id: &str, name: &str, args: Value) -> Value {
        let (status, body) = self
            .post(
                "/tool",
                json!({ "chat_id": chat_id, "name": name, "args": args }),
            )
            .await;
        assert_eq!(status, 200);
        body["result"].clone()
    }

    async fn post(&self, route: &str, body: Value) -> (u16, Value) {
        let response = self
            .router
            .clone()
            .oneshot(
                Request::post(route)
                    .header("content-type", "application/json")
                    .body(Body::from(body.to_string()))
                    .unwrap(),
            )
            .await
            .unwrap();
        let status = response.status().as_u16();
        let bytes = axum::body::to_bytes(response.into_body(), usize::MAX)
            .await
            .unwrap();
        (
            status,
            serde_json::from_slice(&bytes).unwrap_or(Value::Null),
        )
    }

    /// Every call Chatwoot received: (method, path after the account, token, body).
    pub async fn calls(&self) -> Vec<Call> {
        let prefix = format!("/api/v1/accounts/{ACCOUNT}/");
        self.chatwoot
            .received_requests()
            .await
            .unwrap()
            .into_iter()
            .map(|request| Call {
                method: request.method.to_string(),
                route: request.url.path().trim_start_matches(&prefix).to_owned(),
                query: request.url.query().unwrap_or_default().to_owned(),
                token: request
                    .headers
                    .get("api_access_token")
                    .map(|value| value.to_str().unwrap().to_owned())
                    .unwrap_or_default(),
                body: serde_json::from_slice(&request.body).unwrap_or(Value::Null),
            })
            .collect()
    }

    /// The messages posted to a conversation, as (token, body), oldest first.
    pub async fn posted_messages(&self, conversation: u64) -> Vec<(String, Value)> {
        let route = format!("conversations/{conversation}/messages");
        self.calls()
            .await
            .into_iter()
            .filter(|call| call.method == "POST" && call.route == route)
            .map(|call| (call.token, call.body))
            .collect()
    }

    /// Waits until `count` messages are posted to the conversation.
    pub async fn wait_for_messages(&self, conversation: u64, count: usize) -> Vec<(String, Value)> {
        for _ in 0..500 {
            let posted = self.posted_messages(conversation).await;
            if posted.len() >= count {
                return posted;
            }
            tokio::time::sleep(Duration::from_millis(10)).await;
        }
        panic!("fewer than {count} messages were posted");
    }
}

#[derive(Debug, Clone)]
pub struct Call {
    pub method: String,
    pub route: String,
    pub query: String,
    pub token: String,
    pub body: Value,
}

/// A Chatwoot `message_created` webhook for a conversation.
pub fn message_event(
    conversation: u64,
    status: &str,
    message: u64,
    message_type: &str,
    content: &str,
) -> Value {
    json!({
        "event": "message_created",
        "id": message,
        "content": content,
        "message_type": message_type,
        "conversation": { "id": conversation, "status": status },
    })
}
