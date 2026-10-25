//! The route GoTo checks with `OPTIONS` and posts call events to. The secret in the path is the
//! only proof a post came from GoTo.

mod utils;
mod webhook_state;

use secrecy::ExposeSecret;
use std::sync::Arc;

use axum::Router;
use axum::body::{Body, to_bytes};
use axum::extract::{Path, State};
use axum::http::StatusCode;
use axum::routing::options;
use goto::models::Notification;
use serde::de::IgnoredAny;

use utils::secret_matches::secret_matches;
pub use webhook_state::WebhookState;

pub const PATTERN: &str = "/goto/webhook/{secret}";

/// The largest event body taken in.
pub const MAX_BODY_BYTES: usize = 64 * 1024;

/// `OPTIONS` answers `200` with an empty body, which GoTo needs before it makes the channel.
/// `POST` queues the event and answers at once; the work happens off the request. Only a body
/// that is not JSON at all is a bad request. Both answer
/// `404` to a wrong secret, and to every secret when none is set.
pub fn router(state: WebhookState) -> Router {
    Router::new()
        .route(PATTERN, options(check).post(receive))
        .with_state(Arc::new(state))
}

fn is_the_secret(state: &WebhookState, given: &str) -> bool {
    secret_matches(
        given,
        state.secret.as_ref().map(ExposeSecret::expose_secret),
    )
}

async fn check(State(state): State<Arc<WebhookState>>, Path(given): Path<String>) -> StatusCode {
    if is_the_secret(&state, &given) {
        StatusCode::OK
    } else {
        StatusCode::NOT_FOUND
    }
}

async fn receive(
    State(state): State<Arc<WebhookState>>,
    Path(given): Path<String>,
    body: Body,
) -> StatusCode {
    if !is_the_secret(&state, &given) {
        return StatusCode::NOT_FOUND;
    }
    let Ok(bytes) = to_bytes(body, MAX_BODY_BYTES).await else {
        return StatusCode::PAYLOAD_TOO_LARGE;
    };
    match serde_json::from_slice::<Notification>(&bytes) {
        Ok(event) => {
            state.queue.add(event);
            StatusCode::OK
        }
        // JSON of a shape no notification has is a kind this program does not read. Refusing it
        // would only make GoTo send it again, so it is dropped. The body is not logged: it can
        // hold phone numbers.
        Err(_) if serde_json::from_slice::<IgnoredAny>(&bytes).is_ok() => {
            tracing::warn!("Dropped a GoTo post that is JSON but not a notification.");
            StatusCode::OK
        }
        Err(_) => StatusCode::BAD_REQUEST,
    }
}
