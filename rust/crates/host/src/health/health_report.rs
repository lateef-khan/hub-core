use std::collections::BTreeMap;

use serde::Serialize;

use super::{FeatureStatus, JobStatus, OverallStatus};

/// The body of `GET /health`.
#[derive(Debug, Clone, PartialEq, Eq, Serialize)]
pub struct HealthReport {
    pub status: OverallStatus,
    pub features: BTreeMap<String, FeatureStatus>,
    /// Keyed `<feature>.<job>`.
    pub jobs: BTreeMap<String, JobStatus>,
}
