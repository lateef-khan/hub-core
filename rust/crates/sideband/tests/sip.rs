mod support;

use std::sync::Arc;
use std::time::Duration;

use axum::Router;
use axum::body::Body;
use axum::http::{HeaderMap, HeaderValue, Request};
use chatwoot::{ChatwootClient, Secret};
use chrono::Utc;
use serde_json::{Value, json};
use sideband::app::{App, AppOptions};
use sideband::sip;
use standardwebhooks::Webhook;
use support::{FakeAssistant, FakeSessions, line};
use tower::ServiceExt;
use url::Url;
use wiremock::matchers::{body_json, header, method, path};
use wiremock::{Mock, MockServer, ResponseTemplate};

// The signing secret and the message of the Standard Webhooks specification.
const SECRET: &str = "whsec_MfKQ9r8GKYqrTwjUPD8ILPZIo2LaLaSw";
const SPEC_ID: &str = "msg_p5jXN8AQM9LWM0D4loKWxJek";
const SPEC_TIMESTAMP: i64 = 1_614_265_330;
const SPEC_BODY: &[u8] = br#"{"test": 2432232314}"#;
const SPEC_SIGNATURE: &str = "v1,g0hM9SsE+OTPJTGt/tmIKtSyZlE3uFJELVlNIOLJ1OE=";

#[test]
fn signature_spec_example() {
    let webhook = Webhook::new(SECRET).unwrap();

    assert_eq!(
        webhook.sign(SPEC_ID, SPEC_TIMESTAMP, SPEC_BODY).unwrap(),
        SPEC_SIGNATURE
    );
    assert_ne!(
        webhook
            .sign(SPEC_ID, SPEC_TIMESTAMP, br#"{"test": 1}"#)
            .unwrap(),
        SPEC_SIGNATURE
    );
}

struct World {
    sessions: Arc<FakeSessions>,
    assistant: FakeAssistant,
    app: Arc<App<FakeAssistant>>,
    router: Router,
    /// What the test holds of the live session: the voice's events and the frames sent to it.
    voice: Option<support::Line>,
}

impl World {
    fn start() -> Self {
        let mut voice = line();
        let connection = std::mem::replace(&mut voice.connection, support::line().connection);
        let sessions = Arc::new(FakeSessions::with_connection(connection));
        let assistant = FakeAssistant::default();
        // No Chatwoot listens here: the writer logs that it has no conversation and goes on.
        let chatwoot = ChatwootClient::new(
            Url::parse("http://127.0.0.1:9").unwrap(),
            1,
            Secret::new("staff"),
            None,
        );
        let app = App::new(
            assistant.clone(),
            sessions.clone(),
            chatwoot,
            AppOptions {
                phone_inbox: 2,
                hours_inbox: None,
                instructions: "You answer the phone.".into(),
                greeting: "Thanks for calling.".into(),
                fallback_number: "+12015550100".into(),
            },
            SECRET,
            Arc::new(Utc::now),
        )
        .unwrap();
        Self {
            sessions,
            assistant,
            router: sip::router(app.clone()),
            app,
            voice: Some(voice),
        }
    }

    /// A webhook delivery, signed at the current time with the given webhook id.
    async fn deliver(&self, webhook_id: &str, body: &Value) -> u16 {
        let body = body.to_string();
        let timestamp = Utc::now().timestamp();
        let signature = Webhook::new(SECRET)
            .unwrap()
            .sign(webhook_id, timestamp, body.as_bytes())
            .unwrap();
        self.send(webhook_id, &timestamp.to_string(), &signature, body)
            .await
    }

    async fn send(&self, id: &str, timestamp: &str, signature: &str, body: String) -> u16 {
        let mut headers = HeaderMap::new();
        headers.insert("webhook-id", HeaderValue::from_str(id).unwrap());
        headers.insert(
            "webhook-timestamp",
            HeaderValue::from_str(timestamp).unwrap(),
        );
        headers.insert(
            "webhook-signature",
            HeaderValue::from_str(signature).unwrap(),
        );
        let mut request = Request::post("/webhook").body(Body::from(body)).unwrap();
        *request.headers_mut() = headers;
        self.router
            .clone()
            .oneshot(request)
            .await
            .unwrap()
            .status()
            .as_u16()
    }
}

fn incoming(call_id: &str) -> Value {
    json!({
        "type": "realtime.call.incoming",
        "data": {
            "call_id": call_id,
            "sip_headers": [
                { "name": "From", "value": "<sip:+12015550142@atlanta.example.com>;tag=1928301774" },
                { "name": "X-GoTo-Call-Id", "value": "9f2a" },
            ],
        },
    })
}

async fn until<T>(mut check: impl FnMut() -> Option<T>) -> T {
    for _ in 0..500 {
        if let Some(found) = check() {
            return found;
        }
        tokio::time::sleep(Duration::from_millis(10)).await;
    }
    panic!("it did not happen");
}

#[tokio::test]
async fn a_webhook_with_a_wrong_signature_is_refused() {
    let world = World::start();
    let body = incoming("call_1").to_string();
    let timestamp = Utc::now().timestamp().to_string();

    let status = world
        .send(
            "msg_1",
            &timestamp,
            "v1,AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA=",
            body,
        )
        .await;

    assert_eq!(status, 401);
    tokio::time::sleep(Duration::from_millis(50)).await;
    assert!(world.sessions.accepted().is_empty());
}

#[tokio::test]
async fn a_signed_webhook_accepts_the_call_with_the_instructions_and_greets() {
    let mut world = World::start();
    let mut voice = world.voice.take().unwrap();

    let status = world.deliver("msg_1", &incoming("call_1")).await;

    assert_eq!(status, 200);
    let accepted = until(|| Some(world.sessions.accepted()).filter(|a| !a.is_empty())).await;
    assert_eq!(
        accepted,
        [("call_1".to_owned(), "You answer the phone.".to_owned())]
    );
    let greeting: Value = serde_json::from_str(
        &tokio::time::timeout(Duration::from_secs(5), voice.frames.recv())
            .await
            .unwrap()
            .unwrap(),
    )
    .unwrap();
    assert_eq!(greeting["type"], "session.commentary.append");
    assert_eq!(greeting["delegation_id"], Value::Null);
    assert_eq!(greeting["content"], "Thanks for calling.");

    // The caller hangs up; the call is served to its end.
    voice
        .events
        .send(sideband::live::LiveEvent::Closed { reason: None })
        .unwrap();
    until(|| world.app.calls_is_empty().then_some(())).await;
}

#[tokio::test]
async fn same_call_id_twice_accepts_once() {
    let mut world = World::start();
    let _voice = world.voice.take().unwrap();

    // OpenAI sends the event again under the same webhook id, and may send it under a new one.
    assert_eq!(world.deliver("msg_1", &incoming("call_1")).await, 200);
    assert_eq!(world.deliver("msg_1", &incoming("call_1")).await, 200);
    assert_eq!(world.deliver("msg_2", &incoming("call_1")).await, 200);
    tokio::time::sleep(Duration::from_millis(200)).await;

    assert_eq!(world.sessions.accepted().len(), 1);
    let _ = &world.assistant;
}

#[tokio::test]
async fn an_event_that_is_not_a_call_is_taken_and_ignored() {
    let world = World::start();

    let status = world
        .deliver(
            "msg_1",
            &json!({ "type": "realtime.call.completed", "data": {} }),
        )
        .await;

    assert_eq!(status, 200);
    tokio::time::sleep(Duration::from_millis(50)).await;
    assert!(world.sessions.accepted().is_empty());
}

#[tokio::test]
async fn a_call_whose_socket_cannot_be_opened_is_hung_up() {
    let world = World::start();
    *world.sessions.attach_fails.lock().unwrap() = true;

    world.deliver("msg_1", &incoming("call_1")).await;

    let hung_up = until(|| Some(world.sessions.hung_up()).filter(|h| !h.is_empty())).await;
    assert_eq!(hung_up, ["call_1"]);
}

// The control calls of the live API against a stand-in server.
async fn control() -> (MockServer, sip::OpenAiSessions) {
    let server = MockServer::start().await;
    let sessions = sip::OpenAiSessions::at(
        open_webui::Secret::new("sk-live"),
        Url::parse(&format!("{}/v1/live/sessions", server.uri())).unwrap(),
    );
    (server, sessions)
}

#[tokio::test]
async fn accept_sends_the_session_the_live_api_takes() {
    use sip::Sessions;
    let (server, sessions) = control().await;
    Mock::given(method("POST"))
        .and(path("/v1/live/sessions/call_1/accept"))
        .and(header("authorization", "Bearer sk-live"))
        .and(body_json(json!({ "session": {
            "model": "gpt-live-1",
            "instructions": "You answer the phone.",
            "audio": { "output": { "voice": "marin" } },
            "delegation": { "type": "client" },
        }})))
        .respond_with(ResponseTemplate::new(200))
        .expect(1)
        .mount(&server)
        .await;

    sessions
        .accept("call_1", "You answer the phone.")
        .await
        .unwrap();
}

#[tokio::test]
async fn hang_up_and_refer_post_to_their_own_routes() {
    use sip::Sessions;
    let (server, sessions) = control().await;
    Mock::given(method("POST"))
        .and(path("/v1/live/sessions/call_1/hangup"))
        .respond_with(ResponseTemplate::new(200))
        .expect(1)
        .mount(&server)
        .await;
    Mock::given(method("POST"))
        .and(path("/v1/live/sessions/call_1/refer"))
        .and(body_json(json!({ "target_uri": "tel:1101" })))
        .respond_with(ResponseTemplate::new(200))
        .expect(1)
        .mount(&server)
        .await;

    sessions.hang_up("call_1").await.unwrap();
    sessions.refer("call_1", "tel:1101").await.unwrap();
}

#[tokio::test]
async fn a_refusal_keeps_the_status_and_the_body() {
    use sip::Sessions;
    let (server, sessions) = control().await;
    Mock::given(method("POST"))
        .and(path("/v1/live/sessions/call_1/accept"))
        .respond_with(ResponseTemplate::new(404).set_body_string("no such call"))
        .mount(&server)
        .await;

    let error = sessions.accept("call_1", "x").await.unwrap_err();

    assert!(
        matches!(&error, sip::SipError::Api { status: 404, body } if body == "no such call"),
        "{error}"
    );
}
