#![allow(dead_code, unused_imports)] // each test file uses part of this
//! A web chat program wired to a Chatwoot that wiremock plays and an Open WebUI that a fake plays.

mod call;
mod fake_assistant;
mod reply;
mod world;

pub use call::Call;
pub use fake_assistant::FakeAssistant;
pub use reply::Reply;
pub use world::World;

use chrono::{DateTime, Utc};
use serde_json::{Value, json};
use wiremock::ResponseTemplate;

pub const ACCOUNT: u64 = 7;
pub const STAFF_TOKEN: &str = "admin-token";
pub const BOT_TOKEN: &str = "bot-token";
pub const HOURS_INBOX: u64 = 3;
pub const WEBSITE_INBOX: u64 = 5;

pub fn fixture(name: &str) -> String {
    std::fs::read_to_string(format!("tests/fixtures/{name}.json")).unwrap()
}

pub fn json_reply(status: u16, body: impl Into<String>) -> ResponseTemplate {
    ResponseTemplate::new(status).set_body_raw(body.into(), "application/json")
}

pub fn at(time: &str) -> DateTime<Utc> {
    time.parse().unwrap()
}

/// A Chatwoot `message_created` webhook for a conversation in the Web chat inbox.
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
        "inbox": { "id": WEBSITE_INBOX, "name": "Web chat" },
        "conversation": { "id": conversation, "inbox_id": WEBSITE_INBOX, "status": status },
    })
}
