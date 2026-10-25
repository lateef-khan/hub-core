use serde::Serialize;

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize)]
#[serde(rename_all = "lowercase")]
pub enum JobState {
    Running,
    /// Ended, and waiting to be started again.
    Restarting,
    /// A job that runs once has finished.
    Done,
}
