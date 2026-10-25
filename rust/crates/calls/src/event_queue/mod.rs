use std::collections::VecDeque;
use std::sync::Mutex;

use serde_json::Value;
use tokio::sync::Notify;

/// The call events the webhook took in, until the reader handles them. The webhook answers GoTo
/// at once and never waits on the work.
#[derive(Debug)]
pub struct EventQueue {
    capacity: usize,
    events: Mutex<VecDeque<Value>>,
    arrived: Notify,
}

impl EventQueue {
    /// The most events held. When it is full the oldest goes: a ring is stale in seconds.
    pub const CAPACITY: usize = 256;

    pub fn new(capacity: usize) -> Self {
        Self {
            capacity,
            events: Mutex::default(),
            arrived: Notify::new(),
        }
    }

    pub fn add(&self, event: Value) {
        {
            let mut events = self.lock();
            if events.len() == self.capacity {
                events.pop_front();
            }
            events.push_back(event);
        }
        self.arrived.notify_one();
    }

    /// The oldest event, waiting for one when none is held. For one reader.
    pub async fn next(&self) -> Value {
        loop {
            if let Some(event) = self.lock().pop_front() {
                return event;
            }
            self.arrived.notified().await;
        }
    }

    fn lock(&self) -> std::sync::MutexGuard<'_, VecDeque<Value>> {
        self.events
            .lock()
            .expect("the event lock is never held across a panic")
    }
}

#[cfg(test)]
mod tests {
    use serde_json::json;

    use super::EventQueue;

    #[tokio::test]
    async fn events_come_out_oldest_first() {
        let queue = EventQueue::new(EventQueue::CAPACITY);
        queue.add(json!(1));
        queue.add(json!(2));

        assert_eq!(queue.next().await, json!(1));
        assert_eq!(queue.next().await, json!(2));
    }

    #[tokio::test]
    async fn a_full_queue_drops_its_oldest_event() {
        let queue = EventQueue::new(EventQueue::CAPACITY);
        for number in 0..=EventQueue::CAPACITY {
            queue.add(json!(number));
        }

        assert_eq!(queue.next().await, json!(1));
    }

    #[tokio::test]
    async fn a_reader_that_waits_gets_the_event_that_arrives() {
        let queue = std::sync::Arc::new(EventQueue::new(EventQueue::CAPACITY));
        let reader = tokio::spawn({
            let queue = queue.clone();
            async move { queue.next().await }
        });

        queue.add(json!("late"));

        assert_eq!(reader.await.unwrap(), json!("late"));
    }
}
