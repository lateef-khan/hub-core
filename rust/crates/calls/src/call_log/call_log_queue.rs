use std::collections::VecDeque;
use std::sync::Mutex;

use tokio::sync::Notify;

/// The calls waiting to be copied: every waiting live call before any backlog call.
#[derive(Debug, Default)]
pub struct CallLogQueue {
    waiting: Mutex<Lines>,
    arrived: Notify,
}

#[derive(Debug, Default)]
struct Lines {
    live: VecDeque<String>,
    backlog: VecDeque<String>,
}

impl CallLogQueue {
    pub fn new() -> Self {
        Self::default()
    }

    /// How many calls wait, live and backlog together.
    pub fn waiting(&self) -> usize {
        let lines = self.lock();
        lines.live.len() + lines.backlog.len()
    }

    /// Puts one call on the backlog. `call_id` is the call's `conversationSpaceId`.
    pub fn add(&self, call_id: String) {
        self.lock().backlog.push_back(call_id);
        self.arrived.notify_one();
    }

    /// Puts one call that just ended ahead of the backlog.
    pub fn add_live(&self, call_id: String) {
        self.lock().live.push_back(call_id);
        self.arrived.notify_one();
    }

    /// The next call, live first and each kind oldest first. Waits for one when none is held.
    /// For one reader.
    pub async fn next(&self) -> String {
        loop {
            {
                let mut lines = self.lock();
                if let Some(call_id) = lines.live.pop_front().or_else(|| lines.backlog.pop_front())
                {
                    return call_id;
                }
            }
            self.arrived.notified().await;
        }
    }

    fn lock(&self) -> std::sync::MutexGuard<'_, Lines> {
        self.waiting
            .lock()
            .expect("the queue lock is never held across a panic")
    }
}

#[cfg(test)]
mod tests {
    use std::sync::Arc;
    use std::time::Duration;

    use super::CallLogQueue;

    #[tokio::test]
    async fn a_live_call_is_read_before_the_backlog_queued_ahead_of_it() {
        let queue = CallLogQueue::new();
        queue.add("b1".into());
        queue.add("b2".into());
        queue.add_live("l1".into());

        assert_eq!(queue.next().await, "l1");
        assert_eq!(queue.next().await, "b1");
        assert_eq!(queue.next().await, "b2");
    }

    #[tokio::test]
    async fn a_live_call_added_while_the_reader_waits_is_read() {
        let queue = Arc::new(CallLogQueue::new());
        let reader = tokio::spawn({
            let queue = queue.clone();
            async move { queue.next().await }
        });
        tokio::task::yield_now().await;

        queue.add_live("l1".into());

        let call = tokio::time::timeout(Duration::from_secs(5), reader)
            .await
            .unwrap()
            .unwrap();
        assert_eq!(call, "l1");
    }
}
