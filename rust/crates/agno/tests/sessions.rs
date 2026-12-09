mod support;

use agno::models::Session;
use serde_json::json;
use support::{client, note_claims};
use wiremock::matchers::{method, path};
use wiremock::{Mock, MockServer, ResponseTemplate};

#[tokio::test]
async fn delete_removes_the_session_with_a_note_that_only_deletes() {
    let server = MockServer::start().await;
    Mock::given(method("DELETE"))
        .and(path("/sessions/session-1"))
        .respond_with(ResponseTemplate::new(204))
        .expect(1)
        .mount(&server)
        .await;

    client(&server)
        .sessions()
        .delete(&Session::resume("session-1", "chatwoot:12"))
        .await
        .unwrap();

    let requests = server.received_requests().await.unwrap();
    let claims = note_claims(&requests[0]);
    assert_eq!(claims["sub"], "chatwoot:12");
    assert_eq!(claims["scopes"], json!(["sessions:delete"]));
    assert!(claims.get("act").is_none());
}
