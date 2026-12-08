mod support;

use goto::Error;
use support::{ACCESS_TOKEN, client, fixture, json_reply, mount_token};
use wiremock::matchers::{body_string, header, method, path};
use wiremock::{Mock, MockServer};

#[tokio::test]
async fn token_is_swapped_once_and_cached() {
    let server = MockServer::start().await;
    Mock::given(method("POST"))
        .and(path("/oauth/token"))
        .and(header(
            "authorization",
            "Basic Y2xpZW50LWlkOmNsaWVudC1zZWNyZXQ=",
        ))
        .and(body_string(
            "grant_type=personal_access_token&pat=probe-pat",
        ))
        .respond_with(json_reply(200, fixture("token_swapped")))
        .expect(1)
        .mount(&server)
        .await;
    Mock::given(method("GET"))
        .and(path("/voice-admin/v1/extensions"))
        .and(header("authorization", format!("Bearer {ACCESS_TOKEN}")))
        .respond_with(json_reply(200, r#"{"items":[]}"#))
        .expect(2)
        .mount(&server)
        .await;

    let client = client(&server);
    client.voice_admin().extension_numbers().await.unwrap();
    client.voice_admin().extension_numbers().await.unwrap();
}

#[tokio::test]
async fn token_inside_the_safety_margin_is_swapped_again() {
    let server = MockServer::start().await;
    // 30 s left is under the minute kept in reserve, so the token is not used twice.
    Mock::given(method("POST"))
        .and(path("/oauth/token"))
        .respond_with(json_reply(
            200,
            r#"{"access_token":"fake-goto-access-token","expires_in":30}"#,
        ))
        .expect(2)
        .mount(&server)
        .await;
    Mock::given(method("GET"))
        .and(path("/voice-admin/v1/extensions"))
        .respond_with(json_reply(200, r#"{"items":[]}"#))
        .mount(&server)
        .await;

    let client = client(&server);
    client.voice_admin().extension_numbers().await.unwrap();
    client.voice_admin().extension_numbers().await.unwrap();
}

#[tokio::test]
async fn unauthorized_answer_drops_the_token() {
    let server = MockServer::start().await;
    Mock::given(method("POST"))
        .and(path("/oauth/token"))
        .respond_with(json_reply(200, fixture("token_swapped")))
        .expect(2)
        .mount(&server)
        .await;
    Mock::given(method("POST"))
        .and(path("/web-calls/v1/calls/0_wOpK1rucf7/blind-transfer"))
        .respond_with(json_reply(401, "{}"))
        .up_to_n_times(1)
        .mount(&server)
        .await;
    Mock::given(method("POST"))
        .and(path("/web-calls/v1/calls/0_wOpK1rucf7/blind-transfer"))
        .respond_with(wiremock::ResponseTemplate::new(204))
        .mount(&server)
        .await;

    let client = client(&server);
    let refused = client
        .web_calls()
        .blind_transfer("0_wOpK1rucf7", "0020")
        .await
        .unwrap_err();
    assert!(matches!(refused, Error::Api { status: 401, .. }));
    client
        .web_calls()
        .blind_transfer("0_wOpK1rucf7", "0020")
        .await
        .unwrap();
}

#[tokio::test]
async fn refused_swap_is_an_api_error_with_the_reason() {
    let server = MockServer::start().await;
    Mock::given(method("POST"))
        .and(path("/oauth/token"))
        .respond_with(json_reply(401, fixture("token_invalid_client")))
        .mount(&server)
        .await;

    let error = client(&server)
        .voice_admin()
        .extension_numbers()
        .await
        .unwrap_err();

    match error {
        Error::Api { status, body } => {
            assert_eq!(status, 401);
            assert!(body.contains("invalid_client"));
        }
        other => panic!("expected Error::Api, got {other:?}"),
    }
}

#[tokio::test]
async fn concurrent_callers_share_one_swap() {
    let server = MockServer::start().await;
    mount_token(&server).await;
    Mock::given(method("GET"))
        .and(path("/voice-admin/v1/extensions"))
        .respond_with(json_reply(200, r#"{"items":[]}"#))
        .mount(&server)
        .await;
    let client = client(&server);

    let admin = client.voice_admin();
    let (a, b, c) = tokio::join!(
        admin.extension_numbers(),
        admin.extension_numbers(),
        admin.extension_numbers(),
    );
    a.unwrap();
    b.unwrap();
    c.unwrap();

    let swaps = server
        .received_requests()
        .await
        .unwrap()
        .iter()
        .filter(|request| request.url.path() == "/oauth/token")
        .count();
    assert_eq!(swaps, 1);
}

#[tokio::test]
async fn the_scopes_the_token_answer_lists_are_kept() {
    let server = MockServer::start().await;
    mount_token(&server).await;

    let scopes = client(&server).granted_scopes().await.unwrap();

    assert_eq!(
        scopes.unwrap(),
        [
            "call-events.v1.notifications.manage",
            "call-events.v1.events.read"
        ]
    );
}
