use hub_settings::SettingsError;

/// Why a feature did not start.
#[derive(Debug, thiserror::Error)]
pub enum StartError {
    /// The feature is not set up: a setting is missing or wrong. The text names the variable.
    /// Nothing is tried again, because only a new start of the program can change a setting.
    #[error("{0}")]
    Off(String),
    /// The feature could not start now. The host tries again.
    #[error("{0}")]
    Failed(Box<dyn std::error::Error + Send + Sync>),
}

impl StartError {
    pub fn failed(error: impl std::error::Error + Send + Sync + 'static) -> Self {
        Self::Failed(Box::new(error))
    }
}

impl From<SettingsError> for StartError {
    fn from(error: SettingsError) -> Self {
        Self::Off(error.to_string())
    }
}
