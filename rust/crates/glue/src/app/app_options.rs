use std::time::Duration;

/// What the program is set up with besides its clients.
#[derive(Debug, Clone)]
pub struct AppOptions {
    /// The inbox whose working hours are the office hours; none means always open.
    pub hours_inbox: Option<u64>,
    /// A chat idle for longer than this is deleted by the sweep.
    pub chat_idle: Duration,
}
