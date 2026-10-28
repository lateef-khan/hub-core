#![allow(dead_code, unused_imports)] // each test file uses part of this
//! A stand-in for Open WebUI: wiremock answers the REST calls and keeps the saved chat.

mod fake_open_webui;
mod finish;

pub use fake_open_webui::FakeOpenWebUi;
pub use finish::Finish;

use open_webui::OpenWebUiClient;
use secrecy::SecretString;
use url::Url;
use wiremock::{MockServer, ResponseTemplate};

// An API key, which is what the hub signs in with.
pub const TOKEN: &str = "sk-0123456789abcdef0123456789abcdef";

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
