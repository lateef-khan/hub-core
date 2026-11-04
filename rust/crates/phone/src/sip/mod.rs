//! The door for OpenAI's incoming-call webhook, and the calls the program makes back to the
//! live API.

mod incoming;
mod open_ai_voice;
mod seen_calls;
mod sip_error;
mod sip_leg;
mod transfer_via;
mod utils;

use std::sync::Arc;

use axum::Router;
use axum::body::Bytes;
use axum::extract::State;
use axum::http::{HeaderMap, StatusCode};
use axum::routing::post;

use crate::app::App;
use crate::assistant::Assistant;

pub(crate) use utils::bridge_host::bridge_host;

pub use incoming::Incoming;
pub use open_ai_voice::OpenAiVoice;
pub(crate) use seen_calls::SeenCalls;
pub use sip_error::SipError;
pub use sip_leg::SipLeg;
pub use transfer_via::TransferVia;

/// `POST /webhook`. This is the only door that faces the internet.
pub fn router<A: Assistant>(app: Arc<App<A>>) -> Router {
    Router::new()
        .route("/webhook", post(receive::<A>))
        .with_state(app)
}

/// The signature is checked first. A call is answered 200 at once and served in the
/// background; OpenAI sends an event again until it gets a 200, and a call it has seen is
/// taken once. Once the program is stopping, a new call is refused with 503, so OpenAI sends it
/// again to the next program instead of a call that would be cut at the end of the drain.
async fn receive<A: Assistant>(
    State(app): State<Arc<App<A>>>,
    headers: HeaderMap,
    body: Bytes,
) -> StatusCode {
    if app.webhook.verify(&body, &headers).is_err() {
        tracing::warn!("a webhook with a wrong signature was refused");
        return StatusCode::UNAUTHORIZED;
    }
    let Some(incoming) = Incoming::read(&body) else {
        return StatusCode::OK;
    };
    if app.options.tracker.is_closed() {
        tracing::warn!(
            call_id = incoming.call_id,
            "a new call was refused: the program is stopping"
        );
        return StatusCode::SERVICE_UNAVAILABLE;
    }
    let first = app
        .seen
        .lock()
        .unwrap_or_else(std::sync::PoisonError::into_inner)
        .first_time(&incoming.call_id);
    if first {
        // On the tracker, so a stop waits for the call to end.
        app.options.tracker.clone().spawn(async move {
            let call_id = incoming.call_id.clone();
            // A panic ends only its task. The caller would stay on a live line with a voice and
            // no program behind it, so the call is hung up.
            match tokio::spawn(app.clone().run_sip_call(incoming)).await {
                Ok(Ok(())) => {}
                Ok(Err(error)) => {
                    tracing::error!(call_id, %error, "the call could not be served");
                }
                Err(failure) if failure.is_panic() => {
                    tracing::error!(call_id, "the call panicked and is hung up");
                    let _ = app.voice.hang_up(&call_id).await;
                }
                Err(_) => {}
            }
        });
    }
    StatusCode::OK
}
