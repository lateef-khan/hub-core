#![allow(dead_code, unused_imports)] // each test file uses part of this
//! A stand-in for Open WebUI: wiremock answers the REST calls, and a small socket.io server
//! replays recorded events once the completion request names the reply they belong to.

mod after;
mod fake_socket;
mod trigger;

pub use after::After;
pub use fake_socket::FakeSocket;
pub use trigger::Trigger;

use open_webui::OpenWebUiClient;
use secrecy::SecretString;
use url::Url;
use wiremock::{MockServer, ResponseTemplate};

pub const TOKEN: &str = "dummy-token";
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
