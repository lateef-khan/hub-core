use std::future::Future;
use std::sync::Arc;
use std::time::Duration;

use tokio::sync::Mutex;
use tokio::time::Instant;

/// One value that is read whole and kept for a while. It lives in this program's memory only.
/// One caller loads at a time, so a burst of callers makes one read.
#[derive(Debug)]
pub struct TimedCache<T> {
    kept_for: Duration,
    slot: Mutex<Option<(Instant, Arc<T>)>>,
}

impl<T> TimedCache<T> {
    pub fn new(kept_for: Duration) -> Self {
        Self {
            kept_for,
            slot: Mutex::new(None),
        }
    }

    /// The kept value, or the one `load` reads when none is kept or it is too old. A failed
    /// load keeps nothing, so the next caller tries again.
    pub async fn get_or_load<E, F, Fut>(&self, load: F) -> Result<Arc<T>, E>
    where
        F: FnOnce() -> Fut,
        Fut: Future<Output = Result<T, E>>,
    {
        let mut slot = self.slot.lock().await;
        if let Some((read_at, value)) = slot.as_ref()
            && read_at.elapsed() < self.kept_for
        {
            return Ok(Arc::clone(value));
        }
        let value = Arc::new(load().await?);
        *slot = Some((Instant::now(), Arc::clone(&value)));
        drop(slot);
        Ok(value)
    }
}

#[cfg(test)]
mod tests {
    use std::sync::atomic::{AtomicUsize, Ordering};
    use std::time::Duration;

    use super::TimedCache;

    async fn counted(reads: &AtomicUsize) -> Result<usize, ()> {
        Ok(reads.fetch_add(1, Ordering::SeqCst) + 1)
    }

    #[tokio::test(start_paused = true)]
    async fn the_value_is_read_once_for_an_hour_and_then_again() {
        let cache = TimedCache::new(Duration::from_secs(3600));
        let reads = AtomicUsize::new(0);

        assert_eq!(*cache.get_or_load(|| counted(&reads)).await.unwrap(), 1);
        tokio::time::advance(Duration::from_secs(3599)).await;
        assert_eq!(*cache.get_or_load(|| counted(&reads)).await.unwrap(), 1);

        tokio::time::advance(Duration::from_secs(2)).await;
        assert_eq!(*cache.get_or_load(|| counted(&reads)).await.unwrap(), 2);
    }

    #[tokio::test]
    async fn a_failed_read_keeps_nothing() {
        let cache = TimedCache::new(Duration::from_secs(3600));

        assert_eq!(
            cache
                .get_or_load(|| async { Err::<u8, _>("down") })
                .await
                .unwrap_err(),
            "down"
        );
        assert_eq!(
            *cache
                .get_or_load(|| async { Ok::<_, &str>(7u8) })
                .await
                .unwrap(),
            7
        );
    }
}
