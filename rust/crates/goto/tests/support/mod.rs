#![allow(dead_code)] // each test file uses part of this

use goto::{Endpoints, GoToClient, GoToCredentials};
use secrecy::SecretString;
use serde_json::Value;
use url::Url;
use wiremock::matchers::{method, path};
use wiremock::{Mock, MockServer, ResponseTemplate};

pub const ACCOUNT_KEY: &str = "1234567890123456789";
pub const ACCESS_TOKEN: &str = "fake-goto-access-token";

pub fn fixture(name: &str) -> String {
    std::fs::read_to_string(format!("tests/fixtures/{name}.json")).unwrap()
}

pub fn fixture_json(name: &str) -> Value {
    serde_json::from_str(&fixture(name)).unwrap()
}

pub fn json_reply(status: u16, body: impl Into<String>) -> ResponseTemplate {
    ResponseTemplate::new(status).set_body_raw(body.into(), "application/json")
}

pub fn credentials() -> GoToCredentials {
    GoToCredentials {
        client_id: "client-id".into(),
        client_secret: SecretString::from("client-secret"),
        pat: SecretString::from("probe-pat"),
        account_key: Some(ACCOUNT_KEY.into()),
    }
}

/// A client whose every host is the mock server; the paths tell the hosts apart.
pub fn client(server: &MockServer) -> GoToClient {
    let base = Url::parse(&server.uri()).unwrap();
    GoToClient::with_endpoints(
        credentials(),
        Endpoints {
            token: base.join("oauth/token").unwrap(),
            api: base.clone(),
            admin: base.clone(),
            web_calls: base,
        },
    )
}

/// The token swap answers with the recorded token, as many times as it is asked.
pub async fn mount_token(server: &MockServer) {
    Mock::given(method("POST"))
        .and(path("/oauth/token"))
        .respond_with(json_reply(200, fixture("token_swapped")))
        .mount(server)
        .await;
}
