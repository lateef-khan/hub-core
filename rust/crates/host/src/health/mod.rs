//! What `GET /health` says: the state of each feature and each job.

mod feature_state;
mod feature_status;
mod health_report;
mod job_state;
mod job_status;
mod overall_status;

use std::collections::BTreeMap;
use std::sync::{Arc, Mutex, PoisonError};

pub use feature_state::FeatureState;
pub use feature_status::FeatureStatus;
pub use health_report::HealthReport;
pub use job_state::JobState;
pub use job_status::JobStatus;
pub use overall_status::OverallStatus;

#[derive(Debug, Default)]
struct Board {
    features: BTreeMap<String, FeatureStatus>,
    jobs: BTreeMap<String, JobStatus>,
}

/// A handle on the board. Clones share it.
#[derive(Debug, Clone, Default)]
pub struct Health(Arc<Mutex<Board>>);

impl Health {
    pub fn set_feature(&self, name: &str, status: FeatureStatus) {
        self.board().features.insert(name.to_owned(), status);
    }

    pub fn set_job(&self, key: &str, status: JobStatus) {
        self.board().jobs.insert(key.to_owned(), status);
    }

    pub fn report(&self) -> HealthReport {
        let board = self.board();
        let all_up = board.features.values().all(|feature| {
            matches!(
                feature.state,
                FeatureState::Running | FeatureState::Disabled
            )
        });
        HealthReport {
            status: if all_up {
                OverallStatus::Ok
            } else {
                OverallStatus::Degraded
            },
            features: board.features.clone(),
            jobs: board.jobs.clone(),
        }
    }

    // A panic while the board is held cannot leave it half written: every write is one insert.
    fn board(&self) -> std::sync::MutexGuard<'_, Board> {
        self.0.lock().unwrap_or_else(PoisonError::into_inner)
    }
}

#[cfg(test)]
mod tests;
