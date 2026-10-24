mod support;

use std::sync::Arc;

use axum::Router;
use axum::body::Body;
use axum::http::Request;
use chatwoot::{ChatwootClient, Secret};
use chrono::{DateTime, Utc};
use serde_json::{Value, json};
use sideband::app::{App, AppOptions};
use sideband::call::Call;
use sideband::sip::OpenAiSessions;
use sideband::tools;
use support::{FakeAssistant, appends, fixture, line};
use tokio::sync::mpsc;
use tower::ServiceExt;
use url::Url;
use wiremock::matchers::{method, path};
use wiremock::{Mock, MockServer, ResponseTemplate};

struct World {
    router: Router,
    voice: support::Line,
    chatwoot: MockServer,
}

impl World {
    /// A program with one call, `k1`, whose chat is `chat-k1`. The clock reads `now`.
    async fn start(now: &str) -> Self {
        let chatwoot = MockServer::start().await;
        Mock::given(method("GET"))
            .and(path("/api/v1/accounts/2/inboxes/3"))
            .respond_with(
                ResponseTemplate::new(200).set_body_raw(fixture("inbox_hours"), "application/json"),
            )
            .mount(&chatwoot)
            .await;
        let now: DateTime<Utc> = now.parse().unwrap();
        let app = App::new(
            FakeAssistant::default().with_chat("call:k1", "chat-k1"),
            Arc::new(OpenAiSessions::new(open_webui::Secret::new("sk"))),
            ChatwootClient::new(
                Url::parse(&chatwoot.uri()).unwrap(),
                2,
                Secret::new("staff"),
                None,
            ),
            AppOptions {
                phone_inbox: 1,
                hours_inbox: Some(3),
                instructions: String::new(),
                greeting: String::new(),
                fallback_number: "+12015550100".into(),
            },
            "whsec_MfKQ9r8GKYqrTwjUPD8ILPZIo2LaLaSw",
            Arc::new(move || now),
        )
        .unwrap();
        let mut voice = line();
        let (desk, _unread) = mpsc::unbounded_channel();
        let outbox = std::mem::replace(&mut voice.connection, line().connection).outbox;
        let call = Call::new(
            "k1".into(),
            outbox,
            desk,
            Arc::new(support::FakeLeg::default()),
        );
        app.add_call(call).await;
        Self {
            router: tools::router(app),
            voice,
            chatwoot,
        }
    }

    async fn tool(&self, chat_id: &str, name: &str, args: Value) -> Value {
        let response = self
            .router
            .clone()
            .oneshot(
                Request::post("/tool")
                    .header("content-type", "application/json")
                    .body(Body::from(
                        json!({ "chat_id": chat_id, "name": name, "args": args }).to_string(),
                    ))
                    .unwrap(),
            )
            .await
            .unwrap();
        assert_eq!(response.status(), 200);
        let bytes = axum::body::to_bytes(response.into_body(), usize::MAX)
            .await
            .unwrap();
        serde_json::from_slice::<Value>(&bytes).unwrap()["result"].clone()
    }

    fn sent(&mut self) -> Vec<Value> {
        let mut frames = Vec::new();
        while let Ok(frame) = self.voice.frames.try_recv() {
            frames.push(serde_json::from_str(&frame).unwrap());
        }
        frames
    }
}

#[tokio::test]
async fn plans_are_numbered_and_sent_to_the_voice_with_no_delegation() {
    let mut world = World::start("2026-10-26T15:00:00Z").await;

    let first = world
        .tool("chat-k1", "plan", json!({ "text": "Ask for the model." }))
        .await;
    world
        .tool(
            "chat-k1",
            "plan",
            json!({ "text": "Then look up the part." }),
        )
        .await;

    assert_eq!(first, "The plan is sent to the voice.");
    assert_eq!(
        appends(&world.sent()),
        [
            (
                "session.thinking.append".to_owned(),
                None,
                "Plan 1. This replaces every earlier plan.\nAsk for the model.".to_owned()
            ),
            (
                "session.thinking.append".to_owned(),
                None,
                "Plan 2. This replaces every earlier plan.\nThen look up the part.".to_owned()
            ),
        ]
    );
}

// 2026-10-24 is a Saturday; the hours inbox is closed on Saturday and Sunday and opens Monday at 09:00
// in Chicago (the experiment's run).
#[tokio::test]
async fn business_hours_answer_the_office_hours_json() {
    let world = World::start("2026-10-24T15:00:00Z").await;

    let answer = world.tool("chat-k1", "business_hours", json!({})).await;

    let hours: Value = serde_json::from_str(answer.as_str().unwrap()).unwrap();
    assert_eq!(
        hours,
        json!({
            "open": false,
            "time_zone": "America/Chicago",
            "now": "Saturday 10:00",
            "today": "closed",
            "next_opening": "Monday 2026-10-26 09:00",
        })
    );
    let _ = &world.chatwoot;
}

#[tokio::test]
async fn a_chat_that_is_not_a_call_gets_a_plain_failure() {
    let world = World::start("2026-10-26T15:00:00Z").await;

    let answer = world
        .tool("chat-other", "plan", json!({ "text": "x" }))
        .await;

    assert!(
        answer.as_str().unwrap().starts_with("The tool failed: "),
        "{answer}"
    );
}

#[tokio::test]
async fn an_unknown_tool_is_named() {
    let world = World::start("2026-10-26T15:00:00Z").await;

    let answer = world.tool("chat-k1", "dial_mars", json!({})).await;

    assert_eq!(answer, "Unknown tool dial_mars.");
}

#[tokio::test]
async fn a_plan_with_no_text_says_so() {
    let world = World::start("2026-10-26T15:00:00Z").await;

    let answer = world.tool("chat-k1", "plan", json!({})).await;

    assert_eq!(answer, "The tool failed: the plan text is missing");
}
