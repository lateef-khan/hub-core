use goto::models::IvrCallQueue;
use serde::{Deserialize, Serialize};

/// One queue a call went through, as the cache keeps it.
#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub(crate) struct QueueVisit {
    pub(crate) queue_id: Option<String>,
    pub(crate) queue: Option<String>,
    /// GoTo's `leftQueueReason`, such as `ANSWERED` or `ABANDON`.
    pub(crate) left: Option<String>,
    pub(crate) wait_ms: Option<u64>,
}

impl QueueVisit {
    /// How a report names the queue.
    pub(crate) fn name(&self) -> &str {
        self.queue
            .as_deref()
            .or(self.queue_id.as_deref())
            .unwrap_or("unnamed queue")
    }
}

impl From<&IvrCallQueue> for QueueVisit {
    fn from(queue: &IvrCallQueue) -> Self {
        Self {
            queue_id: queue.queue_id.clone(),
            queue: queue.queue_name.clone(),
            left: queue.left_queue_reason.clone(),
            wait_ms: queue.caller_wait_duration,
        }
    }
}
