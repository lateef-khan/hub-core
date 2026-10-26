use std::time::Duration;

/// A kind of Open WebUI chat the program makes, and how long one may sit idle before the sweep
/// deletes it.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct ChatRule {
    /// Every chat of this kind has a title that starts with this.
    pub prefix: &'static str,
    pub idle: Duration,
}
