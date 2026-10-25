use serde::Serialize;

use super::FeatureState;

/// What `/health` says about one feature. A reason holds variable names and error text, never a
/// secret value.
#[derive(Debug, Clone, PartialEq, Eq, Serialize)]
pub struct FeatureStatus {
    pub state: FeatureState,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub reason: Option<String>,
    /// How many starts failed in a row.
    #[serde(skip_serializing_if = "Option::is_none")]
    pub tries: Option<u32>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub next_try_seconds: Option<u64>,
}

impl FeatureStatus {
    pub fn starting() -> Self {
        Self {
            state: FeatureState::Starting,
            reason: None,
            tries: None,
            next_try_seconds: None,
        }
    }

    pub fn start_failed(reason: String, tries: u32, next_try_seconds: u64) -> Self {
        Self {
            state: FeatureState::Starting,
            reason: Some(reason),
            tries: Some(tries),
            next_try_seconds: Some(next_try_seconds),
        }
    }

    pub fn running() -> Self {
        Self {
            state: FeatureState::Running,
            ..Self::starting()
        }
    }

    pub fn off(reason: String) -> Self {
        Self {
            state: FeatureState::Off,
            reason: Some(reason),
            ..Self::starting()
        }
    }

    pub fn disabled(reason: String) -> Self {
        Self {
            state: FeatureState::Disabled,
            reason: Some(reason),
            ..Self::starting()
        }
    }
}
