#![allow(dead_code, unused_imports)] // each test file uses part of this
//! A stand-in for Open WebUI: wiremock answers the REST calls and keeps the saved chat, and a
//! small socket.io server replays recorded events once the completion request names the reply
//! they belong to.

mod after;
mod fake_chat;
mod fake_socket;
mod trigger;

pub use after::After;
pub use fake_chat::FakeChat;
pub use fake_socket::FakeSocket;
pub use trigger::Trigger;

use open_webui::OpenWebUiClient;
use secrecy::SecretString;
use url::Url;
use wiremock::{MockServer, ResponseTemplate};

// An API key, which is what the hub calls REST with.
pub const TOKEN: &str = "sk-0123456789abcdef0123456789abcdef";
// The sign-in token the stand-in gives for EMAIL and PASSWORD: the only token its socket accepts.
pub const JWT: &str = "eyJhbGciOiJIUzI1NiJ9.signed-in.token";
pub const EMAIL: &str = "hub@service.local";
pub const PASSWORD: &str = "the-hubs-password";
pub const SOCKET_SID: &str = "wZX3oN0bSVIhsaknAAAI";

pub fn fixture(name: &str) -> String {
    std::fs::read_to_string(format!("tests/fixtures/{name}.json")).unwrap()
}

pub fn json_reply(status: u16, body: impl Into<String>) -> ResponseTemplate {
    ResponseTemplate::new(status).set_body_raw(body.into(), "application/json")
}

pub fn client(server: &MockServer) -> OpenWebUiClient {
    OpenWebUiClient::new(
        Url::parse(&server.uri()).unwrap(),
        SecretString::from(TOKEN),
    )
}

/// A client that signs the socket in as the account, as hub-agents does.
pub fn signed_in_client(server: &MockServer, socket_url: Url) -> OpenWebUiClient {
    client(server)
        .with_socket_base(socket_url)
        .with_socket_login(EMAIL, SecretString::from(PASSWORD))
}
