use std::collections::HashMap;
use std::sync::Mutex;
use std::time::Duration;

use tokio::time::Instant;

/// Keys that were done lately. A key is forgotten after the time it was kept for, so the memory
/// does not grow for as long as the program runs.
#[derive(Debug)]
pub struct Seen {
    kept_for: Duration,
    keys: Mutex<HashMap<String, Instant>>,
}

impl Seen {
    pub fn new(kept_for: Duration) -> Self {
        Self {
            kept_for,
            keys: Mutex::default(),
        }
    }

    pub fn contains(&self, key: &str) -> bool {
        let keys = self.lock();
        keys.get(key)
            .is_some_and(|done| done.elapsed() < self.kept_for)
    }

    pub fn insert(&self, key: String) {
        let mut keys = self.lock();
        keys.retain(|_, done| done.elapsed() < self.kept_for);
        keys.insert(key, Instant::now());
    }

    fn lock(&self) -> std::sync::MutexGuard<'_, HashMap<String, Instant>> {
        self.keys
            .lock()
            .unwrap_or_else(std::sync::PoisonError::into_inner)
    }
}

#[cfg(test)]
mod tests {
    use std::time::Duration;

    use super::Seen;

    #[tokio::test(start_paused = true)]
    async fn a_key_is_remembered_for_the_time_it_was_kept_and_then_forgotten() {
        let seen = Seen::new(Duration::from_secs(2 * 3600));
        seen.insert("call-1:line-a".into());

        tokio::time::advance(Duration::from_secs(2 * 3600 - 1)).await;
        assert!(seen.contains("call-1:line-a"));

        tokio::time::advance(Duration::from_secs(2)).await;
        assert!(!seen.contains("call-1:line-a"));
    }

    #[test]
    fn a_panic_while_the_lock_is_held_does_not_stop_later_calls() {
        let seen = Seen::new(Duration::from_secs(60));
        let _ = std::panic::catch_unwind(std::panic::AssertUnwindSafe(|| {
            let _held = seen.keys.lock().unwrap();
            panic!("a task dies holding the lock");
        }));

        seen.insert("call-1:line-a".into());

        assert!(seen.contains("call-1:line-a"));
    }
}
