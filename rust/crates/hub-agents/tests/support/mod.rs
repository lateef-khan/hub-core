#![allow(dead_code)]
// each test file uses part of this
// figment's Jail closure must return figment::Error, which is large.
#![allow(clippy::result_large_err)]

mod fake_chatwoot;
mod fake_open_webui;

pub use fake_chatwoot::FakeChatwoot;
pub use fake_open_webui::{FakeOpenWebUi, PASSWORD};

use std::future::Future;
use std::time::Duration;

use axum::Router;
use axum::body::Body;
use axum::http::{Request, StatusCode};
use figment::Jail;
use serde_json::Value;
use tower::ServiceExt;

/// Runs `test` with these environment variables set and no others of the program's, the way a
/// container starts it.
pub fn with_env<F, Fut>(vars: &[(&str, &str)], test: F)
where
    F: FnOnce() -> Fut,
    Fut: Future<Output = ()>,
{
    Jail::expect_with(|jail| {
        for (name, value) in vars {
            jail.set_env(name, value);
        }
        tokio::runtime::Builder::new_multi_thread()
            .enable_all()
            .build()
            .unwrap()
            .block_on(test());
        Ok(())
    });
}

/// The status and the JSON body (null when there is none) of one request.
pub async fn send(app: &Router, request: Request<Body>) -> (StatusCode, Value) {
    let response = app.clone().oneshot(request).await.unwrap();
    let status = response.status();
    let bytes = axum::body::to_bytes(response.into_body(), usize::MAX)
        .await
        .unwrap();
    (
        status,
        serde_json::from_slice(&bytes).unwrap_or(Value::Null),
    )
}

pub async fn get(app: &Router, path: &str) -> (StatusCode, Value) {
    send(app, Request::get(path).body(Body::empty()).unwrap()).await
}

/// Asks until the answer is not the 503 of a feature that has not started, for up to five
/// seconds.
pub async fn once_started(
    app: &Router,
    request: impl Fn() -> Request<Body>,
) -> (StatusCode, Value) {
    for _ in 0..100 {
        let answer = send(app, request()).await;
        if answer.0 != StatusCode::SERVICE_UNAVAILABLE {
            return answer;
        }
        tokio::time::sleep(Duration::from_millis(50)).await;
    }
    panic!("the feature did not start in five seconds");
}

/// A stand-in Open WebUI that lives as long as the returned runtime does.
pub fn open_webui() -> (tokio::runtime::Runtime, String) {
    let runtime = tokio::runtime::Runtime::new().unwrap();
    let url = runtime.block_on(FakeOpenWebUi::start()).url;
    (runtime, url)
}
