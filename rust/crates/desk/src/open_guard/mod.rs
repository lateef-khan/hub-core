//! Stops a sign-in loop. Chatwoot allows five one-time links per user in five minutes, and its
//! login page sends a signed-out visitor back here, so a link that kept failing would burn them
//! all.

use std::collections::HashMap;
use std::fmt;
use std::sync::{Arc, Mutex};
use std::time::{Duration, Instant};

/// How many opens one person may make inside [`OpenGuard::WINDOW`].
const ALLOWED: usize = 3;

/// Where "now" comes from, so a test can move the time.
pub type Clock = Arc<dyn Fn() -> Instant + Send + Sync>;

pub struct OpenGuard {
    clock: Clock,
    opens: Mutex<HashMap<String, Vec<Instant>>>,
}

impl OpenGuard {
    /// How long an open counts against the limit.
    pub const WINDOW: Duration = Duration::from_secs(60);

    pub fn new(clock: Clock) -> Self {
        Self {
            clock,
            opens: Mutex::new(HashMap::new()),
        }
    }

    /// Counts an open, unless the person has already made the allowed number inside the
    /// window. `false` is the open that is one too many.
    pub fn try_open(&self, person: &str) -> bool {
        let now = (self.clock)();
        let mut opens = self
            .opens
            .lock()
            .unwrap_or_else(std::sync::PoisonError::into_inner);
        opens.retain(|_, times| {
            times.retain(|at| now.duration_since(*at) < Self::WINDOW);
            !times.is_empty()
        });

        let times = opens.entry(person.to_owned()).or_default();
        let allowed = times.len() < ALLOWED;
        if allowed {
            times.push(now);
        }
        drop(opens);
        allowed
    }
}

impl fmt::Debug for OpenGuard {
    fn fmt(&self, formatter: &mut fmt::Formatter<'_>) -> fmt::Result {
        formatter.debug_struct("OpenGuard").finish_non_exhaustive()
    }
}

#[cfg(test)]
mod tests;
