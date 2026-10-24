use std::sync::Arc;

use goto::Secret;

use crate::event_queue::EventQueue;

/// What the webhook route needs: the secret that proves a post came from GoTo, and where the
/// events go.
#[derive(Debug, Clone)]
pub struct WebhookState {
    pub secret: Option<Secret>,
    pub queue: Arc<EventQueue>,
}
