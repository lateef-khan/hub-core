mod support;

use goto::Error;
use serde_json::json;
use support::{ACCESS_TOKEN, client, fixture, json_reply, mount_token};
use wiremock::matchers::{body_json, header, method, path};
use wiremock::{Mock, MockServer, ResponseTemplate};

#[tokio::test]
async fn blind_transfer_204_is_ok() {
    let server = MockServer::start().await;
    mount_token(&server).await;
    Mock::given(method("POST"))
        .and(path("/web-calls/v1/calls/0_wOpK1rucf7/blind-transfer"))
        .and(header("authorization", format!("Bearer {ACCESS_TOKEN}")))
        .and(body_json(json!({ "dialString": "0020" })))
        .respond_with(ResponseTemplate::new(204))
        .expect(1)
        .mount(&server)
        .await;

    client(&server)
        .web_calls()
        .blind_transfer("0_wOpK1rucf7", "0020")
        .await
        .unwrap();
}

#[tokio::test]
async fn blind_transfer_409_is_error_with_body() {
    let server = MockServer::start().await;
    mount_token(&server).await;
    Mock::given(method("POST"))
        .and(path("/web-calls/v1/calls/0_wOpK1rucf7/blind-transfer"))
        .respond_with(json_reply(409, fixture("blind_transfer_refused")))
        .expect(1)
        .mount(&server)
        .await;

    let error = client(&server)
        .web_calls()
        .blind_transfer("0_wOpK1rucf7", "0020")
        .await
        .unwrap_err();

    match error {
        Error::Api { status, body } => {
            assert_eq!(status, 409);
            assert_eq!(body, fixture("blind_transfer_refused"));
        }
        other => panic!("expected Error::Api, got {other:?}"),
    }
}
