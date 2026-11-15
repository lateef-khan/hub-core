mod support;

use secrecy::SecretString;
use std::time::Duration;

use chatwoot::ChatwootClient;
use phone::desk::{DeskMessage, write};
use phone::ledger::Speaker;
use serde_json::{Value, json};
use support::fixture;
use tokio::sync::mpsc;
use url::Url;
use wiremock::matchers::{method, path, query_param};
use wiremock::{Mock, MockServer, ResponseTemplate};

const ACCOUNT: u64 = 2;
const INBOX: u64 = 1;
const NUMBER: &str = "+12015550100";
const STAFF: &str = "staff-token";
const BOT: &str = "bot-token";

fn reply(status: u16, body: impl Into<String>) -> ResponseTemplate {
    ResponseTemplate::new(status).set_body_raw(body.into(), "application/json")
}

struct Desk {
    chatwoot: MockServer,
}

impl Desk {
    async fn start() -> Self {
        Self {
            chatwoot: MockServer::start().await,
        }
    }

    fn client(&self, token: &str) -> ChatwootClient {
        ChatwootClient::new(
            Url::parse(&self.chatwoot.uri()).unwrap(),
            ACCOUNT,
            SecretString::from(token),
            None,
        )
    }

    async fn mount(&self, verb: &str, route: &str, status: u16, body: impl Into<String>) {
        Mock::given(method(verb))
            .and(path(format!("/api/v1/accounts/{ACCOUNT}/{route}")))
            .respond_with(reply(status, body))
            .mount(&self.chatwoot)
            .await;
    }

    /// The caller is a known contact with one open conversation, 1, in the phone inbox.
    async fn known_caller(&self) {
        self.mount(
            "GET",
            "contacts/search",
            200,
            fixture("phone_contacts_found"),
        )
        .await;
        self.mount(
            "GET",
            "contacts/7/conversations",
            200,
            fixture("contact_conversations"),
        )
        .await;
        self.mount(
            "POST",
            "conversations/1/messages",
            200,
            fixture("message_created"),
        )
        .await;
    }

    /// Plays a whole call into the desk and waits for the writer to finish.
    async fn write(&self, messages: Vec<DeskMessage>) {
        let (queue, to_write) = mpsc::channel(messages.len().max(1));
        for message in messages {
            queue.try_send(message).unwrap();
        }
        drop(queue);
        tokio::time::timeout(
            Duration::from_secs(10),
            write(
                self.client(STAFF),
                self.client(BOT),
                INBOX,
                NUMBER.into(),
                "k1".into(),
                to_write,
            ),
        )
        .await
        .expect("the writer finishes");
    }

    /// (method, route after the account, body) of every call Chatwoot received.
    async fn calls(&self) -> Vec<(String, String, Value)> {
        let prefix = format!("/api/v1/accounts/{ACCOUNT}/");
        self.chatwoot
            .received_requests()
            .await
            .unwrap()
            .into_iter()
            .map(|request| {
                (
                    request.method.to_string(),
                    request.url.path().trim_start_matches(&prefix).to_owned(),
                    serde_json::from_slice(&request.body).unwrap_or(Value::Null),
                )
            })
            .collect()
    }

    /// (method, route after the account, bearer token) of every call Chatwoot received.
    async fn tokens(&self) -> Vec<(String, String, String)> {
        let prefix = format!("/api/v1/accounts/{ACCOUNT}/");
        self.chatwoot
            .received_requests()
            .await
            .unwrap()
            .into_iter()
            .map(|request| {
                (
                    request.method.to_string(),
                    request.url.path().trim_start_matches(&prefix).to_owned(),
                    request.headers["api_access_token"]
                        .to_str()
                        .unwrap()
                        .to_owned(),
                )
            })
            .collect()
    }

    async fn posted(&self, conversation: u64) -> Vec<Value> {
        let route = format!("conversations/{conversation}/messages");
        self.calls()
            .await
            .into_iter()
            .filter(|(verb, path, _)| verb == "POST" && *path == route)
            .map(|(_, _, body)| body)
            .collect()
    }
}

fn line(speaker: Speaker, text: &str) -> DeskMessage {
    DeskMessage::Line(speaker, text.into())
}

fn note(content: &str) -> Value {
    json!({ "content": content, "message_type": "outgoing", "private": true })
}

// The note of a transfer carries the hidden pair it is found by later.
fn transfer_note(content: &str) -> Value {
    json!({
        "content": content,
        "message_type": "outgoing",
        "private": true,
        "content_attributes": { "hub_core_note": "transfer" },
    })
}

#[tokio::test]
async fn a_known_callers_open_conversation_gets_the_whole_call_in_order() {
    let desk = Desk::start().await;
    desk.known_caller().await;

    desk.write(vec![
        line(Speaker::Caller, "My console is dead."),
        line(Speaker::Agent, "I am sorry to hear that."),
        DeskMessage::Ended("📞 AI phone call ended after 59 s: the caller hung up.".into()),
    ])
    .await;

    assert_eq!(
        desk.posted(1).await,
        [
            note("📞 AI phone call from +12015550100"),
            json!({ "content": "My console is dead.", "message_type": "incoming", "private": false }),
            json!({ "content": "I am sorry to hear that.", "message_type": "outgoing", "private": false }),
            note("📞 AI phone call ended after 59 s: the caller hung up."),
        ]
    );
}

#[tokio::test]
async fn an_unknown_caller_gets_a_contact_and_a_pending_conversation() {
    let desk = Desk::start().await;
    desk.mount("GET", "contacts/search", 200, r#"{"payload":[]}"#)
        .await;
    desk.mount(
        "POST",
        "contacts",
        200,
        json!({ "payload": { "contact": { "id": 7, "name": NUMBER, "phone_number": NUMBER, "contact_inboxes": [] } } })
            .to_string(),
    )
    .await;
    desk.mount("GET", "contacts/7/conversations", 200, r#"{"payload":[]}"#)
        .await;
    desk.mount(
        "POST",
        "contacts/7/contact_inboxes",
        200,
        r#"{"source_id":"5f0c6c2e-0000-4000-8000-000000000007","inbox":{"id":1}}"#,
    )
    .await;
    desk.mount(
        "POST",
        "conversations",
        200,
        fixture("phone_conversation_created"),
    )
    .await;
    desk.mount(
        "POST",
        "conversations/31/messages",
        200,
        fixture("message_created"),
    )
    .await;

    desk.write(vec![DeskMessage::Ended("end".into())]).await;

    let calls = desk.calls().await;
    let made = |route: &str| {
        calls
            .iter()
            .find(|(verb, path, _)| verb == "POST" && path == route)
            .map(|(_, _, body)| body.clone())
            .unwrap()
    };
    assert_eq!(
        made("contacts"),
        json!({ "name": NUMBER, "phone_number": NUMBER, "inbox_id": 1 })
    );
    assert_eq!(
        made("conversations"),
        json!({
            "source_id": "5f0c6c2e-0000-4000-8000-000000000007",
            "inbox_id": 1,
            "contact_id": 7,
            "status": "pending",
        })
    );
    assert_eq!(
        desk.posted(31).await,
        [note("📞 AI phone call from +12015550100"), note("end")]
    );
}

// Two calls from one number at the same moment: both find no contact, and Chatwoot refuses
// the second create because the number is taken.
#[tokio::test]
async fn contact_422_searches_again() {
    let desk = Desk::start().await;
    // The first search finds nobody; the search after the refusal finds the other call's contact.
    Mock::given(method("GET"))
        .and(path(format!("/api/v1/accounts/{ACCOUNT}/contacts/search")))
        .and(query_param("q", NUMBER))
        .respond_with(reply(200, r#"{"payload":[]}"#))
        .up_to_n_times(1)
        .with_priority(1)
        .mount(&desk.chatwoot)
        .await;
    desk.mount(
        "GET",
        "contacts/search",
        200,
        fixture("phone_contacts_found"),
    )
    .await;
    desk.mount("POST", "contacts", 422, fixture("contact_phone_taken"))
        .await;
    desk.mount(
        "GET",
        "contacts/7/conversations",
        200,
        fixture("contact_conversations"),
    )
    .await;
    desk.mount(
        "POST",
        "conversations/1/messages",
        200,
        fixture("message_created"),
    )
    .await;

    desk.write(vec![DeskMessage::Ended("end".into())]).await;

    assert_eq!(
        desk.posted(1).await,
        [note("📞 AI phone call from +12015550100"), note("end")]
    );
}

#[tokio::test]
async fn failed_line_write_is_skipped() {
    let desk = Desk::start().await;
    desk.mount(
        "GET",
        "contacts/search",
        200,
        fixture("phone_contacts_found"),
    )
    .await;
    desk.mount(
        "GET",
        "contacts/7/conversations",
        200,
        fixture("contact_conversations"),
    )
    .await;
    // Chatwoot refuses the first line and takes everything else.
    let refused = wiremock::matchers::body_partial_json(json!({ "content": "first line" }));
    Mock::given(method("POST"))
        .and(path(format!(
            "/api/v1/accounts/{ACCOUNT}/conversations/1/messages"
        )))
        .and(refused)
        .respond_with(reply(500, r#"{"error":"boom"}"#))
        .with_priority(1)
        .mount(&desk.chatwoot)
        .await;
    desk.mount(
        "POST",
        "conversations/1/messages",
        200,
        fixture("message_created"),
    )
    .await;

    desk.write(vec![
        line(Speaker::Caller, "first line"),
        line(Speaker::Agent, "second line"),
        DeskMessage::Ended("end".into()),
    ])
    .await;

    let contents: Vec<String> = desk
        .posted(1)
        .await
        .iter()
        .map(|body| body["content"].as_str().unwrap().to_owned())
        .collect();
    assert_eq!(
        contents,
        [
            "📞 AI phone call from +12015550100",
            "first line",
            "second line",
            "end"
        ]
    );
}

#[tokio::test]
async fn a_transfer_leaves_the_note_then_the_team_then_opens_the_conversation() {
    let desk = Desk::start().await;
    desk.known_caller().await;
    desk.mount("GET", "teams", 200, fixture("teams")).await;
    desk.mount("POST", "conversations/1/assignments", 200, "{}")
        .await;
    desk.mount(
        "POST",
        "conversations/1/toggle_status",
        200,
        fixture("bot_handoff_opened"),
    )
    .await;

    desk.write(vec![
        DeskMessage::Transfer {
            note: "Handoff — phone\n\nThe console is dead.\n".into(),
            team: Some("Probe Repairs".into()),
        },
        DeskMessage::Ended("end".into()),
    ])
    .await;

    let calls = desk.calls().await;
    let after_start: Vec<(&str, &str, &Value)> = calls
        .iter()
        .skip_while(|(_, path, body)| {
            !(path == "conversations/1/messages"
                && body["content"]
                    .as_str()
                    .is_some_and(|c| c.starts_with("Handoff")))
        })
        .map(|(verb, path, body)| (verb.as_str(), path.as_str(), body))
        .collect();
    assert_eq!(
        after_start,
        [
            (
                "POST",
                "conversations/1/messages",
                &transfer_note("Handoff — phone\n\nThe console is dead.\n")
            ),
            ("GET", "teams", &Value::Null),
            (
                "POST",
                "conversations/1/assignments",
                &json!({ "team_id": 2 })
            ),
            (
                "POST",
                "conversations/1/toggle_status",
                &json!({ "status": "open" })
            ),
            ("POST", "conversations/1/messages", &note("end")),
        ]
    );
}

#[tokio::test]
async fn a_team_chatwoot_does_not_have_leaves_the_conversation_without_a_team() {
    let desk = Desk::start().await;
    desk.known_caller().await;
    desk.mount("GET", "teams", 200, fixture("teams")).await;
    desk.mount(
        "POST",
        "conversations/1/toggle_status",
        200,
        fixture("bot_handoff_opened"),
    )
    .await;

    desk.write(vec![
        DeskMessage::Transfer {
            note: "Handoff — phone\n\nx".into(),
            team: Some("No Such Team".into()),
        },
        DeskMessage::Ended("end".into()),
    ])
    .await;

    let calls = desk.calls().await;
    let after_start: Vec<(&str, &str, &Value)> = calls
        .iter()
        .skip_while(|(_, path, body)| {
            !(path == "conversations/1/messages"
                && body["content"]
                    .as_str()
                    .is_some_and(|c| c.starts_with("Handoff")))
        })
        .map(|(verb, path, body)| (verb.as_str(), path.as_str(), body))
        .collect();
    assert_eq!(
        after_start,
        [
            (
                "POST",
                "conversations/1/messages",
                &transfer_note("Handoff — phone\n\nx")
            ),
            ("GET", "teams", &Value::Null),
            (
                "POST",
                "conversations/1/toggle_status",
                &json!({ "status": "open" })
            ),
            ("POST", "conversations/1/messages", &note("end")),
        ]
    );
}

#[tokio::test]
async fn no_conversation_means_the_call_still_runs_to_its_end() {
    let desk = Desk::start().await;
    desk.mount("GET", "contacts/search", 500, "{}").await;

    desk.write(vec![
        line(Speaker::Caller, "Hello"),
        DeskMessage::Ended("end".into()),
    ])
    .await;

    assert!(desk.posted(1).await.is_empty());
}

// Chatwoot names the sender of a message from the token that wrote it, and only a bot that opens a
// conversation sets off its handoff to staff.
#[tokio::test]
async fn the_bot_writes_and_the_staff_token_only_finds_the_contact_and_the_teams() {
    let desk = Desk::start().await;
    desk.known_caller().await;
    desk.mount("GET", "teams", 200, fixture("teams")).await;
    desk.mount("POST", "conversations/1/assignments", 200, "{}")
        .await;
    desk.mount(
        "POST",
        "conversations/1/toggle_status",
        200,
        fixture("bot_handoff_opened"),
    )
    .await;

    desk.write(vec![
        line(Speaker::Caller, "My console is dead."),
        line(Speaker::Agent, "I am sorry to hear that."),
        DeskMessage::Transfer {
            note: "Handoff — phone\n\nThe console is dead.".into(),
            team: Some("Probe Repairs".into()),
        },
        DeskMessage::Ended("end".into()),
    ])
    .await;

    let calls = desk.tokens().await;
    let used_by = |token: &str| -> Vec<(String, String)> {
        calls
            .iter()
            .filter(|(_, _, who)| who == token)
            .map(|(verb, route, _)| (verb.clone(), route.clone()))
            .collect()
    };
    let get = |route: &str| ("GET".to_owned(), route.to_owned());
    let post = |route: &str| ("POST".to_owned(), route.to_owned());
    assert_eq!(
        used_by(STAFF),
        [
            get("contacts/search"),
            get("contacts/7/conversations"),
            get("teams")
        ]
    );
    assert_eq!(
        used_by(BOT),
        [
            post("conversations/1/messages"),
            post("conversations/1/messages"),
            post("conversations/1/messages"),
            post("conversations/1/messages"),
            post("conversations/1/assignments"),
            post("conversations/1/toggle_status"),
            post("conversations/1/messages"),
        ]
    );
}

// Inbox 1 is set to reopen the same conversation: Chatwoot gives back the contact's conversation
// when a new one is asked for with the contact's own key in that inbox.
#[tokio::test]
async fn a_known_caller_with_only_a_resolved_conversation_keeps_it() {
    let desk = Desk::start().await;
    desk.mount(
        "GET",
        "contacts/search",
        200,
        fixture("phone_contacts_found"),
    )
    .await;
    let mut earlier: Value = serde_json::from_str(&fixture("contact_conversations")).unwrap();
    earlier["payload"][0]["status"] = json!("resolved");
    desk.mount("GET", "contacts/7/conversations", 200, earlier.to_string())
        .await;
    // Chatwoot's answer for a key that already has a conversation: that conversation, 1.
    let mut reused: Value = serde_json::from_str(&fixture("phone_conversation_created")).unwrap();
    reused["id"] = json!(1);
    desk.mount("POST", "conversations", 200, reused.to_string())
        .await;
    desk.mount(
        "POST",
        "conversations/1/messages",
        200,
        fixture("message_created"),
    )
    .await;

    desk.write(vec![
        line(Speaker::Caller, "My console is dead again."),
        DeskMessage::Ended("end".into()),
    ])
    .await;

    let calls = desk.calls().await;
    let asked_for = calls
        .iter()
        .find(|(verb, route, _)| verb == "POST" && route == "conversations")
        .map(|(_, _, body)| body["source_id"].clone());
    assert_eq!(
        asked_for,
        Some(json!("5f0c6c2e-0000-4000-8000-000000000007"))
    );
    assert_eq!(
        desk.posted(1)
            .await
            .iter()
            .map(|body| body["content"].as_str().unwrap().to_owned())
            .collect::<Vec<_>>(),
        [
            "📞 AI phone call from +12015550100",
            "My console is dead again.",
            "end"
        ]
    );
}
