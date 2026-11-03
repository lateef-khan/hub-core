mod support;

use secrecy::SecretString;
use std::sync::Arc;
use std::time::Duration;

use axum::Router;
use axum::body::Body;
use axum::http::{HeaderMap, HeaderValue, Request};
use chatwoot::ChatwootClient;
use chrono::Utc;
use phone::app::{App, AppOptions};
use phone::sip;
use serde_json::{Value, json};
use standardwebhooks::Webhook;
use support::{FakeAssistant, FakeVoice, line};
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
    /// The Chatwoot that knows no caller.
    chatwoot: MockServer,
    sessions: Arc<FakeVoice>,
    assistant: FakeAssistant,
    app: Arc<App<FakeAssistant>>,
    router: Router,
    /// The tracker the calls run on; the stop closes it.
    tracker: tokio_util::task::TaskTracker,
    /// What the test holds of the live session: the voice's events and the frames sent to it.
    voice: Option<support::Line>,
}

impl World {
    async fn start() -> Self {
        let chatwoot = MockServer::start().await;
        Mock::given(method("GET"))
            .and(path("/api/v1/accounts/1/contacts/search"))
            .respond_with(
                ResponseTemplate::new(200).set_body_raw(r#"{"payload":[]}"#, "application/json"),
            )
            .mount(&chatwoot)
            .await;
        let mut voice = line();
        let connection = std::mem::replace(&mut voice.connection, support::line().connection);
        let sessions = Arc::new(FakeVoice::with_connection(connection));
        let assistant = FakeAssistant::default();
        let tracker = tokio_util::task::TaskTracker::new();
        // The writer finds no contact it can make, logs that the call has no conversation, and
        // goes on.
        let client = ChatwootClient::new(
            Url::parse(&chatwoot.uri()).unwrap(),
            1,
            SecretString::from("staff"),
            None,
        );
        let bot = ChatwootClient::new(
            Url::parse(&chatwoot.uri()).unwrap(),
            1,
            SecretString::from("bot"),
            None,
        );
        let app = App::new(
            assistant.clone(),
            sessions.clone(),
            None,
            client,
            AppOptions {
                bot,
                phone: support::departments("sip-refer"),
                instructions: "You answer the phone.".into(),
                greeting: "Thanks for calling.".into(),
                fallback_number: "+12015550100".into(),
                tracker: tracker.clone(),
            },
            SECRET,
            Arc::new(Utc::now),
        )
        .unwrap();
        Self {
            chatwoot,
            sessions,
            assistant,
            router: sip::router(app.clone()),
            tracker,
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
    let world = World::start().await;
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
    let mut world = World::start().await;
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
        .try_send(phone::live::LiveEvent::Closed { reason: None })
        .unwrap();
    until(|| world.app.calls_is_empty().then_some(())).await;
}

#[tokio::test]
async fn a_new_call_while_the_program_stops_is_refused_with_503() {
    let world = World::start().await;
    world.tracker.close();

    let status = world.deliver("msg_1", &incoming("call_1")).await;

    assert_eq!(status, 503);
    tokio::time::sleep(Duration::from_millis(50)).await;
    assert!(world.sessions.accepted().is_empty());
    assert!(world.tracker.is_empty());
}

#[tokio::test]
async fn same_call_id_twice_accepts_once() {
    let mut world = World::start().await;
    let _voice = world.voice.take().unwrap();

    // OpenAI sends the event again under the same webhook id, and may send it under a new one.
    assert_eq!(world.deliver("msg_1", &incoming("call_1")).await, 200);
    assert_eq!(world.deliver("msg_1", &incoming("call_1")).await, 200);
    assert_eq!(world.deliver("msg_2", &incoming("call_1")).await, 200);
    until(|| Some(world.sessions.accepted()).filter(|a| !a.is_empty())).await;
    tokio::time::sleep(Duration::from_millis(100)).await;

    assert_eq!(world.sessions.accepted().len(), 1);
    let _ = (&world.assistant, &world.chatwoot);
}

#[tokio::test]
async fn an_event_that_is_not_a_call_is_taken_and_ignored() {
    let world = World::start().await;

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
    let world = World::start().await;
    *world.sessions.attach_fails.lock().unwrap() = true;

    world.deliver("msg_1", &incoming("call_1")).await;

    let hung_up = until(|| Some(world.sessions.hung_up()).filter(|h| !h.is_empty())).await;
    assert_eq!(hung_up, ["call_1"]);
}

#[tokio::test]
async fn a_call_that_panics_is_hung_up() {
    let world = World::start().await;
    *world.sessions.attach_panics.lock().unwrap() = true;

    world.deliver("msg_1", &incoming("call_1")).await;

    let hung_up = until(|| Some(world.sessions.hung_up()).filter(|h| !h.is_empty())).await;
    assert_eq!(hung_up, ["call_1"]);
}

// The control calls of the live API against a stand-in server.
async fn control() -> (MockServer, sip::OpenAiVoice) {
    let server = MockServer::start().await;
    let sessions = sip::OpenAiVoice::at(
        SecretString::from("sk-live"),
        Url::parse(&format!("{}/v1/live/sessions", server.uri())).unwrap(),
    );
    (server, sessions)
}

#[tokio::test]
async fn accept_sends_the_session_the_live_api_takes() {
    use phone::voice_provider::VoiceProvider;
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
    use phone::voice_provider::VoiceProvider;
    let (server, sessions) = control().await;
    Mock::given(method("POST"))
        .and(path("/v1/live/sessions/call_1/hangup"))
        .respond_with(ResponseTemplate::new(200))
        .expect(1)
        .mount(&server)
        .await;
    Mock::given(method("POST"))
        .and(path("/v1/live/sessions/call_1/refer"))
        .and(body_json(
            json!({ "target_uri": "sip:1101@bridge.example" }),
        ))
        .respond_with(ResponseTemplate::new(200))
        .expect(1)
        .mount(&server)
        .await;

    sessions.hang_up("call_1").await.unwrap();
    sessions
        .refer("call_1", "sip:1101@bridge.example")
        .await
        .unwrap();
}

#[tokio::test]
async fn a_refusal_keeps_the_status_and_the_body() {
    use phone::voice_provider::VoiceProvider;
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

// The leg of a real call puts it through the way the phone file says.
fn leg(sessions: Arc<FakeVoice>, via: sip::TransferVia) -> sip::SipLeg {
    sip::SipLeg {
        voice: sessions,
        call_id: "call_1".into(),
        via,
    }
}

// Asterisk refuses a Refer-To that is not a SIP URI (res_pjsip_refer.c), so the target is one.
#[tokio::test]
async fn sip_refer_mode_refers_the_call_to_a_sip_uri_at_the_bridge() {
    use phone::call::Leg;
    let sessions = Arc::new(FakeVoice::default());
    let via = sip::TransferVia::SipRefer {
        host: Some("bridge.example".into()),
    };

    leg(sessions.clone(), via).transfer("1101").await.unwrap();

    assert_eq!(
        sessions.referred(),
        [("call_1".to_owned(), "sip:1101@bridge.example".to_owned())]
    );
}

#[tokio::test]
async fn sip_refer_mode_with_no_bridge_host_fails_before_it_asks_the_voice() {
    use phone::call::Leg;
    let sessions = Arc::new(FakeVoice::default());
    let via = sip::TransferVia::SipRefer { host: None };

    let error = leg(sessions.clone(), via)
        .transfer("1101")
        .await
        .unwrap_err();

    assert_eq!(
        error.to_string(),
        "the call names no bridge host; set transfer.refer_host in the phone file"
    );
    assert!(sessions.referred().is_empty());
}

#[tokio::test]
async fn goto_mode_transfers_the_web_call_the_bridge_named() {
    use phone::call::Leg;
    let phone = Arc::new(support::FakePhone::default());
    let via = sip::TransferVia::Goto {
        phone: phone.clone(),
        goto_call_id: Some("9f2a".into()),
    };

    leg(Arc::new(FakeVoice::default()), via)
        .transfer("1101")
        .await
        .unwrap();

    assert_eq!(phone.transfers(), [("9f2a".to_owned(), "1101".to_owned())]);
}

#[tokio::test]
async fn goto_mode_fails_when_the_bridge_named_no_call_or_goto_refuses() {
    use phone::call::Leg;
    let phone = Arc::new(support::FakePhone::default());
    let nameless = sip::TransferVia::Goto {
        phone: phone.clone(),
        goto_call_id: None,
    };
    let error = leg(Arc::new(FakeVoice::default()), nameless)
        .transfer("1101")
        .await
        .unwrap_err();
    assert_eq!(error.to_string(), "the bridge named no GoTo call");
    assert!(phone.transfers().is_empty());

    *phone.refuses.lock().unwrap() = Some("GoTo answered 409: busy".into());
    let refused = sip::TransferVia::Goto {
        phone,
        goto_call_id: Some("9f2a".into()),
    };
    let error = leg(Arc::new(FakeVoice::default()), refused)
        .transfer("1101")
        .await
        .unwrap_err();
    assert_eq!(error.to_string(), "GoTo answered 409: busy");
}

#[tokio::test]
async fn duplicate_webhook_after_hangup_is_ignored() {
    let mut world = World::start().await;
    let voice = world.voice.take().unwrap();

    world.deliver("msg_1", &incoming("call_1")).await;
    until(|| Some(world.sessions.accepted()).filter(|a| !a.is_empty())).await;
    voice
        .events
        .try_send(phone::live::LiveEvent::Closed { reason: None })
        .unwrap();
    until(|| world.app.calls_is_empty().then_some(())).await;
    tokio::time::sleep(Duration::from_millis(100)).await;

    // OpenAI sends the event again after the call is over.
    assert_eq!(world.deliver("msg_2", &incoming("call_1")).await, 200);
    until(|| Some(world.sessions.accepted()).filter(|a| !a.is_empty())).await;
    tokio::time::sleep(Duration::from_millis(100)).await;

    assert_eq!(world.sessions.accepted().len(), 1);
}

#[tokio::test]
async fn goto_mode_needs_a_phone_system() {
    let result = App::new(
        FakeAssistant::default(),
        Arc::new(FakeVoice::default()),
        None,
        ChatwootClient::new(
            Url::parse("http://127.0.0.1:9").unwrap(),
            1,
            SecretString::from("s"),
            None,
        ),
        AppOptions {
            bot: ChatwootClient::new(
                Url::parse("http://127.0.0.1:9").unwrap(),
                1,
                SecretString::from("bot"),
                None,
            ),
            phone: support::departments("goto"),
            instructions: String::new(),
            greeting: String::new(),
            fallback_number: "+12015550100".into(),
            tracker: tokio_util::task::TaskTracker::new(),
        },
        SECRET,
        Arc::new(Utc::now),
    );

    assert!(matches!(result, Err(phone::app::AppError::NoPhoneSystem)));
}

#[tokio::test]
async fn a_returning_caller_s_brief_is_added_to_the_instructions() {
    let chatwoot = MockServer::start().await;
    let reply = |body: String| ResponseTemplate::new(200).set_body_raw(body, "application/json");
    Mock::given(method("GET"))
        .and(path("/api/v1/accounts/1/contacts/search"))
        .respond_with(reply(support::fixture("phone_contacts_found")))
        .mount(&chatwoot)
        .await;
    Mock::given(method("GET"))
        .and(path("/api/v1/accounts/1/contacts/7/conversations"))
        .respond_with(reply(support::fixture("contact_conversations")))
        .mount(&chatwoot)
        .await;
    Mock::given(method("GET"))
        .and(path("/api/v1/accounts/1/conversations/1/messages"))
        .respond_with(reply(support::fixture("handoff_messages")))
        .mount(&chatwoot)
        .await;
    let mut voice = line();
    let connection = std::mem::replace(&mut voice.connection, support::line().connection);
    let sessions = Arc::new(FakeVoice::with_connection(connection));
    let app = App::new(
        FakeAssistant::default(),
        sessions.clone(),
        None,
        ChatwootClient::new(
            Url::parse(&chatwoot.uri()).unwrap(),
            1,
            SecretString::from("s"),
            None,
        ),
        AppOptions {
            bot: ChatwootClient::new(
                Url::parse(&chatwoot.uri()).unwrap(),
                1,
                SecretString::from("bot"),
                None,
            ),
            phone: support::departments("sip-refer"),
            instructions: "You answer the phone.".into(),
            greeting: "Hello.".into(),
            fallback_number: "+12015550100".into(),
            tracker: tokio_util::task::TaskTracker::new(),
        },
        SECRET,
        Arc::new(Utc::now),
    )
    .unwrap();
    let router = sip::router(app);
    let body = json!({
        "type": "realtime.call.incoming",
        "data": { "call_id": "call_1", "sip_headers": [
            { "name": "From", "value": "<sip:+12015550100@host>;tag=1" },
        ]},
    })
    .to_string();
    let timestamp = Utc::now().timestamp();
    let signature = Webhook::new(SECRET)
        .unwrap()
        .sign("msg_1", timestamp, body.as_bytes())
        .unwrap();
    let mut request = Request::post("/webhook").body(Body::from(body)).unwrap();
    request
        .headers_mut()
        .insert("webhook-id", HeaderValue::from_static("msg_1"));
    request.headers_mut().insert(
        "webhook-timestamp",
        HeaderValue::from_str(&timestamp.to_string()).unwrap(),
    );
    request.headers_mut().insert(
        "webhook-signature",
        HeaderValue::from_str(&signature).unwrap(),
    );

    router.oneshot(request).await.unwrap();

    let accepted = until(|| Some(sessions.accepted()).filter(|a| !a.is_empty())).await;
    assert_eq!(
        accepted[0].1,
        "You answer the phone.\n\nA staff note from this caller's earlier call, for context only. It may not be why they are calling: ask what the call is about. Do not repeat any detail from it until the caller confirms the call is about it.\n\nAsked why the x80 belt slips after a week. Wants a technician visit."
    );
    drop(voice);
}
