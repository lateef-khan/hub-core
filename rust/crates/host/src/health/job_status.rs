use serde::Serialize;

use super::JobState;

#[derive(Debug, Clone, PartialEq, Eq, Serialize)]
pub struct JobStatus {
    pub state: JobState,
    pub restarts: u32,
    /// What the last panic said, while the job waits to start again.
    #[serde(skip_serializing_if = "Option::is_none")]
    pub last_panic: Option<String>,
}

impl JobStatus {
    pub fn running(restarts: u32) -> Self {
        Self {
            state: JobState::Running,
            restarts,
            last_panic: None,
        }
    }

    pub fn restarting(restarts: u32, last_panic: Option<String>) -> Self {
        Self {
            state: JobState::Restarting,
            restarts,
            last_panic,
        }
    }

    pub fn done(restarts: u32) -> Self {
        Self {
            state: JobState::Done,
            restarts,
            last_panic: None,
        }
    }
}
