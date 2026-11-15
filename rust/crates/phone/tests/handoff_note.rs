mod support;

use axum::Router;
use axum::body::{Body, to_bytes};
use axum::http::{Request, StatusCode};
use chatwoot::ChatwootClient;
use phone::handoff_note;
use secrecy::SecretString;
use serde_json::{Value, json};
use support::fixture;
use tower::ServiceExt;
use url::Url;
use wiremock::matchers::{method, path};
use wiremock::{Mock, MockServer, ResponseTemplate};

/// The phone inbox of the recorded conversations.
const PHONE_INBOX: u64 = 1;

async fn mount(server: &MockServer, route: &str, body: String) {
    Mock::given(method("GET"))
        .and(path(format!("/api/v1/accounts/2/{route}")))
        .respond_with(ResponseTemplate::new(200).set_body_raw(body, "application/json"))
        .mount(server)
        .await;
}

/// The private route of the program, with a Chatwoot that holds the recorded contact `+12015550100`
/// and its conversation. `messages` is the recorded message page of that conversation.
async fn route_with_caller(messages: &str) -> (MockServer, Router) {
    let server = MockServer::start().await;
    mount(&server, "contacts/search", fixture("phone_contacts_found")).await;
    mount(
        &server,
        "contacts/7/conversations",
        fixture("contact_conversations"),
    )
    .await;
    mount(&server, "conversations/1/messages", fixture(messages)).await;
    let router = router_for(&server);
    (server, router)
}

fn router_for(server: &MockServer) -> Router {
    handoff_note::router(
        ChatwootClient::new(
            Url::parse(&server.uri()).unwrap(),
            2,
            SecretString::from("staff"),
            None,
        ),
        PHONE_INBOX,
    )
}

async fn post_note(router: Router, number: &str) -> (StatusCode, Value) {
    let response = router
        .oneshot(
            Request::post("/handoff-note")
                .header("content-type", "application/json")
                .body(Body::from(json!({ "caller_number": number }).to_string()))
                .unwrap(),
        )
        .await
        .unwrap();
    let status = response.status();
    let body = to_bytes(response.into_body(), usize::MAX).await.unwrap();
    (status, serde_json::from_slice(&body).unwrap_or(Value::Null))
}

// A newer private note that starts the same way but has no hidden pair is not a transfer note.
#[tokio::test]
async fn a_caller_with_a_transfer_note_gets_its_text_as_chatwoot_holds_it() {
    let (_server, router) = route_with_caller("handoff_note_messages").await;

    let (status, body) = post_note(router, "+12015550100").await;

    assert_eq!(status, StatusCode::OK);
    assert_eq!(
        body,
        json!({
            "note": "Handoff — web chat\n\nAsked why the x80 belt slips after a week. Wants a technician visit."
        })
    );
}

#[tokio::test]
async fn a_caller_staff_do_not_know_gets_no_note() {
    let server = MockServer::start().await;
    mount(&server, "contacts/search", r#"{"payload":[]}"#.to_owned()).await;

    let (status, body) = post_note(router_for(&server), "+12015550100").await;

    assert_eq!(status, StatusCode::OK);
    assert_eq!(body, json!({ "note": null }));
}

#[tokio::test]
async fn a_caller_whose_conversation_has_no_transfer_note_gets_no_note() {
    let (_server, router) = route_with_caller("phone_conversation_messages").await;

    let (status, body) = post_note(router, "+12015550100").await;

    assert_eq!(status, StatusCode::OK);
    assert_eq!(body, json!({ "note": null }));
}

// Words a visitor typed are no staff note, even when they start like one.
#[tokio::test]
async fn a_public_message_with_the_hidden_pair_is_no_note() {
    let (_server, router) = route_with_caller("handoff_note_messages_public").await;

    let (status, body) = post_note(router, "+12015550100").await;

    assert_eq!(status, StatusCode::OK);
    assert_eq!(body, json!({ "note": null }));
}

#[tokio::test]
async fn a_chatwoot_error_is_not_a_200() {
    let server = MockServer::start().await;
    Mock::given(method("GET"))
        .and(path("/api/v1/accounts/2/contacts/search"))
        .respond_with(ResponseTemplate::new(500).set_body_raw("boom", "text/plain"))
        .mount(&server)
        .await;

    let (status, _) = post_note(router_for(&server), "+12015550100").await;

    assert_eq!(status, StatusCode::BAD_GATEWAY);
}
