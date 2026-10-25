use secrecy::SecretString;
use std::sync::Arc;
use std::time::Duration;

use axum::Router;
use axum::body::Body;
use axum::http::{Method, Request, StatusCode};
use calls::event_queue::EventQueue;
use calls::webhook::{MAX_BODY_BYTES, WebhookState, router};
use goto::models::{Notification, NotificationContent};
use tower::ServiceExt;

mod support;

const WEBHOOK: &str = "/goto/webhook/probe";

fn app(secret: &str) -> (Router, Arc<EventQueue>) {
    let queue = Arc::new(EventQueue::new(EventQueue::CAPACITY));
    let state = WebhookState {
        secret: Some(SecretString::from(secret)),
        queue: queue.clone(),
    };
    (router(state), queue)
}

async fn send(app: Router, method: Method, path: &str, body: impl Into<Body>) -> StatusCode {
    app.oneshot(
        Request::builder()
            .method(method)
            .uri(path)
            .header("content-type", "application/json")
            .body(body.into())
            .unwrap(),
    )
    .await
    .unwrap()
    .status()
}

#[tokio::test]
async fn options_answers_ok_with_an_empty_body() {
    let (app, _queue) = app("probe");

    let response = app
        .oneshot(
            Request::builder()
                .method(Method::OPTIONS)
                .uri(WEBHOOK)
                .body(Body::empty())
                .unwrap(),
        )
        .await
        .unwrap();

    assert_eq!(response.status(), StatusCode::OK);
    let body = axum::body::to_bytes(response.into_body(), 1024)
        .await
        .unwrap();
    assert!(body.is_empty());
}

#[tokio::test]
async fn a_wrong_secret_is_not_found_for_options_and_post() {
    let (app, _queue) = app("probe");

    assert_eq!(
        send(
            app.clone(),
            Method::OPTIONS,
            "/goto/webhook/guess",
            Body::empty()
        )
        .await,
        StatusCode::NOT_FOUND
    );
    assert_eq!(
        send(
            app,
            Method::POST,
            "/goto/webhook/guess",
            r#"{"type":"call-events"}"#
        )
        .await,
        StatusCode::NOT_FOUND
    );
}

#[tokio::test]
async fn with_no_secret_set_every_post_is_not_found() {
    let queue = Arc::new(EventQueue::new(EventQueue::CAPACITY));
    let app = router(WebhookState {
        secret: None,
        queue,
    });

    assert_eq!(
        send(app.clone(), Method::POST, "/goto/webhook/", "{}").await,
        StatusCode::NOT_FOUND
    );
    assert_eq!(
        send(app, Method::POST, "/goto/webhook/probe", "{}").await,
        StatusCode::NOT_FOUND
    );
}

#[tokio::test]
async fn a_body_over_the_cap_is_refused() {
    let (app, _queue) = app("probe");
    let too_big = format!(r#"{{"pad":"{}"}}"#, "x".repeat(MAX_BODY_BYTES));

    assert_eq!(
        send(app, Method::POST, WEBHOOK, too_big).await,
        StatusCode::PAYLOAD_TOO_LARGE
    );
}

#[tokio::test]
async fn a_body_that_is_not_json_is_a_bad_request() {
    let (app, _queue) = app("probe");

    assert_eq!(
        send(app, Method::POST, WEBHOOK, "not json").await,
        StatusCode::BAD_REQUEST
    );
}

#[tokio::test]
async fn a_good_post_is_answered_and_the_event_reaches_the_queue() {
    let (app, queue) = app("probe");

    let status = send(app, Method::POST, WEBHOOK, support::fixture("call_ringing")).await;

    assert_eq!(status, StatusCode::OK);
    let received: Notification = tokio::time::timeout(Duration::from_secs(5), queue.next())
        .await
        .unwrap();
    match received.content {
        NotificationContent::CallState(event) => assert_eq!(
            event.metadata.conversation_space_id,
            "8a484291-cc5e-31f1-afd2-c9f0eea271d2"
        ),
        other => panic!("expected a call-state event, got {other:?}"),
    }
}

#[tokio::test]
async fn json_that_is_no_notification_is_answered_ok() {
    for body in ["[]", "null", r#"{"source":5,"type":"call-state"}"#] {
        let (app, _queue) = app("probe");

        assert_eq!(
            send(app, Method::POST, WEBHOOK, body).await,
            StatusCode::OK,
            "{body}"
        );
    }
}

#[tokio::test]
async fn a_call_event_with_a_time_in_another_form_reaches_the_queue() {
    let (app, queue) = app("probe");
    let mut event: serde_json::Value =
        serde_json::from_str(&support::fixture("call_ringing")).unwrap();
    event["timestamp"] = serde_json::json!(1790236599);

    let status = send(app, Method::POST, WEBHOOK, event.to_string()).await;

    assert_eq!(status, StatusCode::OK);
    let received: Notification = tokio::time::timeout(Duration::from_secs(5), queue.next())
        .await
        .unwrap();
    assert!(matches!(
        received.content,
        NotificationContent::CallState(_)
    ));
}
