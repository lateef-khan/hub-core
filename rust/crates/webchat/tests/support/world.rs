use secrecy::SecretString;
use std::sync::Arc;
use std::time::Duration;

use axum::Router;
use axum::body::Body;
use axum::http::Request;
use chatwoot::ChatwootClient;
use serde_json::{Value, json};
use tower::ServiceExt;
use url::Url;
use webchat::app::{App, AppOptions};
use webchat::webhook;
use wiremock::matchers::{method, path, path_regex};
use wiremock::{Mock, MockServer};

use super::{
    ACCOUNT, BOT_TOKEN, Call, FakeAssistant, HOURS_INBOX, STAFF_TOKEN, WEBSITE_INBOX, at, fixture,
    json_reply,
};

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
        Self::start_with_hours(fake, now, Some(HOURS_INBOX)).await
    }

    /// The same, with `hours_inbox` as the inbox whose working hours are the office hours.
    pub async fn start_with_hours(
        fake: FakeAssistant,
        now: &str,
        hours_inbox: Option<u64>,
    ) -> Self {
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
                SecretString::from(token),
                None,
            )
        };
        let now = at(now);
        let app = App::new(
            fake.clone(),
            client(STAFF_TOKEN),
            client(BOT_TOKEN),
            AppOptions {
                website_inbox: WEBSITE_INBOX,
                hours_inbox,
            },
            Arc::new(move || now),
            tokio_util::task::TaskTracker::new(),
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
