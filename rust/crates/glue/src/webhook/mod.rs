//! The two doors into the program: Chatwoot's webhook and the model's tool calls.

mod utils;
mod webhook_conversation;
mod webhook_event;
mod webhook_inbox;
mod webhook_message;

use std::sync::Arc;

use axum::Router;
use axum::body::Bytes;
use axum::extract::State;
use axum::http::StatusCode;
use axum::routing::post;

use crate::app::App;
use crate::assistant::Assistant;
use crate::tools;

pub(crate) use utils::seen_messages::SeenMessages;
pub use webhook_conversation::WebhookConversation;
pub use webhook_event::WebhookEvent;
pub use webhook_inbox::WebhookInbox;
pub use webhook_message::WebhookMessage;

/// `POST /chatwoot` for Chatwoot's agent bot, `POST /tool` for the Open WebUI tool.
pub fn router<A: Assistant>(app: Arc<App<A>>) -> Router {
    Router::new()
        .route("/chatwoot", post(receive::<A>))
        .route("/tool", post(tools::call::<A>))
        .with_state(app)
}

/// Chatwoot sends a bot every event of its inboxes, so most are ignored; all get a 200, even a
/// body that cannot be read, because a refusal only makes Chatwoot send the event again.
async fn receive<A: Assistant>(State(app): State<Arc<App<A>>>, body: Bytes) -> StatusCode {
    let event = WebhookEvent::read(&body);
    if let Some(job) = event.visitor_message(app.options.website_inbox) {
        app.accept(job);
    }
    StatusCode::OK
}

impl<A: Assistant> App<A> {
    /// Queues the visitor's message, unless this message was queued before.
    fn accept(self: &Arc<Self>, job: crate::conversation::Job) {
        let first = self
            .seen
            .lock()
            .expect("the seen lock is never held across a panic")
            .first_time(job.message);
        if first {
            self.enqueue(job);
        }
    }
}
