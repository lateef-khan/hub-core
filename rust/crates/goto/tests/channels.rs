mod support;

use goto::{Error, Secret};
use serde_json::json;
use support::{ACCESS_TOKEN, client, fixture, json_reply, mount_token};
use wiremock::matchers::{body_json, header, method, path, query_param};
use wiremock::{Mock, MockServer, ResponseTemplate};

const WEBHOOK: &str = "https://hub.example.test/goto/webhook/probe";

#[tokio::test]
async fn webhook_channel_is_made_with_the_documented_body() {
    let server = MockServer::start().await;
    mount_token(&server).await;
    Mock::given(method("POST"))
        .and(path("/notification-channel/v1/channels/probe-channel"))
        .and(header("authorization", format!("Bearer {ACCESS_TOKEN}")))
        .and(body_json(json!({
            "channelType": "Webhook",
            "webhookChannelData": { "webhook": { "url": WEBHOOK } }
        })))
        .respond_with(json_reply(201, fixture("channel_created")))
        .expect(1)
        .mount(&server)
        .await;

    let channel = client(&server)
        .channels()
        .create_webhook("probe-channel", &Secret::new(WEBHOOK))
        .await
        .unwrap();

    assert_eq!(
        channel.channel_id,
        "Webhook.1252c4bf-ca42-43c3-8fcb-f3b2c8f0125f"
    );
    assert_eq!(channel.nickname, "probe-channel");
    assert_eq!(channel.webhook_url.unwrap().expose(), WEBHOOK);
    assert_eq!(channel.lifetime_seconds, 2_147_483_647);
}

#[tokio::test]
async fn channel_debug_shows_the_webhook_url_as_a_secret() {
    let server = MockServer::start().await;
    mount_token(&server).await;
    Mock::given(method("POST"))
        .respond_with(json_reply(201, fixture("channel_created")))
        .mount(&server)
        .await;

    let channel = client(&server)
        .channels()
        .create_webhook("probe-channel", &Secret::new(WEBHOOK))
        .await
        .unwrap();

    assert!(format!("{channel:?}").contains("webhook_url: Some(Secret(***))"));
}

#[tokio::test]
async fn failed_create_is_sent_once() {
    let server = MockServer::start().await;
    mount_token(&server).await;
    Mock::given(method("POST"))
        .and(path("/notification-channel/v1/channels/probe-channel"))
        .respond_with(ResponseTemplate::new(503))
        .expect(1)
        .mount(&server)
        .await;

    let error = client(&server)
        .channels()
        .create_webhook("probe-channel", &Secret::new(WEBHOOK))
        .await
        .unwrap_err();

    assert!(matches!(error, Error::Api { status: 503, .. }));
}

#[tokio::test]
async fn list_follows_the_next_page_marker() {
    let server = MockServer::start().await;
    mount_token(&server).await;
    Mock::given(method("GET"))
        .and(path("/notification-channel/v1/channels"))
        .and(query_param("pageSize", "100"))
        .and(query_param("pageMarker", "ZmFrZS1wYWdlLW1hcmtlcg"))
        .respond_with(json_reply(200, fixture("channels_matching")))
        .expect(1)
        .mount(&server)
        .await;
    Mock::given(method("GET"))
        .and(path("/notification-channel/v1/channels"))
        .and(query_param("pageSize", "100"))
        .respond_with(json_reply(200, fixture("channels_page_1")))
        .expect(1)
        .mount(&server)
        .await;

    let channels = client(&server).channels().list().await.unwrap();

    let nicknames: Vec<_> = channels.iter().map(|c| c.nickname.as_str()).collect();
    assert_eq!(nicknames, ["prod-channel", "probe-channel"]);
    assert_eq!(
        channels[0].webhook_url.as_ref().unwrap().expose(),
        "https://prod-channel.example.test/goto/webhook/prod"
    );
}

#[tokio::test]
async fn delete_goes_by_nickname_and_id() {
    let server = MockServer::start().await;
    mount_token(&server).await;
    Mock::given(method("DELETE"))
        .and(path(
            "/notification-channel/v1/channels/probe-channel/Webhook.9d6e3a10-44f2-4b8e-a1c7-5e2b8f60d913",
        ))
        .respond_with(ResponseTemplate::new(204))
        .expect(1)
        .mount(&server)
        .await;

    client(&server)
        .channels()
        .delete(
            "probe-channel",
            "Webhook.9d6e3a10-44f2-4b8e-a1c7-5e2b8f60d913",
        )
        .await
        .unwrap();
}

#[tokio::test]
async fn delete_of_a_gone_channel_is_ok() {
    let server = MockServer::start().await;
    mount_token(&server).await;
    Mock::given(method("DELETE"))
        .respond_with(json_reply(404, fixture("channel_not_found")))
        .expect(1)
        .mount(&server)
        .await;

    client(&server)
        .channels()
        .delete(
            "probe-channel",
            "Webhook.9d6e3a10-44f2-4b8e-a1c7-5e2b8f60d913",
        )
        .await
        .unwrap();
}
