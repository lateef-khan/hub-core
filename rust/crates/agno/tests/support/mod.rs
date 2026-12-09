#![allow(dead_code)]
//! A stand-in for the Hub's AgentOS: wiremock answers with event streams in Agno's SSE format,
//! and the notes are checked with the public half of the client's key.

use std::collections::BTreeMap;

use agno::{AgnoClient, RunKey};
use jsonwebtoken::{Algorithm, DecodingKey, Validation};
use secrecy::SecretString;
use serde_json::Value;
use url::Url;
use wiremock::{MockServer, Request, ResponseTemplate};

/// RFC 8032 section 7.1, test 1: the secret key in PKCS#8 PEM.
pub const KEY_PEM: &str = "-----BEGIN PRIVATE KEY-----\nMC4CAQAwBQYDK2VwBCIEIJ1hsZ3v/VpguoRK9JLsLMREScVpezJpGXA7rAMcrn9g\n-----END PRIVATE KEY-----\n";

/// RFC 8032 section 7.1, test 1: the public key, base64url.
pub const PUBLIC_X: &str = "11qYAYKxCrfVS_7TyWQHOg7hcvPapiMlrwIaaPcHURo";

pub fn key() -> RunKey {
    RunKey::from_pem(&SecretString::from(KEY_PEM)).unwrap()
}

pub fn client(server: &MockServer) -> AgnoClient {
    AgnoClient::new(Url::parse(&server.uri()).unwrap(), key())
}

pub fn sse(name: &str) -> ResponseTemplate {
    let body = std::fs::read_to_string(format!("tests/fixtures/{name}.sse")).unwrap();
    ResponseTemplate::new(200).set_body_raw(body, "text/event-stream")
}

/// The claims of the request's note, once its signature, its audience and its time check out.
pub fn note_claims(request: &Request) -> Value {
    let bearer = request.headers["authorization"].to_str().unwrap();
    let note = bearer.strip_prefix("Bearer ").unwrap();
    let mut validation = Validation::new(Algorithm::EdDSA);
    validation.set_audience(&["hub-agno"]);
    let key = DecodingKey::from_ed_components(PUBLIC_X).unwrap();
    jsonwebtoken::decode::<Value>(note, &key, &validation)
        .unwrap()
        .claims
}

pub fn form(request: &Request) -> BTreeMap<String, String> {
    url::form_urlencoded::parse(&request.body)
        .into_owned()
        .collect()
}
