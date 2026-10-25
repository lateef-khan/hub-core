use std::time::{Duration, SystemTime};

use retry_policies::policies::ExponentialBackoff;
use retry_policies::{Jitter, RetryDecision, RetryPolicy};

const FIRST_WAIT: Duration = Duration::from_secs(1);
/// The longest wait: a job that keeps failing is tried again every five minutes.
pub(crate) const LONGEST_WAIT: Duration = Duration::from_secs(300);

/// How long to wait before the next try: one second, then twice as long each time, never more
/// than five minutes.
pub(crate) struct Backoff(ExponentialBackoff);

impl Backoff {
    pub(crate) fn new(jitter: Jitter) -> Self {
        Self(
            ExponentialBackoff::builder()
                .retry_bounds(FIRST_WAIT, LONGEST_WAIT)
                .jitter(jitter)
                .build_with_max_retries(u32::MAX),
        )
    }

    /// The wait before try number `tries_so_far + 1`.
    pub(crate) fn wait(&self, tries_so_far: u32) -> Duration {
        let now = SystemTime::now();
        match self.0.should_retry(now, tries_so_far) {
            RetryDecision::Retry { execute_after } => {
                execute_after.duration_since(now).unwrap_or_default()
            }
            RetryDecision::DoNotRetry => LONGEST_WAIT,
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    // The library reads the clock after `now` here, so a wait comes out a few microseconds long.
    const CLOCK_SLACK: Duration = Duration::from_millis(500);

    #[test]
    fn the_wait_grows_and_stops_at_five_minutes() {
        let backoff = Backoff::new(Jitter::None);

        let waits = [0, 1, 2, 3, 8, 9, 20, 1000].map(|tries| backoff.wait(tries));

        let expected = [1, 2, 4, 8, 256, 300, 300, 300].map(Duration::from_secs);
        for (wait, expected) in waits.iter().zip(expected) {
            assert!(
                *wait >= expected && *wait < expected + CLOCK_SLACK,
                "{wait:?} is not {expected:?}"
            );
        }
    }

    #[test]
    fn a_jittered_wait_never_passes_five_minutes_or_the_growth() {
        let backoff = Backoff::new(Jitter::Bounded);

        for tries in 0..40 {
            let wait = backoff.wait(tries);
            let unjittered = Duration::from_secs(2u64.saturating_pow(tries)).min(LONGEST_WAIT);
            assert!(wait <= unjittered + CLOCK_SLACK, "{wait:?} at {tries}");
        }
    }
}
