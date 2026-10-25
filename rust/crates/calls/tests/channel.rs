mod support;

use calls::channel::ChannelKeeper;
use secrecy::SecretString;
use serde_json::{Value, json};
use support::{ACCOUNT_KEY, Logs, Reply, goto_replaying, lines, ok, requests, status, with};

const CHANNELS: &str = "/notification-channel/v1/channels";
const CHANNEL: &str = "Webhook.1252c4bf-ca42-43c3-8fcb-f3b2c8f0125f";
const STALE: &str = "Webhook.9d6e3a10-44f2-4b8e-a1c7-5e2b8f60d913";

/// One run of the channel job against GoTo's recorded answers. The webhook address is
/// `https://hub.example.test/goto/webhook/probe` and the nickname is `probe-channel`.
async fn keep_once(replies: Vec<Reply>) -> (wiremock::MockServer, Result<(), calls::Error>) {
    let (server, goto) = goto_replaying(replies).await;
    let keeper = ChannelKeeper::new(
        goto,
        "probe-channel".into(),
        SecretString::from("https://hub.example.test/goto/webhook/probe"),
        ACCOUNT_KEY.into(),
    );
    let result = keeper.keep_once().await;
    (server, result)
}

#[tokio::test]
async fn a_stale_channel_is_deleted_and_a_new_one_made_and_subscribed_to_calls_and_reports() {
    let (server, result) = keep_once(vec![
        ok("channels_stale"),
        status(204),
        with(201, "channel_created"),
        ok("subscriptions_none"),
        with(207, "subscription_created"),
        ok("report_subscriptions_none"),
        ok("report_subscription_created"),
    ])
    .await;

    result.unwrap();

    // The channel of another environment, with another nickname, is never touched.
    assert_eq!(
        lines(&server).await,
        [
            format!("GET {CHANNELS}?pageSize=100"),
            format!("DELETE {CHANNELS}/probe-channel/{STALE}"),
            format!("POST {CHANNELS}/probe-channel"),
            format!("GET /call-events/v1/subscriptions?channelId={CHANNEL}"),
            "POST /call-events/v1/subscriptions".to_owned(),
            format!("GET /call-events-report/v1/subscriptions?channelId={CHANNEL}"),
            "POST /call-events-report/v1/subscriptions".to_owned(),
        ]
    );
}

#[tokio::test]
async fn a_matching_channel_subscribed_to_both_is_kept_as_it_is() {
    let (server, result) = keep_once(vec![
        ok("channels_matching"),
        ok("subscriptions_read"),
        ok("report_subscriptions_read"),
    ])
    .await;

    result.unwrap();

    assert_eq!(
        lines(&server).await,
        [
            format!("GET {CHANNELS}?pageSize=100"),
            format!("GET /call-events/v1/subscriptions?channelId={CHANNEL}"),
            format!("GET /call-events-report/v1/subscriptions?channelId={CHANNEL}"),
        ]
    );
}

#[tokio::test]
async fn a_channel_with_call_events_but_no_reports_is_subscribed_to_reports() {
    let (server, result) = keep_once(vec![
        ok("channels_matching"),
        ok("subscriptions_read"),
        ok("report_subscriptions_none"),
        ok("report_subscription_created"),
    ])
    .await;

    result.unwrap();

    let seen = requests(&server).await;
    let subscribe = seen.last().unwrap();
    assert_eq!(
        subscribe.line(),
        "POST /call-events-report/v1/subscriptions"
    );
    assert_eq!(
        serde_json::from_str::<Value>(&subscribe.body).unwrap(),
        json!({"channelId": CHANNEL, "eventTypes": ["REPORT_SUMMARY"], "accountKeys": [ACCOUNT_KEY]})
    );
}

#[tokio::test]
async fn a_stale_channel_that_is_gone_already_still_leads_to_a_create() {
    let (server, result) = keep_once(vec![
        ok("channels_stale"),
        with(404, "channel_not_found"),
        with(201, "channel_created"),
        ok("subscriptions_read"),
        ok("report_subscriptions_read"),
    ])
    .await;

    result.unwrap();

    let methods: Vec<String> = requests(&server)
        .await
        .into_iter()
        .map(|seen| seen.method)
        .collect();
    assert_eq!(methods, ["GET", "DELETE", "POST", "GET", "GET"]);
}

#[tokio::test]
async fn the_matching_channel_on_a_later_page_is_found() {
    let (server, result) = keep_once(vec![
        ok("channels_page_1"),
        ok("channels_matching"),
        ok("subscriptions_read"),
        ok("report_subscriptions_read"),
    ])
    .await;

    result.unwrap();

    assert_eq!(
        lines(&server).await,
        [
            format!("GET {CHANNELS}?pageSize=100"),
            format!("GET {CHANNELS}?pageSize=100&pageMarker=ZmFrZS1wYWdlLW1hcmtlcg"),
            format!("GET /call-events/v1/subscriptions?channelId={CHANNEL}"),
            format!("GET /call-events-report/v1/subscriptions?channelId={CHANNEL}"),
        ]
    );
}

#[tokio::test]
async fn a_failed_call_events_check_still_leaves_the_report_subscription_kept() {
    let (logs, _guard) = Logs::capture();
    let (server, result) = keep_once(vec![
        ok("channels_matching"),
        status(403),
        ok("report_subscriptions_none"),
        ok("report_subscription_created"),
    ])
    .await;

    result.unwrap();

    assert_eq!(
        lines(&server).await,
        [
            format!("GET {CHANNELS}?pageSize=100"),
            format!("GET /call-events/v1/subscriptions?channelId={CHANNEL}"),
            format!("GET /call-events-report/v1/subscriptions?channelId={CHANNEL}"),
            "POST /call-events-report/v1/subscriptions".to_owned(),
        ]
    );
    assert!(logs.lines().iter().any(|line| line.contains(&format!(
        "Could not keep the call-events subscription of GoTo channel {CHANNEL}."
    ))));
}

#[tokio::test]
async fn a_failed_report_check_still_leaves_the_call_events_subscription_kept_and_the_run_does_not_fail()
 {
    let (logs, _guard) = Logs::capture();
    let (server, result) = keep_once(vec![
        ok("channels_matching"),
        ok("subscriptions_none"),
        with(207, "subscription_created"),
        status(403),
    ])
    .await;

    result.unwrap();

    assert!(
        lines(&server)
            .await
            .contains(&"POST /call-events/v1/subscriptions".to_owned())
    );
    assert!(logs.lines().iter().any(|line| line.contains(&format!(
        "Could not keep the call-report subscription of GoTo channel {CHANNEL}."
    ))));
}
