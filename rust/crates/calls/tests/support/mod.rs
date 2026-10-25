#![allow(dead_code)] // each test file uses part of this
//! A Chatwoot and a GoTo that wiremock plays, one recorded answer after another.

use secrecy::SecretString;
use std::collections::VecDeque;
use std::io::Write;
use std::path::Path;
use std::sync::{Arc, Mutex};
use std::time::Duration;

use calls::CompanyLines;
use calls::phone_desk::PhoneDesk;
use calls::staff::Staff;
use chatwoot::ChatwootClient;
use goto::{Endpoints, GoToClient, GoToCredentials};
use tracing_subscriber::fmt::MakeWriter;
use url::Url;
use wiremock::matchers::{any, method, path};
use wiremock::{Mock, MockServer, Request, Respond, ResponseTemplate};

pub const ACCOUNT_KEY: &str = "1234567890123456789";
pub const SERVICE_TOKEN: &str = "service-token";
pub const BOT_TOKEN: &str = "bot-token";
pub const INBOX: u64 = 1;

/// A recorded answer from `tests/fixtures`, or from the GoTo SDK's.
pub fn fixture(name: &str) -> String {
    let own = Path::new(env!("CARGO_MANIFEST_DIR")).join(format!("tests/fixtures/{name}.json"));
    let shared =
        Path::new(env!("CARGO_MANIFEST_DIR")).join(format!("../goto/tests/fixtures/{name}.json"));
    std::fs::read_to_string(if own.exists() { own } else { shared }).unwrap()
}

/// What a server answers to one request.
pub struct Reply {
    status: u16,
    body: Option<String>,
}

/// 200 with a recorded answer.
pub fn ok(name: &str) -> Reply {
    with(200, name)
}

pub fn with(status: u16, name: &str) -> Reply {
    Reply {
        status,
        body: Some(fixture(name)),
    }
}

/// An answer with no body. A status of 4xx is not tried again by the clients, so a test of a
/// failure does not wait for their retries.
pub fn status(status: u16) -> Reply {
    Reply { status, body: None }
}

pub fn text(body: &str) -> Reply {
    Reply {
        status: 200,
        body: Some(body.to_owned()),
    }
}

struct Replay(Mutex<VecDeque<Reply>>);

impl Respond for Replay {
    fn respond(&self, _: &Request) -> ResponseTemplate {
        match self.0.lock().unwrap().pop_front() {
            Some(Reply {
                status,
                body: Some(body),
            }) => ResponseTemplate::new(status).set_body_raw(body, "application/json"),
            Some(Reply { status, body: None }) => ResponseTemplate::new(status),
            None => ResponseTemplate::new(418).set_body_string("no recorded answer left"),
        }
    }
}

/// A server that answers every request with the next reply, in order.
pub async fn replaying(replies: Vec<Reply>) -> MockServer {
    let server = MockServer::start().await;
    mount_replay(&server, replies).await;
    server
}

pub async fn mount_replay(server: &MockServer, replies: Vec<Reply>) {
    Mock::given(any())
        .respond_with(Replay(Mutex::new(replies.into())))
        .mount(server)
        .await;
}

/// One request a server took, as a test compares it.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct Seen {
    pub method: String,
    /// The path and the query as sent.
    pub url: String,
    pub body: String,
    pub token: Option<String>,
}

impl Seen {
    /// `GET /path?query`
    pub fn line(&self) -> String {
        format!("{} {}", self.method, self.url)
    }
}

/// The requests a server took, in order, without GoTo's token swaps.
pub async fn requests(server: &MockServer) -> Vec<Seen> {
    server
        .received_requests()
        .await
        .unwrap()
        .into_iter()
        .filter(|request| request.url.path() != "/oauth/token")
        .map(|request| Seen {
            method: request.method.to_string(),
            url: match request.url.query() {
                Some(query) => format!("{}?{query}", request.url.path()),
                None => request.url.path().to_owned(),
            },
            body: String::from_utf8(request.body.clone()).unwrap(),
            token: request
                .headers
                .get("api_access_token")
                .or_else(|| request.headers.get("authorization"))
                .map(|value| value.to_str().unwrap().to_owned()),
        })
        .collect()
}

pub async fn lines(server: &MockServer) -> Vec<String> {
    requests(server).await.iter().map(Seen::line).collect()
}

pub fn chatwoot(server: &MockServer, token: &str) -> ChatwootClient {
    ChatwootClient::new(
        Url::parse(&server.uri()).unwrap(),
        2,
        SecretString::from(token),
        None,
    )
}

/// A Phone-inbox desk whose service and bot both talk to one Chatwoot, in account 2.
pub fn desk(server: &MockServer) -> PhoneDesk {
    PhoneDesk::new(
        chatwoot(server, SERVICE_TOKEN),
        chatwoot(server, BOT_TOKEN),
        INBOX,
    )
}

pub fn desk_in_inbox(server: &MockServer, inbox: u64) -> PhoneDesk {
    PhoneDesk::new(
        chatwoot(server, SERVICE_TOKEN),
        chatwoot(server, BOT_TOKEN),
        inbox,
    )
}

/// A GoTo whose every host is the server. The token swap is answered on its own path, so it
/// does not use up a recorded answer.
pub async fn goto_client(server: &MockServer) -> GoToClient {
    Mock::given(method("POST"))
        .and(path("/oauth/token"))
        .respond_with(
            ResponseTemplate::new(200).set_body_raw(fixture("token_swapped"), "application/json"),
        )
        .mount(server)
        .await;
    let base = Url::parse(&server.uri()).unwrap();
    GoToClient::with_endpoints(
        GoToCredentials {
            client_id: "client-id".into(),
            client_secret: SecretString::from("client-secret"),
            pat: SecretString::from("probe-pat"),
            account_key: Some(ACCOUNT_KEY.into()),
        },
        Endpoints {
            token: base.join("oauth/token").unwrap(),
            api: base.clone(),
            admin: base.clone(),
            web_calls: base,
        },
    )
}

/// A GoTo server that answers the recorded answers in order, and its client.
pub async fn goto_replaying(replies: Vec<Reply>) -> (MockServer, GoToClient) {
    let server = MockServer::start().await;
    let client = goto_client(&server).await;
    mount_replay(&server, replies).await;
    (server, client)
}

pub fn company_lines(client: &GoToClient) -> Arc<CompanyLines> {
    Arc::new(CompanyLines::new(client.clone()))
}

pub fn staff(goto: &GoToClient, chatwoot: &MockServer) -> Arc<Staff> {
    Arc::new(Staff::new(
        goto.clone(),
        self::chatwoot(chatwoot, SERVICE_TOKEN),
    ))
}

/// A pause that returns at once and keeps the waits it was asked for.
pub fn recording_pause() -> (calls::pause::Pause, Arc<Mutex<Vec<Duration>>>) {
    let waits = Arc::new(Mutex::new(Vec::new()));
    let kept = waits.clone();
    let pause = calls::pause::Pause::new(move |time| {
        kept.lock().unwrap().push(time);
        Box::pin(async {})
    });
    (pause, waits)
}

/// What the program logged while a test ran. Capture lasts until the guard drops, on the
/// thread that made it, which is the test's thread.
#[derive(Clone, Default)]
pub struct Logs(Arc<Mutex<Vec<u8>>>);

pub struct LogGuard {
    _default: tracing::subscriber::DefaultGuard,
}

impl Logs {
    pub fn capture() -> (Self, LogGuard) {
        let logs = Self::default();
        let subscriber = tracing_subscriber::fmt()
            .with_max_level(tracing::Level::DEBUG)
            .with_ansi(false)
            .with_target(false)
            .without_time()
            .with_writer(logs.clone())
            .finish();
        let guard = LogGuard {
            _default: tracing::subscriber::set_default(subscriber),
        };
        (logs, guard)
    }

    /// Every line logged so far.
    pub fn lines(&self) -> Vec<String> {
        String::from_utf8(self.0.lock().unwrap().clone())
            .unwrap()
            .lines()
            .map(str::to_owned)
            .collect()
    }

    /// Waits until a line satisfies `watch`, and gives up after ten seconds.
    pub async fn until(&self, watch: impl Fn(&str) -> bool) {
        let wait = async {
            while !self.lines().iter().any(|line| watch(line)) {
                tokio::time::sleep(Duration::from_millis(5)).await;
            }
        };
        tokio::time::timeout(Duration::from_secs(10), wait)
            .await
            .expect("the line was never logged");
    }
}

impl Write for Logs {
    fn write(&mut self, bytes: &[u8]) -> std::io::Result<usize> {
        self.0.lock().unwrap().extend_from_slice(bytes);
        Ok(bytes.len())
    }

    fn flush(&mut self) -> std::io::Result<()> {
        Ok(())
    }
}

impl<'a> MakeWriter<'a> for Logs {
    type Writer = Logs;

    fn make_writer(&'a self) -> Self::Writer {
        self.clone()
    }
}

/// Dana's line in GoTo's recorded users, and the call-event answers that ring it.
pub const DANAS_LINE: &str = "d3d10a08-2269-4872-a904-261c68494270";

/// The recorded ring on Dana's line from +1 201-555-0123.
pub fn ringing_call() -> calls::call::Call {
    match serde_json::from_str::<goto::models::Notification>(&fixture("call_ringing"))
        .unwrap()
        .content
    {
        goto::models::NotificationContent::CallState(event) => {
            calls::call::utils::call_from_event::call_from_event(&event)
        }
        other => panic!("expected a call-state event, got {other:?}"),
    }
}

/// GoTo's recorded users and their sign-in emails, which give Dana's line her email.
pub fn users() -> Vec<Reply> {
    vec![ok("users"), ok("admin_users")]
}
