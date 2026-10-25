use std::io::Write;
use std::sync::{Arc, Mutex};

use axum::Router;
use axum::body::Body;
use axum::http::Request;
use axum::routing::post;
use hub_settings::telemetry::http_trace;
use tower::ServiceExt;
use tracing_subscriber::fmt::MakeWriter;

/// Keeps every log line in memory so the test can read what was written.
#[derive(Clone, Default)]
struct Capture(Arc<Mutex<Vec<u8>>>);

impl Write for Capture {
    fn write(&mut self, bytes: &[u8]) -> std::io::Result<usize> {
        self.0.lock().unwrap().extend_from_slice(bytes);
        Ok(bytes.len())
    }

    fn flush(&mut self) -> std::io::Result<()> {
        Ok(())
    }
}

impl<'w> MakeWriter<'w> for Capture {
    type Writer = Capture;

    fn make_writer(&'w self) -> Self::Writer {
        self.clone()
    }
}

#[tokio::test]
async fn a_secret_in_the_request_path_or_query_is_not_logged() {
    let capture = Capture::default();
    let subscriber = tracing_subscriber::fmt()
        .with_writer(capture.clone())
        .with_max_level(tracing::Level::TRACE)
        .with_ansi(false)
        .finish();
    let _guard = tracing::subscriber::set_default(subscriber);

    let app = Router::new()
        .route("/goto/webhook/{secret}", post(|| async { "ok" }))
        .layer(http_trace());
    let response = app
        .oneshot(
            Request::post("/goto/webhook/s3cr3t-path-segment?code=s3cr3t-query-code")
                .body(Body::empty())
                .unwrap(),
        )
        .await
        .unwrap();
    assert_eq!(response.status(), 200);

    let logged = String::from_utf8(capture.0.lock().unwrap().clone()).unwrap();
    assert!(logged.contains("request done"), "{logged}");
    assert!(logged.contains("method=POST"), "{logged}");
    assert!(!logged.contains("s3cr3t"), "{logged}");
    assert!(!logged.contains("/goto/webhook"), "{logged}");
}
