#![allow(dead_code, unused_imports)] // each test file uses part of this
//! A chat program wired to a Chatwoot that wiremock plays and an Open WebUI that a fake plays.

mod call;
mod fake_assistant;
mod reply;
mod world;

pub use call::Call;
pub use fake_assistant::FakeAssistant;
pub use reply::Reply;
pub use world::World;

use serde_json::{Value, json};
use wiremock::ResponseTemplate;

pub const ACCOUNT: u64 = 7;
pub const STAFF_TOKEN: &str = "admin-token";
pub const BOT_TOKEN: &str = "bot-token";
/// The chats: the inbox of a site, answered by `guest`, and of a shop, answered by `shop-guest`.
pub const CHAT_INBOX: u64 = 5;
pub const SHOP_INBOX: u64 = 6;

pub fn fixture(name: &str) -> String {
    std::fs::read_to_string(format!("tests/fixtures/{name}.json")).unwrap()
}

pub fn json_reply(status: u16, body: impl Into<String>) -> ResponseTemplate {
    ResponseTemplate::new(status).set_body_raw(body.into(), "application/json")
}

/// A Chatwoot `message_created` webhook for a conversation in the first chat's inbox.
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
        "inbox": { "id": CHAT_INBOX, "name": "Website" },
        "conversation": { "id": conversation, "inbox_id": CHAT_INBOX, "status": status },
    })
}
