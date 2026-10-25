mod utils;

use std::sync::Arc;

use goto::models::{Notification, NotificationContent};

use crate::call::utils::call_from_event::call_from_event;
use crate::call_log::CallLogQueue;
use crate::event_queue::EventQueue;
use crate::ring_alert::{CallAnswered, RingAlert};
use utils::report_call_id::report_call_id;

/// Takes each call event off the [`EventQueue`], logs which call it is about, and hands a call
/// with staff lines in it to the ring alert and to the answered handler, and a call-report
/// event to the call log.
#[derive(Debug)]
pub struct EventReader {
    queue: Arc<EventQueue>,
    call_log: Option<Arc<CallLogQueue>>,
    ring_alert: RingAlert,
    answered: CallAnswered,
}

impl EventReader {
    /// `call_log` is `None` when the call log is off: report events are then ignored.
    pub fn new(
        queue: Arc<EventQueue>,
        call_log: Option<Arc<CallLogQueue>>,
        ring_alert: RingAlert,
        answered: CallAnswered,
    ) -> Self {
        Self {
            queue,
            call_log,
            ring_alert,
            answered,
        }
    }

    /// Reads events for as long as the program runs.
    pub async fn run(&self) {
        loop {
            let event = self.queue.next().await;
            self.read(&event).await;
        }
    }

    pub async fn read(&self, event: &Notification) {
        if let Some(call_id) = report_call_id(event) {
            tracing::info!("GoTo report event for call {call_id}.");
            if let Some(call_log) = &self.call_log {
                call_log.add_live(call_id.to_owned());
            }
            return;
        }

        let call = match &event.content {
            NotificationContent::CallState(event) => Some(call_from_event(event)),
            _ => None,
        };
        // An event also carries phone numbers and names. Only kinds and ids go in the log.
        tracing::info!(
            "GoTo call event {} for call {} with {} staff lines.",
            call.as_ref().map_or("", |call| call.state.as_str()),
            call.as_ref().map_or("", |call| call.id.as_str()),
            call.as_ref().map_or(0, |call| call.lines.len()),
        );
        let Some(call) = call.filter(|call| !call.lines.is_empty()) else {
            return;
        };

        if let Err(error) = self.ring_alert.on_call(&call).await {
            tracing::warn!(%error, "The ring alert failed on call {}.", call.id);
        }
        if let Err(error) = self.answered.on_call(&call).await {
            tracing::warn!(%error, "The answered handler failed on call {}.", call.id);
        }
    }
}
