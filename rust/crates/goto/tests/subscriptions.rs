mod support;

use goto::Error;
use serde_json::json;
use support::{ACCOUNT_KEY, client, fixture, fixture_json, json_reply, mount_token};
use wiremock::matchers::{body_json, method, path, query_param};
use wiremock::{Mock, MockServer};

const CHANNEL: &str = "Webhook.1252c4bf-ca42-43c3-8fcb-f3b2c8f0125f";

#[tokio::test]
async fn multi_status_call_event_subscription_is_a_success() {
    let server = MockServer::start().await;
    mount_token(&server).await;
    Mock::given(method("POST"))
        .and(path("/call-events/v1/subscriptions"))
        .and(body_json(json!({
            "channelId": CHANNEL,
            "accountKeys": [{ "id": ACCOUNT_KEY, "events": ["STARTING", "ACTIVE", "ENDING"] }]
        })))
        .respond_with(json_reply(207, fixture("subscription_created")))
        .expect(1)
        .mount(&server)
        .await;

    client(&server)
        .subscriptions()
        .subscribe_to_call_events(CHANNEL)
        .await
        .unwrap();
}

#[tokio::test]
async fn call_event_subscription_refused_for_an_account_key_is_an_error() {
    let server = MockServer::start().await;
    mount_token(&server).await;
    Mock::given(method("POST"))
        .and(path("/call-events/v1/subscriptions"))
        .respond_with(json_reply(
            207,
            r#"{"accountKeys":[{"id":"1234567890123456789","status":403,"message":"Forbidden"}]}"#,
        ))
        .mount(&server)
        .await;

    let error = client(&server)
        .subscriptions()
        .subscribe_to_call_events(CHANNEL)
        .await
        .unwrap_err();

    assert!(matches!(error, Error::SubscriptionRefused(body) if body.contains("Forbidden")));
}

#[tokio::test]
async fn subscribed_accounts_are_read_for_one_channel() {
    let server = MockServer::start().await;
    mount_token(&server).await;
    Mock::given(method("GET"))
        .and(path("/call-events/v1/subscriptions"))
        .and(query_param("channelId", CHANNEL))
        .respond_with(json_reply(200, fixture("subscriptions_read")))
        .expect(1)
        .mount(&server)
        .await;

    let accounts = client(&server)
        .subscriptions()
        .call_event_account_keys(CHANNEL)
        .await
        .unwrap();

    assert_eq!(accounts, [ACCOUNT_KEY]);
}

#[tokio::test]
async fn a_null_account_key_is_skipped() {
    let server = MockServer::start().await;
    mount_token(&server).await;
    let mut answer = fixture_json("subscriptions_read");
    answer["accountKeys"]
        .as_array_mut()
        .unwrap()
        .insert(0, serde_json::Value::Null);
    Mock::given(method("GET"))
        .and(path("/call-events/v1/subscriptions"))
        .respond_with(json_reply(200, answer.to_string()))
        .mount(&server)
        .await;

    let accounts = client(&server)
        .subscriptions()
        .call_event_account_keys(CHANNEL)
        .await
        .unwrap();

    assert_eq!(accounts, [ACCOUNT_KEY]);
}

#[tokio::test]
async fn channel_with_no_subscription_reads_as_no_accounts() {
    let server = MockServer::start().await;
    mount_token(&server).await;
    Mock::given(method("GET"))
        .and(path("/call-events/v1/subscriptions"))
        .respond_with(json_reply(200, fixture("subscriptions_none")))
        .mount(&server)
        .await;

    let accounts = client(&server)
        .subscriptions()
        .call_event_account_keys(CHANNEL)
        .await
        .unwrap();

    assert!(accounts.is_empty());
}

#[tokio::test]
async fn report_subscription_goto_confirms_is_a_success() {
    let server = MockServer::start().await;
    mount_token(&server).await;
    Mock::given(method("POST"))
        .and(path("/call-events-report/v1/subscriptions"))
        .and(body_json(json!({
            "channelId": CHANNEL,
            "eventTypes": ["REPORT_SUMMARY"],
            "accountKeys": [ACCOUNT_KEY]
        })))
        .respond_with(json_reply(200, fixture("report_subscription_created")))
        .expect(1)
        .mount(&server)
        .await;

    client(&server)
        .subscriptions()
        .subscribe_to_call_reports(CHANNEL)
        .await
        .unwrap();
}

#[tokio::test]
async fn report_subscription_goto_does_not_confirm_is_refused_with_its_body() {
    let server = MockServer::start().await;
    mount_token(&server).await;
    Mock::given(method("POST"))
        .and(path("/call-events-report/v1/subscriptions"))
        .respond_with(json_reply(200, r#"{"items":[]}"#))
        .mount(&server)
        .await;

    let error = client(&server)
        .subscriptions()
        .subscribe_to_call_reports(CHANNEL)
        .await
        .unwrap_err();

    assert!(matches!(error, Error::SubscriptionRefused(body) if body == r#"{"items":[]}"#));
}
